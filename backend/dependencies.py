import json
from fastapi import Depends, HTTPException, Request, Cookie
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from jwt import PyJWTError as JWTError
from typing import Optional
from database import get_redis
from config import get_settings
from db.models import User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_sessionmaker

settings = get_settings()
security = HTTPBearer()
security_optional = HTTPBearer(auto_error=False)

_USER_CACHE_TTL = 60  # secondes — invalidé explicitement sur logout/update/password

def _extract_token(request: Request,
                   credentials: Optional[HTTPAuthorizationCredentials] = None,
                   access_token: Optional[str] = None) -> Optional[str]:
    """Priorité: cookie httpOnly > Authorization header."""
    if access_token:
        return access_token
    if credentials:
        return credentials.credentials
    return None

# Jamais dans le cache ni dans le dict utilisateur passé aux routers.
_SECRET_USER_FIELDS = ("password_hash", "email_verification_token", "password_reset_token",
                       "email_change_token")

def user_to_dict(user: User) -> dict:
    """Ligne users → dict au format historique (ids str, dates ISO).
    token_invalidated_at devient un timestamp (float), comparé au claim `iat` des JWT."""
    d = row_to_dict(user, exclude=_SECRET_USER_FIELDS)
    d["token_invalidated_at"] = (user.token_invalidated_at.timestamp()
                                 if user.token_invalidated_at else None)
    return d

async def _load_user(user_id: str) -> Optional[dict]:
    uid = parse_uuid(user_id)
    if uid is None:
        return None
    async with get_sessionmaker()() as session:
        user = await session.get(User, uid)
        return user_to_dict(user) if user else None

async def _get_user_cached(user_id: str) -> Optional[dict]:
    """Lit le user depuis Redis (TTL 60s) ou PostgreSQL. Réduit la charge DB sur chaque requête auth."""
    r = await get_redis()
    if r:
        try:
            cached = await r.get(f"user_cache:{user_id}")
            if cached:
                return json.loads(cached)
        except Exception:
            pass
    user = await _load_user(user_id)
    if user and r:
        try:
            await r.setex(f"user_cache:{user_id}", _USER_CACHE_TTL, json.dumps(user, default=str))
        except Exception:
            pass
    return user

async def invalidate_user_cache(user_id: str) -> None:
    """Invalider le cache user — appeler sur logout, changement password, mise à jour profil."""
    r = await get_redis()
    if r:
        try:
            await r.delete(f"user_cache:{user_id}")
        except Exception:
            pass

async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    access_token: Optional[str] = Cookie(default=None),
):
    return await _resolve_user(request, credentials, access_token, allow_unverified=False)

async def get_unverified_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    access_token: Optional[str] = Cookie(default=None),
):
    """Comme get_current_user, mais accepte un compte qui n'a encore vérifié ni email ni téléphone
    (réservé aux routes de vérification)."""
    return await _resolve_user(request, credentials, access_token, allow_unverified=True)

async def _resolve_user(request, credentials, access_token, allow_unverified: bool):
    token = _extract_token(request, credentials, access_token)
    if not token:
        raise HTTPException(status_code=401, detail="Non authentifié")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token")
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        user = await _get_user_cached(user_id)
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        status = user.get("account_status", "active")
        if status == "pending_email" and not allow_unverified:
            raise HTTPException(status_code=403, detail="Veuillez confirmer votre email ou votre téléphone")
        if status in ("inactive", "suspended", "banned", "rejected", "deleted"):
            raise HTTPException(status_code=403, detail="Compte désactivé")
        # Invalider les tokens émis avant token_invalidated_at (logout, password change)
        invalidated_at = user.get("token_invalidated_at")
        if invalidated_at:
            token_iat = payload.get("iat", 0)
            if token_iat < invalidated_at:
                raise HTTPException(status_code=401, detail="Session expirée — reconnectez-vous")
        return user
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    access_token: Optional[str] = Cookie(default=None),
):
    token = _extract_token(request, credentials, access_token)
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None
        user = await _get_user_cached(user_id)
        if not user:
            return None
        if user.get("account_status") in ("pending_email", "inactive", "suspended", "banned", "rejected", "deleted"):
            return None
        invalidated_at = user.get("token_invalidated_at")
        if invalidated_at and payload.get("iat", 0) < invalidated_at:
            return None
        return user
    except JWTError:
        return None

async def require_admin(current_user: dict = Depends(get_current_user)):
    """N'importe quel admin actif. Pour une action sensible, préférer require_perm(...)."""
    if current_user.get("user_type") != "admin":
        raise HTTPException(status_code=403, detail="Admins uniquement")
    if current_user.get("account_status") != "active":
        raise HTTPException(status_code=403, detail="Compte administrateur suspendu")
    return current_user

def require_perm(perm: str):
    """Garde par permission RBAC (voir models/admin_role.ROLE_PERMISSIONS). Fail-closed."""
    from models.admin_role import has_permission

    async def _guard(current_user: dict = Depends(require_admin)) -> dict:
        if not has_permission(current_user, perm):
            raise HTTPException(status_code=403, detail=f"Permission manquante : {perm}")
        return current_user
    return _guard

async def require_supplier(current_user: dict = Depends(get_current_user)):
    if current_user.get("user_type") != "supplier":
        raise HTTPException(status_code=403, detail="Fournisseurs uniquement")
    return current_user

async def require_active_supplier(current_user: dict = Depends(get_current_user)):
    if current_user.get("user_type") != "supplier":
        raise HTTPException(status_code=403, detail="Fournisseurs uniquement")
    if current_user.get("account_status") != "active":
        raise HTTPException(status_code=403, detail="Compte fournisseur non approuvé")
    return current_user

async def require_onboarding_supplier(current_user: dict = Depends(get_current_user)):
    """Fournisseur actif ou en cours de vérification : prépare son catalogue (non publié avant
    approbation du compte et des produits)."""
    if current_user.get("user_type") != "supplier":
        raise HTTPException(status_code=403, detail="Fournisseurs uniquement")
    if current_user.get("account_status") not in ("active", "pending_review"):
        raise HTTPException(status_code=403, detail="Compte fournisseur non approuvé")
    return current_user
