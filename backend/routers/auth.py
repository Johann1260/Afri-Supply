from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, File
from fastapi.responses import JSONResponse
from typing import List
from datetime import datetime, timezone, timedelta
from pathlib import Path
import uuid, secrets, re, html, hashlib

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from services.kyc_service import NIU_RE, normalize_nui

from db.models import User
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user, get_unverified_user, invalidate_user_cache, user_to_dict
from services.auth_service import verify_password, hash_password, create_access_token, create_refresh_token
from services.email_service import send_email, tpl_verify, tpl_reset, tpl_docs_received, tpl_admin_docs
from models.user import (UserCreate, UserLogin, PasswordChange, UserUpdate, UserOut, TokenOut, PhoneCode,
                         PhoneResetConfirm, PhoneResetRequest)
from services.otp_service import normalize_phone, send_otp, verify_otp
from models.common import EmailRequest, ResetPasswordRequest
from config import get_settings
from services.storage_service import StorageError, upload_document as _upload_document
from slowapi import Limiter
from services.rate_limit import make_limiter
from slowapi.util import get_remote_address
import jwt
from jwt import PyJWTError as JWTError

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
limiter = make_limiter()


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str, is_prod: bool) -> None:
    """Stocke les tokens JWT dans des cookies httpOnly — immunisé XSS."""
    cookie_opts = dict(httponly=True, samesite="lax", secure=is_prod)
    response.set_cookie("access_token", access_token,
                        max_age=settings.access_token_expire_minutes * 60, **cookie_opts)
    response.set_cookie("refresh_token", refresh_token,
                        max_age=settings.refresh_token_expire_days * 86400, **cookie_opts)

def sanitize(v: str, n: int = 500) -> str:
    return re.sub(r'<[^>]+>', '', html.unescape(str(v)))[:n].strip()

def _user_response(u) -> UserOut:
    """Accepte une ligne User ou le dict utilisateur de get_current_user."""
    if isinstance(u, User):
        u = user_to_dict(u)
    return UserOut(
        id=u["id"], email=u["email"], full_name=u["full_name"],
        company_name=u.get("company_name"), phone=u.get("phone"),
        country=u.get("country"), city=u.get("city"),
        user_type=u["user_type"], created_at=u["created_at"],
        account_status=u.get("account_status","active"),
        email_verified=u.get("email_verified", True),
        phone_verified=u.get("phone_verified", False),
        kyc_note=u.get("kyc_note"),
    )

def _now() -> datetime:
    return datetime.now(timezone.utc)

def _token_response(user: User, extra: dict | None = None) -> JSONResponse:
    access  = create_access_token(str(user.id))
    refresh = create_refresh_token(str(user.id))
    resp = JSONResponse(content={"access_token": access, "refresh_token": refresh,
                                 "token_type": "bearer", "user": _user_response(user).model_dump(),
                                 **(extra or {})})
    _set_auth_cookies(resp, access, refresh, settings.is_prod)
    return resp

MAX_LOGIN_FAILURES = 5
LOCK_DURATION = timedelta(minutes=15)

async def _user_by_phone(session: AsyncSession, phone: str) -> User | None:
    """Seul un numéro vérifié identifie un compte (connexion, réinitialisation, unicité)."""
    return (await session.execute(select(User).where(User.phone == phone, User.phone_verified.is_(True),
                                                     User.deleted_at.is_(None)))).scalars().first()

async def _user_by_email(session: AsyncSession, email: str) -> User | None:
    # email est en citext : la comparaison ignore la casse
    return (await session.execute(select(User).where(User.email == email.strip()))).scalar_one_or_none()

