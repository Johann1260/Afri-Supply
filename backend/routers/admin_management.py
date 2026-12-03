from fastapi import APIRouter, Depends, HTTPException, Query
from datetime import datetime, timezone
import html, secrets, string, uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AdminLog, BypassAttempt, PaymentTransaction, Product, TradeAssurance, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, require_perm, user_to_dict, invalidate_user_cache
from models.admin_role import AdminCreate, AdminUpdate, ROLE_PERMISSIONS
from services.admin_log_service import log_action
from services.auth_service import hash_password
from services.bypass_service import generate_anonymous_id
from services.email_service import send_email

router = APIRouter(prefix="/admin", tags=["admin-management"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Guards ─────────────────────────────────────────────────────────────────────
async def require_superadmin(u: dict = Depends(get_current_user)) -> dict:
    if u.get("user_type") != "admin":
        raise HTTPException(403, "Accès réservé aux administrateurs")
    if u.get("account_status") != "active":
        raise HTTPException(403, "Compte administrateur suspendu")
    if u.get("admin_role") != "superadmin":
        raise HTTPException(403, "Action réservée aux SuperAdmins")
    return u


async def require_admin_any(u: dict = Depends(get_current_user)) -> dict:
    if u.get("user_type") != "admin":
        raise HTTPException(403, "Accès réservé aux administrateurs")
    if u.get("account_status") != "active":
        raise HTTPException(403, "Compte administrateur suspendu")
    return u


def _admin_view(user: User) -> dict:
    d = user_to_dict(user)
    # Les permissions découlent du rôle (plus stockées par compte)
    d["admin_permissions"] = ROLE_PERMISSIONS.get(user.admin_role or "", {})
    return d


async def _target(session: AsyncSession, uid: str, admin: bool = False) -> User:
    """Compte cible verrouillé. admin=True : doit être un admin ; sinon : ne doit pas l'être."""
    pid = parse_uuid(uid)
    user = (await session.execute(select(User).where(User.id == pid).with_for_update())
            ).scalar_one_or_none() if pid else None
    if admin:
        if not user or user.user_type != "admin":
            raise HTTPException(404, "Admin introuvable")
        return user
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")
    if user.user_type == "admin":
        raise HTTPException(403, "Action impossible sur un compte admin")
    return user


# ══════════════════════════════════════════════════════════════════════════════
# GESTION DES COMPTES ADMIN
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/admins")
async def list_admins(u: dict = Depends(require_superadmin), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(User).where(User.user_type == "admin")
            .order_by(User.created_at).limit(200))).scalars().all()
    return [_admin_view(a) for a in rows]


@router.post("/admins", status_code=201)
async def create_admin(data: AdminCreate, u: dict = Depends(require_superadmin),
                       session: AsyncSession = Depends(get_session)):
    new_id = uuid.uuid4()
    admin = User(id=new_id, full_name=data.full_name.strip(), email=data.email.lower().strip(),
                 password_hash=hash_password(data.password), user_type="admin",
                 admin_role=data.admin_role.value, account_status="active", email_verified=True,
                 anonymous_id=generate_anonymous_id(str(new_id)))
    session.add(admin)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "Email déjà utilisé")
    await log_action(u["id"], u["full_name"], "create_admin",
                     f"Création du compte admin {admin.email} (rôle: {data.admin_role.value})",
                     "admin", str(new_id), session=session)
    await session.commit()
    await session.refresh(admin)
    return _admin_view(admin)


@router.put("/admins/{uid}")
async def update_admin(uid: str, data: AdminUpdate, u: dict = Depends(require_superadmin),
                       session: AsyncSession = Depends(get_session)):
    target = await _target(session, uid, admin=True)
    changed = []
    if data.full_name is not None:
        target.full_name = data.full_name.strip(); changed.append("full_name")
    if data.admin_role is not None:
        if target.id == parse_uuid(u["id"]) and data.admin_role.value != "superadmin":
            raise HTTPException(400, "Impossible de retirer son propre rôle SuperAdmin")
        target.admin_role = data.admin_role.value; changed.append("admin_role")
    if data.is_active is not None:
        if target.id == parse_uuid(u["id"]) and not data.is_active:
            raise HTTPException(400, "Impossible de désactiver son propre compte")
        target.account_status = "active" if data.is_active else "suspended"
        if not data.is_active:
            target.token_invalidated_at = _now()
        changed.append("account_status")
    if changed:
        target.updated_at = _now()
        await log_action(u["id"], u["full_name"], "update_admin",
                         f"Modification du compte admin {target.email}: {changed}", "admin", uid, session=session)
        await session.commit()
        await invalidate_user_cache(uid)
    return _admin_view(target)


@router.delete("/admins/{uid}")
async def deactivate_admin(uid: str, u: dict = Depends(require_superadmin),
                           session: AsyncSession = Depends(get_session)):
    if uid == u["id"]:
        raise HTTPException(400, "Impossible de désactiver son propre compte")
    target = await _target(session, uid, admin=True)
    target.account_status = "suspended"
    target.token_invalidated_at = _now()  # invalide toutes les sessions
    await log_action(u["id"], u["full_name"], "deactivate_admin",
                     f"Désactivation du compte admin {target.email}", "admin", uid, session=session)
    await session.commit()
    await invalidate_user_cache(uid)
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# ACTIONS SUR LES UTILISATEURS
# ══════════════════════════════════════════════════════════════════════════════

