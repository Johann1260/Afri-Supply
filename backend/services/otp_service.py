import hashlib, hmac, secrets, logging
from datetime import datetime, timezone, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from database import get_redis
from db.models import OtpCode
from db.serialize import parse_uuid
from db.session import get_sessionmaker
from services.email_service import send_email
from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

OTP_TTL = 600  # 10 min
OTP_LENGTH = 6
MAX_ATTEMPTS = 5

def _generate_code() -> str:
    return "".join([str(secrets.randbelow(10)) for _ in range(OTP_LENGTH)])

def _hash(user_id: str, purpose: str, code: str) -> str:
    """Empreinte HMAC liée à l'utilisateur et à la finalité : le code en clair n'est stocké nulle part."""
    msg = f"{user_id}:{purpose}:{code}".encode()
    return hmac.new(settings.jwt_secret.encode(), msg, hashlib.sha256).hexdigest()

def _otp_key(user_id: str, purpose: str) -> str:
    return f"otp:{user_id}:{purpose}"

async def send_otp(user_id: str, purpose: str, channel: str = "email", target: str = None) -> dict:
    """Send OTP via email, SMS, or WhatsApp. Returns {sent: bool, expires_in: int}."""
    code = _generate_code()
    digest = _hash(user_id, purpose, code)

    # Redis si disponible, sinon PostgreSQL
    r = await get_redis()
    if r:
        await r.setex(_otp_key(user_id, purpose), OTP_TTL, f"{digest}:0")  # empreinte:tentatives
    else:
        uid = parse_uuid(user_id)
        if uid is None:
            return {"sent": False, "expires_in": 0}
        expires = datetime.now(timezone.utc) + timedelta(seconds=OTP_TTL)
        stmt = pg_insert(OtpCode).values(user_id=uid, purpose=purpose, code_hash=digest,
                                         attempts=0, expires_at=expires)
        stmt = stmt.on_conflict_do_update(
            index_elements=[OtpCode.user_id, OtpCode.purpose],
            set_={"code_hash": digest, "attempts": 0, "expires_at": expires})
        async with get_sessionmaker()() as s:
            await s.execute(stmt)
            await s.commit()

    # Deliver
    subject_map = {
        "verify_email": "Code de vérification AfriSupply",
        "change_email": "Confirmation changement d'email",
        "reset_password": "Réinitialisation mot de passe",
        "login_2fa": "Code de connexion AfriSupply",
        "order_confirm": "Confirmation de commande",
    }
    subject = subject_map.get(purpose, "Code AfriSupply")
    html = f'<div style="font-family:sans-serif;padding:32px"><h2>{subject}</h2><p style="font-size:32px;font-weight:bold;letter-spacing:8px;color:#FF6A00">{code}</p><p style="color:#666">Ce code expire dans 10 minutes. Ne le partagez avec personne.</p></div>'

    if channel == "email" and target:
        await send_email(target, subject, html)
    elif channel in ("sms", "whatsapp") and target:
        await _send_twilio(target, f"AfriSupply — {subject}: {code}", channel)
    else:
        logger.warning(f"[OTP] No target for {channel}/{purpose}")
        return {"sent": False, "expires_in": 0}

    logger.info(f"[OTP] {purpose}/{channel} sent to {target[:4]}***")
    return {"sent": True, "expires_in": OTP_TTL}

async def verify_otp(user_id: str, purpose: str, code: str) -> bool:
    """True si le code est valide (usage unique, 5 tentatives max, 10 min)."""
    digest = _hash(user_id, purpose, str(code))
    r = await get_redis()

    if r:
        key = _otp_key(user_id, purpose)
        raw = await r.get(key)
        if not raw:
            return False
        stored, attempts = raw.rsplit(":", 1)
        attempts = int(attempts)
        if attempts >= MAX_ATTEMPTS:
            await r.delete(key)
            return False
        if not hmac.compare_digest(stored, digest):
            ttl = await r.ttl(key)
            # ttl == -1 (no expiry) or -2 (no key) → fallback to default
            ttl = ttl if ttl and ttl > 0 else OTP_TTL
            await r.setex(key, ttl, f"{stored}:{attempts + 1}")
            return False
        await r.delete(key)
        return True

    uid = parse_uuid(user_id)
    if uid is None:
        return False
    where = (OtpCode.user_id == uid, OtpCode.purpose == purpose)
    async with get_sessionmaker()() as s:
        row = (await s.execute(select(OtpCode).where(*where).with_for_update())).scalar_one_or_none()
        if not row:
            return False
        if row.attempts >= MAX_ATTEMPTS or row.expires_at < datetime.now(timezone.utc):
            await s.execute(delete(OtpCode).where(*where))
            await s.commit()
            return False
        if not hmac.compare_digest(row.code_hash, digest):
            row.attempts += 1
            await s.commit()
            return False
        await s.execute(delete(OtpCode).where(*where))
        await s.commit()
        return True

async def _send_twilio(to: str, body: str, channel: str):
    if not settings.twilio_account_sid:
        logger.warning(f"[TWILIO SKIP] No credentials — would send: {body[:40]}...")
        return
    try:
        from twilio.rest import Client
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        if channel == "whatsapp":
            client.messages.create(
                body=body,
                from_=f"whatsapp:{settings.twilio_whatsapp_number}",
                to=f"whatsapp:{to}"
            )
        else:
            client.messages.create(body=body, from_=settings.twilio_phone_number, to=to)
        logger.info(f"[TWILIO] {channel} sent to {to[:4]}***")
    except Exception as e:
        logger.error(f"[TWILIO ERR] {e}")