@router.post("/register", response_model=TokenOut)
@limiter.limit("10/minute")
async def register(request: Request, data: UserCreate, session: AsyncSession = Depends(get_session)):
    if await _user_by_email(session, data.email):
        raise HTTPException(400, "Email déjà utilisé")
    phone = normalize_phone(data.phone)
    if not phone:
        raise HTTPException(400, "Numéro de téléphone invalide (ex. +237 6XX XX XX XX)")
    if await _user_by_phone(session, phone):
        raise HTTPException(400, "Numéro déjà utilisé par un autre compte")
    nui = normalize_nui(data.nui)
    if nui:
        if not NIU_RE.match(nui):
            raise HTTPException(400, "NIU invalide : une lettre, 12 chiffres puis une lettre (ex. M012345678901A)")
        if await session.scalar(select(User.id).where(func.upper(User.nui) == nui, User.deleted_at.is_(None))):
            raise HTTPException(409, "Cette entreprise (NIU) est déjà inscrite sur AfriSupply. Connectez-vous avec "
                                     "le compte existant ou contactez le support pour le rejoindre.")
    uid = uuid.uuid4()
    token = secrets.token_urlsafe(32)
    user = User(
        id=uid, email=data.email.strip(),
        anonymous_id=f"Partenaire-{hashlib.sha256(str(uid).encode()).hexdigest()[:6].upper()}",
        full_name=sanitize(data.full_name),
        company_name=sanitize(data.company_name) if data.company_name else None,
        phone=phone, country=data.country, city=data.city,
        user_type=data.user_type, nui=nui,
        password_hash=hash_password(data.password),
        email_verification_token=token,
        email_verification_expires=_now() + timedelta(hours=24),
        email_verified=False, account_status="pending_email",
        created_at=_now(),
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:  # inscription concurrente avec le même email
        await session.rollback()
        raise HTTPException(400, "Email déjà utilisé")
    link = f"{settings.frontend_url}/verify-email?token={token}"
    await send_email(data.email, "Confirmez votre email AfriSupply", tpl_verify(data.full_name, link))
    # Code SMS : le compte s'active dès que le téléphone OU l'email est confirmé
    await send_otp(str(uid), "verify_phone", "sms", phone)
    return _token_response(user, {"phone_verification_sent": True})

@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
async def login(request: Request, creds: UserLogin, session: AsyncSession = Depends(get_session)):
    ident = creds.email.strip()
    if "@" in ident:
        user = await _user_by_email(session, ident)
    else:
        phone = normalize_phone(ident)
        user = await _user_by_phone(session, phone) if phone else None
    if user and user.locked_until and user.locked_until > _now():
        minutes = max(1, int((user.locked_until - _now()).total_seconds() // 60) + 1)
        raise HTTPException(429, f"Trop d'essais. Réessayez dans {minutes} minute(s) ou réinitialisez votre mot de passe.")
    if not user or not verify_password(creds.password, user.password_hash or ""):
        if user:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= MAX_LOGIN_FAILURES:
                user.locked_until, user.failed_logins = _now() + LOCK_DURATION, 0
            await session.commit()
        raise HTTPException(401, "Identifiant ou mot de passe invalide")
    if user.failed_logins or user.locked_until:
        user.failed_logins, user.locked_until = 0, None
        await session.commit()
    status = user.account_status
    if status == "pending_email":
        # Pas bloquant : l'interface propose de saisir le code SMS (ou de renvoyer l'email)
        return _token_response(user, {"verification_required": True})
    if user.user_type == "supplier" and status == "pending_review":
        # Connexion permise : le fournisseur complète son dossier ; il ne vend qu'une fois approuvé
        return _token_response(user, {"under_review": True})
    if status in ("inactive", "suspended", "banned", "rejected", "deleted"):
        raise HTTPException(403, "Compte désactivé.")
    return _token_response(user, {"must_change_password": True} if user.must_change_password else None)

from pydantic import BaseModel as _BM

class _RefreshIn(_BM):
    refresh_token: str

@router.post("/refresh")
async def refresh(body: _RefreshIn, session: AsyncSession = Depends(get_session)):
    from database import get_redis
    try:
        payload = jwt.decode(body.refresh_token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        uid = payload.get("sub")
        jti = payload.get("jti")
        if not uid or payload.get("type") != "refresh":
            raise HTTPException(401, "Token invalide")
    except JWTError:
        raise HTTPException(401, "Token expiré")
    user = await session.get(User, parse_uuid(uid)) if parse_uuid(uid) else None
    if not user:
        raise HTTPException(401, "Utilisateur introuvable")
    if user.account_status in ("pending_email", "inactive", "suspended", "banned", "rejected", "deleted"):
        raise HTTPException(401, "Compte désactivé")
    # Invalidation globale (logout, changement de mot de passe)
    inv = user.token_invalidated_at.timestamp() if user.token_invalidated_at else 0
    if payload.get("iat", 0) < inv:
        raise HTTPException(401, "Session expirée — reconnectez-vous")
    # Rejeu : un refresh token ne sert qu'une fois (liste noire JTI dans Redis)
    r = await get_redis()
    if r and jti:
        if await r.get(f"revoked_jti:{jti}"):
            raise HTTPException(401, "Token déjà utilisé")
        exp_remaining = payload.get("exp", 0) - int(_now().timestamp())
        await r.setex(f"revoked_jti:{jti}", max(exp_remaining, 1), "1")
    new_access  = create_access_token(uid)
    new_refresh = create_refresh_token(uid)
    resp = JSONResponse(content={"access_token": new_access, "refresh_token": new_refresh, "token_type": "bearer"})
    _set_auth_cookies(resp, new_access, new_refresh, settings.is_prod)
    return resp

async def _invalidate_tokens(session: AsyncSession, user: User) -> None:
    user.token_invalidated_at = _now()
    await session.commit()
    await invalidate_user_cache(str(user.id))

async def _get_user_row(session: AsyncSession, u: dict) -> User:
    user = await session.get(User, parse_uuid(u["id"]))
    if not user:
        raise HTTPException(401, "Utilisateur introuvable")
    return user

@router.post("/logout")
async def logout(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Invalide tous les tokens + efface les cookies httpOnly."""
    await _invalidate_tokens(session, await _get_user_row(session, u))
    resp = JSONResponse(content={"message": "Déconnecté"})
    resp.delete_cookie("access_token")
    resp.delete_cookie("refresh_token")
    return resp

@router.get("/me", response_model=UserOut)
async def get_me(u: dict = Depends(get_current_user)):
    return _user_response(u)

@router.put("/me", response_model=UserOut)
async def update_me(data: UserUpdate, u: dict = Depends(get_current_user),
                    session: AsyncSession = Depends(get_session)):
    update = {k: sanitize(str(v)) for k, v in data.model_dump(exclude_none=True).items()}
    if not update: raise HTTPException(400, "Aucun champ valide")
    user = await _get_user_row(session, u)
    new_phone = None
    if "phone" in update:
        new_phone = normalize_phone(update["phone"])
        if not new_phone: raise HTTPException(400, "Numéro de téléphone invalide")
        if new_phone == user.phone:
            update.pop("phone")
            new_phone = None
        else:
            update["phone"] = new_phone
            user.phone_verified = False  # nouveau numéro : à vérifier par SMS
    for k, v in update.items():
        setattr(user, k, v)
    await session.commit()
    await invalidate_user_cache(u["id"])
    if new_phone:
        await send_otp(u["id"], "verify_phone", "sms", new_phone)
    return _user_response(user)

@router.put("/password")
async def change_password(data: PasswordChange, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    if len(data.new_password) < 8: raise HTTPException(400, "Min 8 caractères")
    user = await _get_user_row(session, u)
    if not verify_password(data.current_password, user.password_hash or ""):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = False
    await _invalidate_tokens(session, user)
    return {"message": "Mot de passe modifié"}

@router.get("/verify-email")
async def verify_email(token: str, session: AsyncSession = Depends(get_session)):
    user = (await session.execute(
        select(User).where(User.email_verification_token == token))).scalar_one_or_none()
    if not user: raise HTTPException(400, "Lien invalide ou expiré")
    if user.email_verification_expires and user.email_verification_expires < _now():
        raise HTTPException(400, "Lien expiré")
    user.email_verified = True
    user.account_status = "pending_review" if user.user_type == "supplier" else "active"
    user.email_verification_token = None
    user.email_verification_expires = None
    await session.commit()
    await invalidate_user_cache(str(user.id))
    return {"message": "Email vérifié"}

@router.post("/resend-verification")
@limiter.limit("3/minute")
async def resend_verification(request: Request, data: EmailRequest, session: AsyncSession = Depends(get_session)):
    user = await _user_by_email(session, data.email)
    if user and not user.email_verified:
        token = secrets.token_urlsafe(32)
        user.email_verification_token = token
        user.email_verification_expires = _now() + timedelta(hours=24)
        await session.commit()
        link = f"{settings.frontend_url}/verify-email?token={token}"
        await send_email(user.email, "Confirmez votre email AfriSupply", tpl_verify(user.full_name, link))
    return {"message": "Si l'email existe, un lien a été envoyé."}

@router.post("/forgot-password")
@limiter.limit("3/minute")
async def forgot_password(request: Request, data: EmailRequest, session: AsyncSession = Depends(get_session)):
    user = await _user_by_email(session, data.email)
    if user:
        raw_token = secrets.token_urlsafe(32)
        user.password_reset_token = hashlib.sha256(raw_token.encode()).hexdigest()  # stocké haché
        user.password_reset_expires = _now() + timedelta(hours=2)
        await session.commit()
        link = f"{settings.frontend_url}/reset-password?token={raw_token}"
        await send_email(user.email, "Réinitialisation mot de passe AfriSupply", tpl_reset(link))
    return {"message": "Si l'email existe, un lien a été envoyé."}

@router.post("/reset-password")
@limiter.limit("5/minute")
async def reset_password(request: Request, data: ResetPasswordRequest, session: AsyncSession = Depends(get_session)):
    if len(data.password) < 8: raise HTTPException(400, "Min 8 caractères")
    hashed_token = hashlib.sha256(data.token.encode()).hexdigest()
    user = (await session.execute(
        select(User).where(User.password_reset_token == hashed_token))).scalar_one_or_none()
    if not user: raise HTTPException(400, "Token invalide")
    if user.password_reset_expires and user.password_reset_expires < _now():
        raise HTTPException(400, "Token expiré")
    user.password_hash = hash_password(data.password)
    user.must_change_password = False
    user.password_reset_token = None
    user.password_reset_expires = None
    await _invalidate_tokens(session, user)
    return {"message": "Mot de passe réinitialisé"}

@router.post("/documents/{user_id}")
@limiter.limit("5/minute")
async def upload_documents(request: Request, user_id: str, documents: List[UploadFile] = File(...),
                           u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    if u["id"] != user_id: raise HTTPException(403, "Accès refusé")
    if len(documents) > 10: raise HTTPException(400, "Max 10 documents")
    allowed = {"application/pdf","image/jpeg","image/png","image/jpg"}
    paths = []
    for doc in documents:
        if doc.content_type not in allowed: raise HTTPException(400, f"Type non autorisé: {doc.content_type}")
        content = await doc.read()
        ext = Path(doc.filename or "doc.pdf").suffix.lower()
        # Bucket privé : la référence stockée n'est pas une URL ; seul un admin obtient un lien signé
        try:
            paths.append(await _upload_document(content, f"{uuid.uuid4()}{ext}", user_id))
        except ValueError as e:
            raise HTTPException(400, f"{doc.filename}: {e}")
        except StorageError as e:
            raise HTTPException(502, str(e))
    user = await _get_user_row(session, u)
    user.company_documents = paths
    user.account_status = "pending_review"
    user.kyc_note = None  # complément fourni : le dossier repart en vérification
    user.documents_submitted_at = _now()
    await session.commit()
    await invalidate_user_cache(user_id)
    await send_email(user.email, "Documents reçus — AfriSupply", tpl_docs_received(user.full_name, len(paths)))
    await send_email(settings.admin_email, f"Nouveau fournisseur — {user.company_name or 'N/A'}", tpl_admin_docs(user.company_name or "N/A", user.email, len(paths)))
    return {"message": "Documents soumis", "count": len(paths)}

# ── Téléphone : vérification et réinitialisation par SMS ─────────────────────
@router.post("/phone/send")
@limiter.limit("3/minute")
async def send_phone_code(request: Request, u: dict = Depends(get_unverified_user)):
    if not u.get("phone"):
        raise HTTPException(400, "Aucun numéro sur le compte")
    if u.get("phone_verified"):
        return {"message": "Numéro déjà vérifié"}
    result = await send_otp(u["id"], "verify_phone", "sms", u["phone"])
    return {"message": "Code envoyé par SMS", "expires_in": result["expires_in"], "sent": result["sent"]}

@router.post("/phone/verify")
@limiter.limit("10/minute")
async def verify_phone(request: Request, data: PhoneCode, u: dict = Depends(get_unverified_user),
                       session: AsyncSession = Depends(get_session)):
    if not await verify_otp(u["id"], "verify_phone", data.code):
        raise HTTPException(400, "Code incorrect ou expiré")
    user = await session.get(User, parse_uuid(u["id"]))
    user.phone_verified = True
    if user.account_status == "pending_email":
        user.account_status = "pending_review" if user.user_type == "supplier" else "active"
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "Ce numéro est déjà vérifié sur un autre compte")
    await invalidate_user_cache(u["id"])
    return {"message": "Téléphone vérifié", "account_status": user.account_status}

@router.post("/forgot-password-sms")
@limiter.limit("3/minute")
async def forgot_password_sms(request: Request, data: PhoneResetRequest, session: AsyncSession = Depends(get_session)):
    phone = normalize_phone(data.phone)
    user = await _user_by_phone(session, phone) if phone else None
    if user:
        await send_otp(str(user.id), "reset_password", "sms", phone)
    return {"message": "Si ce numéro est associé à un compte, un code a été envoyé."}

@router.post("/reset-password-sms")
@limiter.limit("5/minute")
async def reset_password_sms(request: Request, data: PhoneResetConfirm, session: AsyncSession = Depends(get_session)):
    phone = normalize_phone(data.phone)
    user = await _user_by_phone(session, phone) if phone else None
    if not user or not await verify_otp(str(user.id), "reset_password", data.code):
        raise HTTPException(400, "Code incorrect ou expiré")
    user.password_hash = hash_password(data.password)
    user.must_change_password = False
    user.failed_logins, user.locked_until = 0, None
    await _invalidate_tokens(session, user)
    return {"message": "Mot de passe réinitialisé"}

# ── Secure Email Change ─────────────────────────────────────────────────────
from models.otp import EmailChangeRequest

@router.post("/change-email/initiate")
@limiter.limit("3/minute")
async def initiate_email_change(request: Request, u: dict = Depends(get_current_user)):
    """Step 1: Send OTP to current email for verification."""
    result = await send_otp(u["id"], "change_email", "email", u["email"])
    return {"message": "Code envoyé à votre email actuel", "expires_in": result["expires_in"]}

@router.post("/change-email/confirm")
@limiter.limit("5/minute")
async def confirm_email_change(request: Request, data: EmailChangeRequest, u: dict = Depends(get_current_user),
                               session: AsyncSession = Depends(get_session)):
    """Step 2: Verify OTP from old email + schedule new email activation (24h delay)."""
    # Verify OTP against old email
    valid = await verify_otp(u["id"], "change_email", data.otp_code)
    if not valid:
        raise HTTPException(400, "Code invalide ou expiré")
    # Check new email not taken
    if await _user_by_email(session, data.new_email):
        raise HTTPException(400, "Cet email est déjà utilisé")
    # Schedule activation in 24h
    activation_at = _now() + timedelta(hours=24)
    activation_time = activation_at.isoformat()
    token = secrets.token_urlsafe(32)
    user = await _get_user_row(session, u)
    user.pending_email = data.new_email.strip()
    user.email_change_token = token
    user.email_change_at = activation_at
    await session.commit()
    # Notify old email
    await send_email(u["email"], "Changement d'email programmé — AfriSupply",
        f'<div style="font-family:sans-serif;padding:32px"><h2>Changement d\'email</h2>'
        f'<p>Votre email sera changé pour <b>{data.new_email}</b> dans 24 heures.</p>'
        f'<p>Si vous n\'êtes pas à l\'origine de cette demande, changez immédiatement votre mot de passe.</p>'
        f'<a href="{settings.frontend_url}/change-password" style="background:#FF6A00;color:#fff;padding:14px 28px;border-radius:8px;text-decoration:none">Changer mon mot de passe</a></div>')
    # Send confirmation link to new email
    link = f"{settings.frontend_url}/confirm-email-change?token={token}"
    await send_email(data.new_email, "Confirmez votre nouvel email — AfriSupply",
        f'<div style="font-family:sans-serif;padding:32px"><h2>Confirmer le changement</h2>'
        f'<p>Cliquez pour confirmer ce nouvel email (activation dans 24h) :</p>'
        f'<a href="{link}" style="background:#FF6A00;color:#fff;padding:14px 28px;border-radius:8px;text-decoration:none">Confirmer</a></div>')
    return {"message": "Changement programmé. Confirmation envoyée aux deux adresses.", "activation_at": activation_time}

@router.get("/change-email/activate")
async def activate_email_change(token: str, session: AsyncSession = Depends(get_session)):
    """Step 3: Activate new email after 24h delay."""
    user = (await session.execute(
        select(User).where(User.email_change_token == token))).scalar_one_or_none()
    if not user:
        raise HTTPException(400, "Lien invalide ou expiré")
    if user.email_change_at and user.email_change_at > _now():
        remaining = (user.email_change_at - _now()).total_seconds()
        raise HTTPException(400, f"Activation dans {int(remaining // 3600)}h{int((remaining % 3600) // 60)}min")
    new_email = user.pending_email
    if not new_email:
        raise HTTPException(400, "Aucun changement en attente")
    if await _user_by_email(session, new_email):  # pris entre-temps
        raise HTTPException(400, "Cet email est déjà utilisé")
    user.email = new_email
    user.pending_email = None
    user.email_change_token = None
    user.email_change_at = None
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(400, "Cet email est déjà utilisé")
    await invalidate_user_cache(str(user.id))
    return {"message": f"Email changé avec succès pour {new_email}"}