async def _set_user_status(session: AsyncSession, uid: str, admin: dict, status: str, action: str,
                           label: str, revoke: bool) -> dict:
    target = await _target(session, uid)
    target.account_status = status
    if revoke:
        target.token_invalidated_at = _now()
    await log_action(admin["id"], admin["full_name"], action, f"{label} de {target.email}", "user", uid,
                     session=session)
    await session.commit()
    await invalidate_user_cache(uid)
    return {"ok": True}


@router.post("/users/{uid}/suspend")
async def suspend_user(uid: str, u: dict = Depends(require_perm("manage_users")),
                       session: AsyncSession = Depends(get_session)):
    return await _set_user_status(session, uid, u, "suspended", "suspend_user", "Suspension", revoke=True)


@router.post("/users/{uid}/ban")
async def ban_user(uid: str, u: dict = Depends(require_perm("manage_users")),
                   session: AsyncSession = Depends(get_session)):
    return await _set_user_status(session, uid, u, "banned", "ban_user", "Bannissement", revoke=True)


@router.post("/users/{uid}/reactivate")
async def reactivate_user(uid: str, u: dict = Depends(require_perm("manage_users")),
                          session: AsyncSession = Depends(get_session)):
    return await _set_user_status(session, uid, u, "active", "reactivate_user", "Réactivation", revoke=False)


@router.post("/users/{uid}/reset-password")
async def reset_user_password(uid: str, u: dict = Depends(require_perm("manage_users")),
                              session: AsyncSession = Depends(get_session)):
    """Génère un mot de passe temporaire, l'envoie par email, invalide toutes les sessions actives."""
    target = await _target(session, uid)
    if target.account_status == "deleted" or not target.email:
        raise HTTPException(400, "Compte supprimé")
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    tmp_pwd = "".join(secrets.choice(alphabet) for _ in range(12))
    target.password_hash = hash_password(tmp_pwd)
    target.must_change_password = True
    target.token_invalidated_at = _now()
    email, name = target.email, target.full_name or "Utilisateur"
    await log_action(u["id"], u["full_name"], "reset_password",
                     f"Réinitialisation du mot de passe de {email} — email envoyé", "user", uid, session=session)
    await session.commit()
    await invalidate_user_cache(uid)

    # Envoyé par email, jamais renvoyé dans la réponse JSON
    body = f"""<p>Bonjour {html.escape(name)},</p>
<p>Un administrateur AfriSupply a réinitialisé votre mot de passe.</p>
<p><strong>Mot de passe temporaire :</strong> <code style="background:#f1f5f9;padding:4px 8px;border-radius:4px;font-size:16px">{html.escape(tmp_pwd)}</code></p>
<p>Connectez-vous et changez ce mot de passe immédiatement.</p>
<p>L'équipe AfriSupply</p>"""
    await send_email(email, "Réinitialisation de votre mot de passe AfriSupply", body)
    return {"ok": True, "message": f"Mot de passe temporaire envoyé à {email}"}


# ══════════════════════════════════════════════════════════════════════════════
# JOURNAL D'ACTIVITÉ
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/logs")
async def get_admin_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    admin_id: str | None = None,
    action: str | None = None,
    u: dict = Depends(require_admin_any),
    session: AsyncSession = Depends(get_session),
):
    conds = []
    if admin_id:
        aid = parse_uuid(admin_id)
        if not aid:
            raise HTTPException(400, "admin_id invalide")
        conds.append(AdminLog.admin_id == aid)
    if action:
        conds.append(AdminLog.action == action)
    logs = (await session.execute(select(AdminLog).where(*conds).order_by(AdminLog.created_at.desc())
            .offset(skip).limit(limit))).scalars().all()
    total = (await session.execute(select(func.count()).select_from(AdminLog).where(*conds))).scalar_one()
    return {"logs": [row_to_dict(x) for x in logs], "total": total, "skip": skip, "limit": limit}


# ══════════════════════════════════════════════════════════════════════════════
# RÉSUMÉ BADGES
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/notifications/summary")
async def notifications_summary(u: dict = Depends(require_admin_any), session: AsyncSession = Depends(get_session)):
    def n(model, *conds):
        return select(func.count()).select_from(model).where(*conds).scalar_subquery()
    row = (await session.execute(select(
        n(User, User.user_type == "supplier", User.account_status == "pending_review"),
        n(Product, Product.is_approved.is_(False), Product.is_available.is_(True)),
        n(TradeAssurance, TradeAssurance.status == "disputed"),
        n(PaymentTransaction, PaymentTransaction.payment_type == "mobile_money", PaymentTransaction.status == "pending"),
        n(BypassAttempt),
    ))).one()
    return dict(zip(("suppliers", "products", "disputes", "momo", "bypass"), row))
