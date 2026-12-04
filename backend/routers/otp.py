from fastapi import APIRouter, Depends, HTTPException, Request
from models.otp import OTPSend, OTPVerify
from dependencies import get_current_user
from services.otp_service import send_otp, verify_otp
from slowapi import Limiter
from services.rate_limit import make_limiter
from slowapi.util import get_remote_address

router = APIRouter(prefix="/otp", tags=["otp"])
limiter = make_limiter()

# Finalités autorisées sur l'endpoint générique. "change_email" et "reset_password" ont leurs
# propres flux dédiés (auth.py) : les exposer ici permettait d'obtenir le code sur une cible arbitraire.
ALLOWED_PURPOSES = {"verify_email", "login_2fa", "order_confirm"}
ALLOWED_CHANNELS = {"email", "sms", "whatsapp"}

@router.post("/send")
@limiter.limit("5/minute")
async def send(request: Request, data: OTPSend, u: dict = Depends(get_current_user)):
    if data.purpose not in ALLOWED_PURPOSES:
        raise HTTPException(400, "Finalité OTP non autorisée")
    if data.channel not in ALLOWED_CHANNELS:
        raise HTTPException(400, "Canal OTP non supporté")
    # La cible vient TOUJOURS du compte : jamais d'adresse/numéro fourni par le client.
    target = u.get("email") if data.channel == "email" else u.get("phone")
    if not target:
        raise HTTPException(400, "Aucune cible disponible pour ce canal")
    result = await send_otp(u["id"], data.purpose, data.channel, target)
    if not result["sent"]:
        raise HTTPException(500, "Échec d'envoi")
    return {"message": "Code envoyé", "expires_in": result["expires_in"]}

@router.post("/verify")
@limiter.limit("10/minute")
async def verify(request: Request, data: OTPVerify, u: dict = Depends(get_current_user)):
    if data.purpose not in ALLOWED_PURPOSES:
        raise HTTPException(400, "Finalité OTP non autorisée")
    valid = await verify_otp(u["id"], data.purpose, data.code)
    if not valid:
        raise HTTPException(400, "Code invalide ou expiré")
    return {"message": "Code vérifié", "verified": True}
