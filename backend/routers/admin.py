from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import FileResponse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import uuid, re
from typing import Optional
from html import escape as html_escape

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (Actualite, BypassAttempt, Category, Dispute, Order, OrderItem, PaymentTransaction, Product, ProductReport, RFQ,
                       Refund, TradeAssurance, User)
from pydantic import BaseModel, Field
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import require_admin, require_perm, user_to_dict, invalidate_user_cache
from services.email_service import send_email, tpl_approved, tpl_rejected
from services.cache_service import CATEGORIES_KEY, cache_del, cache_del_pattern
from config import get_settings
from models.common import CategoryCreate
from models.actualite import ActualiteCreate, ActualiteUpdate
from services.admin_log_service import log_action
from services.badge_service import ADMIN_ASSIGNABLE_BADGES
from services.notification_service import add_notification
from services import delivery_service as delivery
from services import order_service as order_svc
from services import storage_service as storage


router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()

def _now() -> datetime:
    return datetime.now(timezone.utc)

async def _user_or_404(session: AsyncSession, user_id: str, lock: bool = False) -> User:
    uid = parse_uuid(user_id)
    q = select(User).where(User.id == uid)
    if lock: q = q.with_for_update()
    user = (await session.execute(q)).scalar_one_or_none() if uid else None
    if not user: raise HTTPException(404, "Utilisateur non trouvé")
    return user

def _admin_user_view(user: User) -> dict:
    d = user_to_dict(user)  # jamais de hash ni de jeton
    d["token_invalidated_at"] = user.token_invalidated_at.isoformat() if user.token_invalidated_at else None
    return d

@router.get("/users")
async def get_users(u: dict = Depends(require_perm("view_users")), skip: int = Query(0, ge=0),
                    limit: int = Query(50, ge=1, le=500), user_type: str = None, account_status: str = None,
                    session: AsyncSession = Depends(get_session)):
    conds = []
    if user_type: conds.append(User.user_type == user_type)
    if account_status: conds.append(User.account_status == account_status)
    users = (await session.execute(select(User).where(*conds).order_by(User.created_at.desc())
             .offset(skip).limit(limit))).scalars().all()
    return [_admin_user_view(x) for x in users]

@router.get("/stats")
async def get_stats(u: dict = Depends(require_admin), session: AsyncSession = Depends(get_session)):
    counts = (await session.execute(select(User.user_type, User.account_status, func.count())
              .group_by(User.user_type, User.account_status))).all()
    def _uc(type_=None, status=None):
        return sum(n for t, s, n in counts if (type_ is None or t == type_) and (status is None or s == status))
    one = lambda q: session.execute(q)  # noqa: E731
    revenue = (await one(select(func.coalesce(func.sum(Order.total), 0)).where(Order.payment_status == "paid"))).scalar_one()
    totals = (await one(select(
        select(func.count()).select_from(Order).scalar_subquery(),
        select(func.count()).select_from(Product).scalar_subquery(),
        select(func.count()).select_from(Category).scalar_subquery(),
        select(func.count()).select_from(BypassAttempt).scalar_subquery(),
        select(func.count()).select_from(RFQ).where(RFQ.status.in_(("open", "comparing"))).scalar_subquery(),
    ))).one()
    recent = (await one(select(Order.order_number, Order.status, Order.total, Order.created_at)
              .order_by(Order.created_at.desc()).limit(8))).all()
    recent_activity = [{"type": "order", "title": f"Commande {n}", "description": f"{st} — {t:,.0f} XAF",
                        "time": c.isoformat()} for n, st, t, c in recent]
    # A6.1 : revenu de la plateforme (commissions) et liquidité des demandes de devis (90 jours)
    since = _now() - timedelta(days=90)
    commission = (await one(select(func.coalesce(func.sum(Order.commission_amount), 0)).where(
        Order.payment_status == "paid", Order.status.not_in(("cancelled", "refunded"))))).scalar_one()
    gmv_30 = (await one(select(func.coalesce(func.sum(Order.total), 0)).where(
        Order.payment_status == "paid", Order.created_at >= _now() - timedelta(days=30)))).scalar_one()
    rfq_n, rfq_quoted, rfq_quotes = (await one(select(
        func.count(), func.count().filter(RFQ.quote_count > 0), func.coalesce(func.sum(RFQ.quote_count), 0))
        .where(RFQ.created_at >= since))).one()
    return {
        "platform_revenue": float(commission), "gmv_30d": float(gmv_30),
        "rfq_90d": rfq_n, "rfq_liquidity": round(100 * rfq_quoted / rfq_n, 1) if rfq_n else None,
        "quotes_per_rfq": round(rfq_quotes / rfq_n, 1) if rfq_n else None,
        "total_users": _uc(),
        "total_buyers": _uc(type_="buyer"),
        "total_suppliers": _uc(type_="supplier"),
        "active_suppliers": _uc(type_="supplier", status="active"),
        "pending_suppliers": _uc(status="pending_review"),
        "total_orders": totals[0], "total_products": totals[1], "total_categories": totals[2],
        "total_revenue": float(revenue), "revenue": float(revenue),
        "bypass_attempts": totals[3],
        "active_rfqs": totals[4],
        "recent_activity": recent_activity,
    }

@router.get("/revenue")
async def get_revenue(u: dict = Depends(require_perm("view_orders")), session: AsyncSession = Depends(get_session)):
    month = func.to_char(func.date_trunc("month", Order.created_at), "YYYY-MM").label("month")
    rows = (await session.execute(select(month, func.sum(Order.total), func.count())
            .where(Order.payment_status == "paid").group_by(month).order_by(month))).all()
    return [{"_id": m, "total": float(t), "count": n} for m, t, n in rows]

@router.get("/orders")
async def get_orders(u: dict = Depends(require_perm("view_orders")), skip: int = Query(0, ge=0),
                     limit: int = Query(100, ge=1, le=500), session: AsyncSession = Depends(get_session)):
    from routers.orders import _order_dict
    rows = (await session.execute(select(Order).order_by(Order.created_at.desc()).offset(skip).limit(limit))).scalars().all()
    return [_order_dict(o, u["id"]) for o in rows]

@router.get("/products")
async def get_products(u: dict = Depends(require_perm("manage_products")), skip: int = Query(0, ge=0),
                       limit: int = Query(100, ge=1, le=500), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Product).order_by(Product.created_at.desc()).offset(skip).limit(limit))).scalars().all()
    return [row_to_dict(p, exclude=("rating_sum",)) for p in rows]

@router.get("/suppliers/pending")
async def get_pending_suppliers(u: dict = Depends(require_perm("approve_supplier")),
                                session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(User).where(User.user_type == "supplier",
            User.account_status == "pending_review").order_by(User.created_at.desc()).limit(100))).scalars().all()
    return [_admin_user_view(x) for x in rows]

@router.get("/bypass-attempts")
async def get_bypass(u: dict = Depends(require_perm("view_users")), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(BypassAttempt).order_by(BypassAttempt.created_at.desc()).limit(100))).scalars().all()
    return [row_to_dict(b) for b in rows]

# ── Pièces KYC (bucket privé) ────────────────────────────────────────────────
async def _document_ref(session: AsyncSession, user_id: str, index: int) -> str:
    user = await _user_or_404(session, user_id)
    docs = user.company_documents or []
    if not 0 <= index < len(docs):
        raise HTTPException(404, "Document introuvable")
    return docs[index]

@router.get("/users/{user_id}/documents/{index}")
async def get_document_link(user_id: str, index: int, u: dict = Depends(require_perm("approve_supplier")),
                            session: AsyncSession = Depends(get_session)):
    """Lien d'accès à une pièce KYC : URL signée Supabase (5 min), ou, en stockage local,
    chemin de l'API à télécharger avec le jeton admin."""
    ref = await _document_ref(session, user_id, index)
    try:
        url = await storage.signed_document_url(ref) if not ref.startswith("/") else None
    except ValueError:
        raise HTTPException(404, "Document introuvable")
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    await log_action(u["id"], u.get("full_name", "Admin"), "view_document",
                     f"Consultation du document {index + 1}", "user", user_id, session=session)
    await session.commit()
    if url:
        return {"url": url, "expires_in": 300}
    return {"url": f"/api/admin/users/{user_id}/documents/{index}/raw", "expires_in": None}

@router.get("/users/{user_id}/documents/{index}/raw")
async def get_document_raw(user_id: str, index: int, u: dict = Depends(require_perm("approve_supplier")),
                           session: AsyncSession = Depends(get_session)):
    """Repli stockage local uniquement (dev, ou documents pas encore migrés vers Supabase)."""
    ref = await _document_ref(session, user_id, index)
    path = storage.local_document_path(ref)
    if not path:
        raise HTTPException(404, "Document introuvable")
    return FileResponse(path, headers={"Cache-Control": "no-store"})

async def _set_status(session: AsyncSession, user_id: str, admin: dict, status: str, action: str,
                      revoke: bool = False) -> User:
    user = await _user_or_404(session, user_id, lock=True)
    if user.user_type == "admin":
        raise HTTPException(403, "Action impossible sur un compte admin")
    user.account_status = status
    if revoke:
        user.token_invalidated_at = _now()  # coupe les sessions en cours
    await log_action(admin["id"], admin.get("full_name", "Admin"), action,
                     f"{action} : {user.email}", "user", user_id, session=session)
    await session.commit()
    await invalidate_user_cache(user_id)
    return user

@router.put("/users/{user_id}/approve")
async def approve_user(user_id: str, u: dict = Depends(require_perm("approve_supplier")),
                       session: AsyncSession = Depends(get_session)):
    user = await _user_or_404(session, user_id, lock=True)
    user.kyc_note = None
    user = await _set_status(session, user_id, u, "active", "approve_user")
    await send_email(user.email, "Compte activé — AfriSupply", tpl_approved(user.full_name))
    return {"message": "Approuvé"}

# Legacy POST compat
@router.post("/approve-supplier/{user_id}")
async def approve_supplier_legacy(user_id: str, u: dict = Depends(require_perm("approve_supplier")),
                                  session: AsyncSession = Depends(get_session)):
    return await approve_user(user_id, u, session)

class _Reason(BaseModel):
    reason: str = Field("", max_length=1000)

@router.put("/users/{user_id}/reject")
async def reject_user(user_id: str, data: _Reason | None = None, u: dict = Depends(require_perm("approve_supplier")),
                      session: AsyncSession = Depends(get_session)):
    reason = (data.reason if data else "").strip()
    user = await _user_or_404(session, user_id, lock=True)
    user.kyc_note = reason or None
    user = await _set_status(session, user_id, u, "rejected", "reject_user", revoke=True)
    body = tpl_rejected(user.full_name)
    if reason:
        body += f"<p><b>Motif :</b> {html_escape(reason)}</p>"
    await send_email(user.email, "Statut de votre dossier — AfriSupply", body)
    return {"message": "Rejeté"}

@router.put("/users/{user_id}/request-info")
async def request_kyc_complement(user_id: str, data: _Reason, u: dict = Depends(require_perm("approve_supplier")),
                                 session: AsyncSession = Depends(get_session)):
    """Dossier incomplet : le fournisseur voit le motif dans son espace et renvoie les pièces."""
    reason = data.reason.strip()
    if len(reason) < 5: raise HTTPException(400, "Précisez ce qui manque")
    user = await _user_or_404(session, user_id, lock=True)
    if user.user_type != "supplier": raise HTTPException(400, "Fournisseurs uniquement")
    user.kyc_note = reason
    user.account_status = "pending_review"
    add_notification(session, user.id, "account", "Complément demandé pour votre dossier", reason)
    await log_action(u["id"], u.get("full_name", "Admin"), "request_kyc_info", f"Complément demandé à {user.email} : {reason}",
                     "user", user_id, session=session)
    await session.commit()
    await invalidate_user_cache(user_id)
    await send_email(user.email, "Complément demandé — AfriSupply",
                     f"<p>Bonjour {html_escape(user.full_name)},</p><p>Pour finaliser la vérification de votre dossier, "
                     f"nous avons besoin de :</p><p><b>{html_escape(reason)}</b></p><p>Connectez-vous pour envoyer les pièces.</p>")
    if user.phone and user.phone_verified:
        from services.otp_service import send_sms
        await send_sms(user.phone, "AfriSupply : un complément est demandé pour votre dossier fournisseur. Connectez-vous pour le voir.")
    return {"message": "Complément demandé"}

@router.post("/reject-supplier/{user_id}")
async def reject_supplier_legacy(user_id: str, u: dict = Depends(require_perm("approve_supplier")),
                                 session: AsyncSession = Depends(get_session)):
    return await reject_user(user_id, None, u, session)

@router.put("/users/{user_id}/suspend")
async def suspend_user(user_id: str, u: dict = Depends(require_perm("manage_users")),
                       session: AsyncSession = Depends(get_session)):
    await _set_status(session, user_id, u, "suspended", "suspend_user", revoke=True)
    return {"message": "Suspendu"}

@router.delete("/users/{user_id}")
async def delete_user(user_id: str, u: dict = Depends(require_perm("manage_users")),
                      session: AsyncSession = Depends(get_session)):
    """Soft-delete: anonymise l'utilisateur + désactive ses produits + invalide ses sessions.
    On ne supprime jamais physiquement (intégrité référentielle commandes/RFQ/messages)."""
    target = await _user_or_404(session, user_id, lock=True)
    if target.user_type == "admin": raise HTTPException(400, "Suppression d'un admin interdite")
    now = _now()
    for k, v in dict(account_status="deleted", email=f"deleted-{str(target.id)[:8]}@deleted.afrisupply.local",
                     full_name="[Compte supprimé]", company_name=None, phone=None, city=None, country=None,
                     company_documents=[], deleted_at=now, token_invalidated_at=now, password_hash=None,
                     email_verification_token=None, password_reset_token=None, email_change_token=None,
                     pending_email=None, nui=None, rc_number=None).items():
        setattr(target, k, v)
    await session.execute(update(Product).where(Product.supplier_id == target.id)
                          .values(is_available=False, is_approved=False))
    await log_action(u["id"], u.get("full_name", "Admin"), "delete_user", f"Anonymisation du compte {user_id}",
                     "user", user_id, session=session)
    await session.commit()
    await invalidate_user_cache(user_id)
    await cache_del_pattern("popular:*")
    await cache_del_pattern(f"supplier:{user_id}*")
    return {"message": "Compte anonymisé et désactivé"}

async def _product_or_404(session: AsyncSession, product_id: str) -> Product:
    pid = parse_uuid(product_id)
    p = await session.get(Product, pid) if pid else None
    if not p: raise HTTPException(404, "Produit non trouvé")
    return p

@router.put("/products/{product_id}/approve")
async def approve_product(product_id: str, u: dict = Depends(require_perm("manage_products")),
                          session: AsyncSession = Depends(get_session)):
    p = await _product_or_404(session, product_id)
    owner = await session.get(User, p.supplier_id)
    if not owner or owner.account_status != "active":
        raise HTTPException(409, "Le fournisseur n'est pas encore vérifié : approuvez d'abord son dossier")
    p.is_approved, p.is_available, p.is_hidden, p.reject_reason = True, True, False, None
    add_notification(session, p.supplier_id, "product", "Produit approuvé", f"« {p.name} » est en ligne.", p.id)
    await session.commit()
    await cache_del_pattern("popular:*")
    return {"message": "Produit approuvé"}

@router.put("/products/{product_id}/reject")
async def reject_product(product_id: str, data: Optional[_Reason] = None,
                         u: dict = Depends(require_perm("manage_products")),
                         session: AsyncSession = Depends(get_session)):
    """Refus motivé : le fournisseur voit la raison, corrige et redemande la validation."""
    p = await _product_or_404(session, product_id)
    reason = (data.reason.strip() if data else "") or None
    p.is_approved, p.is_available, p.reject_reason = False, False, reason
    add_notification(session, p.supplier_id, "product", "Produit refusé",
                     f"« {p.name} » n'a pas été validé." + (f" Motif : {reason}" if reason else ""), p.id)
    await log_action(u["id"], u.get("full_name", "Admin"), "reject_product", reason or "", "product",
                     product_id, session=session)
    await session.commit()
    await cache_del_pattern("popular:*")
    await cache_del_pattern(f"product:{product_id}:*")
    return {"message": "Produit refusé"}

@router.put("/products/{product_id}/hide")
async def hide_product(product_id: str, data: _Reason, u: dict = Depends(require_perm("manage_products")),
                       session: AsyncSession = Depends(get_session)):
    """Retrait d'un produit déjà en ligne (signalement fondé, contrefaçon…). Le fournisseur ne peut
    pas le remettre en ligne lui-même."""
    if not data.reason.strip(): raise HTTPException(400, "Motif requis")
    p = await _product_or_404(session, product_id)
    p.is_approved, p.is_available, p.is_hidden, p.reject_reason = False, False, True, data.reason.strip()
    add_notification(session, p.supplier_id, "product", "Produit retiré",
                     f"« {p.name} » a été retiré du catalogue. Motif : {data.reason.strip()}", p.id)
    await session.execute(update(ProductReport).where(ProductReport.product_id == p.id,
        ProductReport.status == "open").values(status="actioned", handled_by=parse_uuid(u["id"]),
                                                handled_at=_now()))
    await log_action(u["id"], u.get("full_name", "Admin"), "hide_product", data.reason, "product",
                     product_id, session=session)
    await session.commit()
    await cache_del_pattern("popular:*")
    await cache_del_pattern(f"product:{product_id}:*")
    return {"message": "Produit retiré du catalogue"}

@router.get("/product-reports")
async def list_product_reports(status: str = "open", u: dict = Depends(require_perm("manage_products")),
                               session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(
        select(ProductReport, Product.name, Product.supplier_id).join(Product, Product.id == ProductReport.product_id)
        .where(ProductReport.status == status).order_by(ProductReport.created_at.desc()).limit(200))).all()
    return [{**row_to_dict(r), "product_name": name, "supplier_id": str(sid)} for r, name, sid in rows]

@router.put("/product-reports/{report_id}/dismiss")
async def dismiss_product_report(report_id: str, u: dict = Depends(require_perm("manage_products")),
                                 session: AsyncSession = Depends(get_session)):
    rid = parse_uuid(report_id)
    r = await session.get(ProductReport, rid) if rid else None
    if not r: raise HTTPException(404, "Signalement non trouvé")
    r.status, r.handled_by, r.handled_at = "dismissed", parse_uuid(u["id"]), _now()
    await session.commit()
    return {"message": "Signalement classé"}

@router.get("/categories")
async def get_categories(u: dict = Depends(require_perm("manage_products")), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Category).order_by(Category.name))).scalars().all()
    return [row_to_dict(c) for c in rows]

@router.post("/categories")
async def create_category(data: CategoryCreate, u: dict = Depends(require_perm("manage_products")),
                          session: AsyncSession = Depends(get_session)):
    cat = Category(**data.model_dump(exclude_none=True))
    session.add(cat)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "Une catégorie porte déjà ce nom")
    await session.refresh(cat)
    await cache_del(CATEGORIES_KEY)
    await cache_del_pattern("cat:*")
    return row_to_dict(cat)

@router.delete("/categories/{cat_id}")
async def delete_category(cat_id: str, force: bool = False, u: dict = Depends(require_perm("manage_products")),
                          session: AsyncSession = Depends(get_session)):
    """Refuse la suppression si des produits utilisent encore la catégorie.
    Passe ?force=true pour réassigner les produits orphelins (category_id=null)."""
    cid = parse_uuid(cat_id)
    cat = await session.get(Category, cid) if cid else None
    if not cat: raise HTTPException(404, "Catégorie non trouvée")
    used = (await session.execute(select(func.count()).select_from(Product).where(Product.category_id == cid))).scalar_one()
    if used > 0 and not force:
        raise HTTPException(409, f"{used} produit(s) utilisent cette catégorie. Utilisez ?force=true pour les détacher.")
    # La clé étrangère (ON DELETE SET NULL) détache les produits restants
    await session.delete(cat)
    await session.commit()
    await cache_del(CATEGORIES_KEY)
    await cache_del_pattern("cat:*")
    return {"message": "Catégorie supprimée", "products_detached": used if force else 0}

@router.get("/payment-transactions/pending-momo")
async def list_pending_momo(u: dict = Depends(require_perm("manage_momo")), session: AsyncSession = Depends(get_session)):
    """Liste des paiements Mobile Money en attente de validation manuelle admin."""
    rows = (await session.execute(select(PaymentTransaction, User.email, User.full_name)
            .join(User, User.id == PaymentTransaction.user_id)
            .where(PaymentTransaction.payment_type == "mobile_money", PaymentTransaction.status == "pending")
            .order_by(PaymentTransaction.created_at.desc()).limit(200))).all()
    out = []
    for tx, email, name in rows:
        d = row_to_dict(tx)
        d.update(amount=d["amount_xaf"], buyer_email=email, buyer_name=name)
        out.append(d)
    return out

@router.get("/payment-transactions/pending-transfers")
async def list_pending_transfers(u: dict = Depends(require_perm("manage_momo")), session: AsyncSession = Depends(get_session)):
    """Virements bancaires annoncés, en attente de réception sur le compte séquestre."""
    rows = (await session.execute(select(PaymentTransaction, User.email, User.full_name, User.company_name)
            .join(User, User.id == PaymentTransaction.user_id)
            .where(PaymentTransaction.payment_type == "bank_transfer", PaymentTransaction.status == "pending")
            .order_by(PaymentTransaction.expires_at).limit(200))).all()
    return [{**row_to_dict(tx), "amount": float(tx.amount_xaf), "reference": f"AFS-{str(tx.id)[:8].upper()}",
             "buyer_email": e, "buyer_name": c or n} for tx, e, n, c in rows]

@router.get("/refunds")
async def list_refunds(status: str = Query("pending", pattern="^(pending|completed)$"),
                       u: dict = Depends(require_perm("manage_escrow")), session: AsyncSession = Depends(get_session)):
    """Sommes dues aux acheteurs (« pending ») ou déjà versées (« completed »)."""
    rows = (await session.execute(select(Refund, User.email, User.full_name, Order.order_number)
            .join(User, User.id == Refund.buyer_id).outerjoin(Order, Order.id == Refund.order_id)
            .where(Refund.status == status).order_by(Refund.created_at.desc()).limit(200))).all()
    out = []
    for r, email, name, number in rows:
        d = row_to_dict(r)
        d.update(buyer_email=email, buyer_name=name, order_number=number)
        out.append(d)
    return out

class _RefundDone(BaseModel):
    reference: str = Field(..., min_length=3, max_length=120, description="Référence de l'opération de remboursement")
    method: str = Field("mobile_money", pattern="^(mobile_money|bank_transfer|card|cash)$")

@router.post("/refunds/{refund_id}/complete")
async def complete_refund(refund_id: str, data: _RefundDone, u: dict = Depends(require_perm("manage_escrow")),
                          session: AsyncSession = Depends(get_session)):
    """L'admin a versé l'argent : la ligne est soldée avec la référence de l'opération."""
    rid = parse_uuid(refund_id)
    r = (await session.execute(select(Refund).where(Refund.id == rid).with_for_update())
         ).scalar_one_or_none() if rid else None
    if not r: raise HTTPException(404, "Remboursement non trouvé")
    if r.status == "completed": raise HTTPException(400, "Remboursement déjà soldé")
    r.status, r.reference, r.method = "completed", data.reference.strip(), data.method
    r.completed_at, r.completed_by = _now(), parse_uuid(u["id"])
    add_notification(session, r.buyer_id, "order", "Remboursement versé",
                     f"{r.amount:,.0f} XAF vous ont été remboursés (référence {r.reference}).", r.order_id)
    await log_action(u["id"], u.get("full_name", "Admin"), "complete_refund",
                     f"Remboursement {refund_id} soldé : {r.amount} XAF, réf. {r.reference}", "refund", refund_id,
                     session=session)
    await session.commit()
    return row_to_dict(r)

@router.get("/trade-assurance")
async def get_all_escrows(u: dict = Depends(require_perm("manage_escrow")), skip: int = Query(0, ge=0),
                          limit: int = Query(50, ge=1, le=200), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(TradeAssurance).order_by(TradeAssurance.created_at.desc())
            .offset(skip).limit(limit))).scalars().all()
    return [row_to_dict(t) for t in rows]

@router.get("/disputes")
async def get_all_disputes(u: dict = Depends(require_perm("manage_escrow")), skip: int = Query(0, ge=0),
                           status: str | None = Query(None, pattern="^(open|resolved|rejected)$"),
                           limit: int = Query(50, ge=1, le=200), session: AsyncSession = Depends(get_session)):
    """File des litiges : ouverts d'abord, les plus anciens en tête, avec leur âge et le montant en jeu."""
    q = select(Dispute, Order.order_number, Order.total, Order.reception_status).join(Order, Order.id == Dispute.order_id)
    if status:
        q = q.where(Dispute.status == status)
    rows = (await session.execute(q.order_by((Dispute.status != "open"), Dispute.created_at)
                                  .offset(skip).limit(limit))).all()
    now = _now()
    out = []
    for d, number, total, reception in rows:
        x = row_to_dict(d)
        x.update(order_number=number, order_total=float(total), reception_status=reception,
                 age_days=round((((d.resolved_at or now) - d.created_at).total_seconds()) / 86400, 1))
        out.append(x)
    return out

class _DisputeDecision(BaseModel):
    decision: str | None = Field(None, pattern="^(refund_full|refund_partial|release)$")
    resolution: str | None = Field(None, pattern="^(refunded|released)$")  # ancien format
    refund_amount: float | None = Field(None, gt=0)
    note: str = Field("", max_length=2000)

@router.put("/disputes/{dispute_id}/resolve")
async def resolve_dispute(dispute_id: str, data: _DisputeDecision, u: dict = Depends(require_perm("manage_escrow")),
                          session: AsyncSession = Depends(get_session)):
    """Décision exécutée immédiatement : remboursement total, partiel (le reste payé au fournisseur),
    ou libération au fournisseur."""
    did = parse_uuid(dispute_id)
    dispute = (await session.execute(select(Dispute).where(Dispute.id == did).with_for_update())
               ).scalar_one_or_none() if did else None
    if not dispute: raise HTTPException(404, "Litige non trouvé")
    if dispute.status != "open": raise HTTPException(400, "Litige déjà traité")
    decision = data.decision or {"refunded": "refund_full", "released": "release", None: "refund_full"}[data.resolution]
    order = (await session.execute(select(Order).where(Order.id == dispute.order_id).with_for_update())).scalar_one()
    ta = await order_svc.lock_order_ta(session, order.id)
    if ta is None or ta.status not in ("held", "disputed"):
        raise HTTPException(409, "Séquestre déjà soldé")
    now = _now()
    refund = Decimal("0")
    if decision == "refund_full":
        refund = order.total
        ta.status, ta.released_at = "refunded", now
        order.status, order.payment_status, order.ta_status = "refunded", "refunded", "refunded"
    elif decision == "refund_partial":
        if not data.refund_amount: raise HTTPException(400, "Montant du remboursement partiel requis")
        refund = Decimal(str(data.refund_amount)).quantize(Decimal("1"))
        if refund >= order.total: raise HTTPException(400, "Montant ≥ total : choisissez le remboursement total")
        await order_svc.release_escrow(session, order, ta, refunded=refund,
                                       note=f"Litige tranché : {refund:,.0f} XAF remboursés, solde au fournisseur")
    else:
        await order_svc.release_escrow(session, order, ta, note="Litige tranché en faveur du fournisseur")
    if refund:
        order.refunded_amount = order.refunded_amount + refund
        delivery.add_refund(session, buyer_id=dispute.buyer_id, amount=refund, reason="dispute",
                            details=f"Litige {order.order_number} : {data.note}"[:1000], order_id=order.id,
                            payment_transaction_id=order.payment_transaction_id)
    dispute.status, dispute.decision, dispute.refund_amount = "resolved", decision, refund or None
    dispute.resolution = {"refund_full": "refunded", "refund_partial": "partial", "release": "released"}[decision]
    dispute.admin_note, dispute.resolved_at, dispute.resolved_by = data.note or None, now, parse_uuid(u["id"])
    texts = {"refund_full": f"Remboursement total de l'acheteur ({refund:,.0f} XAF).",
             "refund_partial": f"{refund:,.0f} XAF remboursés à l'acheteur, le solde est payé au fournisseur.",
             "release": "Fonds libérés au fournisseur."}
    for party in (dispute.buyer_id, dispute.supplier_id):
        add_notification(session, party, "order", f"Litige tranché — {order.order_number}",
                         texts[decision] + (f" Motif : {data.note}" if data.note else ""), order.id)
    await log_action(u["id"], u.get("full_name", "Admin"), "resolve_dispute",
                     f"Litige {dispute_id} : {decision} {refund} XAF", "dispute", dispute_id, session=session)
    await session.commit()
    return {"message": "Litige tranché", "decision": decision, "refunded": float(refund)}

@router.post("/orders/{order_id}/cancel")
async def admin_cancel_order(order_id: str, data: dict, u: dict = Depends(require_perm("manage_escrow")),
                             session: AsyncSession = Depends(get_session)):
    """Annulation par l'administration (fraude, fournisseur injoignable) d'une commande non expédiée."""
    oid = parse_uuid(order_id)
    order = (await session.execute(select(Order).where(Order.id == oid).with_for_update())
             ).scalar_one_or_none() if oid else None
    if not order: raise HTTPException(404, "Commande non trouvée")
    if order.status not in ("pending", "confirmed", "processing", "quality_check"):
        raise HTTPException(400, "Commande expédiée ou clôturée : passez par un litige")
    reason = str(data.get("reason") or "").strip()
    if len(reason) < 3: raise HTTPException(400, "Motif requis")
    await order_svc.cancel_order(session, order, by="admin", reason=reason, actor_id=parse_uuid(u["id"]))
    await log_action(u["id"], u.get("full_name", "Admin"), "cancel_order",
                     f"Commande {order.order_number} annulée : {reason}", "order", order_id, session=session)
    await session.commit()
    return {"message": "Commande annulée et remboursement enregistré"}

# ── Actualites ────────────────────────────────────────────────────────────────

def _slug(title: str) -> str:
    s = re.sub(r"[^\w\s-]", "", title.lower())
    return re.sub(r"[\s_-]+", "-", s).strip("-")[:120] or "actualite"

async def _actualite_dict(session: AsyncSession, a: Actualite) -> dict:
    d = row_to_dict(a)
    d["author_name"] = (await session.execute(select(User.full_name).where(User.id == a.author_id))
                        ).scalar_one_or_none() if a.author_id else None
    return d

async def _actualite_or_404(session: AsyncSession, aid: str) -> Actualite:
    pid = parse_uuid(aid)
    a = await session.get(Actualite, pid) if pid else None
    if not a: raise HTTPException(404, "Actualite non trouvee")
    return a

@router.get("/actualites")
async def list_actualites(published_only: bool = False, u: dict = Depends(require_perm("manage_actualites")),
                          session: AsyncSession = Depends(get_session)):
    conds = [Actualite.is_published.is_(True)] if published_only else []
    rows = (await session.execute(select(Actualite, User.full_name).outerjoin(User, User.id == Actualite.author_id)
            .where(*conds).order_by(Actualite.created_at.desc()).limit(200))).all()
    return [{**row_to_dict(a), "author_name": name} for a, name in rows]

@router.post("/actualites", status_code=201)
async def create_actualite(data: ActualiteCreate, u: dict = Depends(require_perm("manage_actualites")),
                           session: AsyncSession = Depends(get_session)):
    fields = data.model_dump(exclude_none=True)
    base = _slug(data.title)
    taken = (await session.execute(select(Actualite.id).where(Actualite.slug == base))).first()
    a = Actualite(**fields, author_id=parse_uuid(u["id"]),
                  slug=f"{base[:113]}-{uuid.uuid4().hex[:6]}" if taken else base,
                  published_at=_now() if data.is_published else None)
    session.add(a)
    await session.flush()
    await log_action(u["id"], u["full_name"], "create_actualite", f"Création actualité: {data.title}",
                     "actualite", str(a.id), session=session)
    await session.commit()
    await session.refresh(a)
    return await _actualite_dict(session, a)

@router.put("/actualites/{aid}")
async def update_actualite(aid: str, data: ActualiteUpdate, u: dict = Depends(require_perm("manage_actualites")),
                           session: AsyncSession = Depends(get_session)):
    a = await _actualite_or_404(session, aid)
    updates = data.model_dump(exclude_none=True)
    if updates:
        for k, v in updates.items():
            setattr(a, k, v)
        if updates.get("is_published") and not a.published_at:
            a.published_at = _now()
        await session.commit()
        await session.refresh(a)
    return await _actualite_dict(session, a)

@router.delete("/actualites/{aid}")
async def delete_actualite(aid: str, u: dict = Depends(require_perm("manage_actualites")),
                           session: AsyncSession = Depends(get_session)):
    a = await _actualite_or_404(session, aid)
    media = list(a.media or [])
    await session.delete(a)
    await log_action(u["id"], u["full_name"], "delete_actualite", f"Suppression actualité {aid}",
                     "actualite", aid, session=session)
    await session.commit()
    await storage.delete_public([m.get("url", "") for m in media])
    return {"ok": True}

_ALLOWED_MEDIA = {
    "image/jpeg": "image", "image/png": "image", "image/webp": "image", "image/gif": "image",
    "video/mp4": "video", "video/webm": "video", "video/quicktime": "video",
    "application/pdf": "document",
    "application/msword": "document",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "document",
    "application/vnd.ms-excel": "document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "document",
}
_MAX_SIZE = 50 * 1024 * 1024  # 50 MB

@router.post("/actualites/{aid}/upload")
async def upload_actualite_media(aid: str, file: UploadFile = File(...),
                                 u: dict = Depends(require_perm("manage_actualites")),
                                 session: AsyncSession = Depends(get_session)):
    a = await _actualite_or_404(session, aid)
    content_type = file.content_type or ""
    media_type = _ALLOWED_MEDIA.get(content_type)
    if not media_type:
        raise HTTPException(400, f"Type de fichier non autorisé : {content_type}")
    raw = await file.read()
    if len(raw) > _MAX_SIZE:
        raise HTTPException(413, "Fichier trop volumineux (max 50 Mo)")
    ext = re.sub(r"[^.a-z0-9]", "", Path(file.filename).suffix.lower())[:10] if file.filename else ""
    fname = f"{uuid.uuid4().hex}{ext}"
    try:
        url = await storage.upload_media(raw, fname, content_type, str(a.id))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    media_item = {"url": url, "type": media_type,
                  "filename": file.filename or fname, "size": len(raw)}
    a.media = [*(a.media or []), media_item]
    await session.commit()
    return media_item

@router.delete("/actualites/{aid}/media")
async def delete_actualite_media(aid: str, url: str, u: dict = Depends(require_perm("manage_actualites")),
                                 session: AsyncSession = Depends(get_session)):
    a = await _actualite_or_404(session, aid)
    if any(m.get("url") == url for m in a.media or []):
        a.media = [m for m in a.media if m.get("url") != url]
        await session.commit()
        await storage.delete_public([url])  # seulement un fichier réellement attaché à cette actualité
    return {"ok": True}

# ── Badge assignment ─────────────────────────────────────────────────────────
@router.post("/suppliers/{supplier_id}/badge")
async def set_supplier_badge(supplier_id: str, data: dict, u: dict = Depends(require_perm("approve_supplier")),
                             session: AsyncSession = Depends(get_session)):
    """Admin assigns or revokes a badge on a supplier. data = {badge, action: 'add'|'remove'}"""
    badge = str(data.get("badge", "")).strip()
    action = data.get("action", "add")
    if badge not in ADMIN_ASSIGNABLE_BADGES:
        raise HTTPException(400, f"Badge non attribuable: {badge}. Autorisés: {ADMIN_ASSIGNABLE_BADGES}")
    if action not in ("add", "remove"):
        raise HTTPException(400, "action doit être 'add' ou 'remove'")
    s = await _user_or_404(session, supplier_id, lock=True)
    if s.user_type != "supplier":
        raise HTTPException(404, "Fournisseur non trouvé")
    badges = [b for b in (s.admin_badges or []) if b != badge]
    s.admin_badges = badges + [badge] if action == "add" else badges
    admin_name = u.get("full_name") or u.get("email", "admin")
    await log_action(u["id"], admin_name, f"badge_{action}",
                     f"Badge '{badge}' {'attribué à' if action == 'add' else 'retiré de'} {s.company_name or supplier_id}",
                     "supplier", supplier_id, session=session)
    await session.commit()
    await cache_del_pattern(f"supplier:{supplier_id}*")
    await cache_del(f"badges:{supplier_id}")
    return {"ok": True, "badge": badge, "action": action}

# ── Produits « orphelins » ───────────────────────────────────────────────────
# La clé étrangère empêche un produit sans utilisateur. Reste le cas d'un produit dont le
# propriétaire n'est plus un fournisseur actif (compte supprimé, rejeté, changé de type).
_ORPHAN = select(User.id).where(User.user_type != "supplier").union(
    select(User.id).where(User.account_status.in_(("deleted", "rejected", "banned"))))

@router.post("/products/standardize-images")
async def standardize_existing_images(batch: int = Query(6, ge=1, le=20),
                                      u: dict = Depends(require_perm("manage_products")),
                                      session: AsyncSession = Depends(get_session)):
    """Passe au format standard actuel (carré 1200 px plein + vignette 400 px, WebP) les photos des fiches créées
    avant ce format, y compris celles d'un gabarit plus ancien (bandes blanches).
    Traite `batch` fiches par appel (durée d'une requête limitée) ; l'admin relance jusqu'à remaining = 0.
    Les anciennes adresses restent valables pour l'historique des commandes : rien n'est supprimé."""
    from services.media_standard import fetch_image, is_current, store_standard_image
    rows = (await session.execute(select(Product).where(func.cardinality(Product.images) > 0)
                                  .order_by(Product.created_at))).scalars().all()
    todo = [p for p in rows if any(not is_current(x) for x in p.images or [])]
    converted, failed = 0, []
    done_cache: dict[str, str] = {}
    for p in todo[:batch]:
        new_images = []
        for url in p.images or []:
            if is_current(url):
                new_images.append(url); continue
            try:
                if url not in done_cache:
                    done_cache[url] = await store_standard_image(await fetch_image(url), str(p.supplier_id))
                new_images.append(done_cache[url]); converted += 1
            except Exception as e:  # une photo en échec n'arrête pas les autres
                failed.append({"product_id": str(p.id), "url": url[:120], "error": str(e)[:120]})
                new_images.append(url)
        p.images = new_images
    if converted:
        admin_name = u.get("full_name") or u.get("email", "admin")
        await log_action(u["id"], admin_name, "standardize_images", f"{converted} photos converties au format standard",
                         session=session)
    await session.commit()
    await cache_del_pattern("product:*"); await cache_del_pattern("popular:*")
    failed_ids = {f["product_id"] for f in failed}
    remaining = len([p for p in todo[batch:]]) + len(failed_ids)
    return {"converted": converted, "products": min(batch, len(todo)), "failed": failed, "remaining": remaining}


@router.post("/products/cleanup-images")
async def cleanup_unused_images(dry_run: bool = Query(False), u: dict = Depends(require_perm("manage_products")),
                                session: AsyncSession = Depends(get_session)):
    """Supprime les photos au format standard (« @1200 » / « @400 ») que plus rien n'utilise : ni une fiche
    (photos, couvertures de vidéos), ni une ligne de commande, ni une famille. Seulement les fichiers de plus
    d'une heure, pour ne pas toucher une photo envoyée par un fournisseur dont la fiche n'est pas encore créée."""
    from services.media_standard import thumb_of
    try:
        objects = await storage.list_objects(storage.PRODUCT_IMAGES)
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=1)

    def old_enough(o) -> bool:
        if not o.get("created_at"):
            return True
        try:
            return datetime.fromisoformat(o["created_at"].replace("Z", "+00:00")) < cutoff
        except ValueError:
            return False
    names = [o["name"] for o in objects
             if o["name"].endswith(("@1200.webp", "@400.webp")) and old_enough(o)]
    used_urls: set[str] = set()
    for imgs, vids in (await session.execute(select(Product.images, Product.videos))).all():
        used_urls.update(imgs or [])
        used_urls.update(v.get("poster") for v in (vids or []) if v.get("poster"))
    used_urls.update(x for (x,) in (await session.execute(select(OrderItem.product_image))).all() if x)
    used_urls.update(x for (x,) in (await session.execute(select(Category.image_url))).all() if x)
    used: set[str] = set()
    for url in used_urls:
        for v in (url, thumb_of(url)):
            parsed = storage._split_public(v)
            if parsed and parsed[0] == storage.PRODUCT_IMAGES:
                used.add(parsed[1])
    unused = [n for n in names if n not in used]
    if not dry_run and unused:
        await storage.delete_public([storage.public_url(storage.PRODUCT_IMAGES, n) for n in unused])
        admin_name = u.get("full_name") or u.get("email", "admin")
        await log_action(u["id"], admin_name, "cleanup_images", f"{len(unused)} fichiers photo inutilisés supprimés",
                         session=session)
        await session.commit()
    return {"deleted": 0 if dry_run else len(unused), "unused": len(unused), "kept": len(names) - len(unused)}


@router.get("/products/orphans")
async def get_orphan_products(u: dict = Depends(require_perm("manage_products")),
                              session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Product.id, Product.name, Product.supplier_id)
            .where(Product.supplier_id.in_(_ORPHAN)).order_by(Product.supplier_id))).all()
    groups: dict = {}
    for pid, name, sid in rows:
        groups.setdefault(str(sid), []).append({"id": str(pid), "name": name, "supplier_id": str(sid)})
    result = [{"orphan_supplier_id": sid, "products": p[:100], "count": len(p)} for sid, p in groups.items()]
    return {"orphan_groups": result, "total_orphan_products": len(rows)}

@router.post("/products/orphans/reassign")
async def reassign_orphan_products(data: dict, u: dict = Depends(require_perm("manage_products")),
                                   session: AsyncSession = Depends(get_session)):
    """Reassign orphan products to a valid supplier. data = {orphan_supplier_id, new_supplier_id}"""
    orphan_id = parse_uuid(str(data.get("orphan_supplier_id", "")).strip())
    new_id = parse_uuid(str(data.get("new_supplier_id", "")).strip())
    if not orphan_id or not new_id:
        raise HTTPException(400, "orphan_supplier_id et new_supplier_id requis")
    ok = (await session.execute(select(User.id).where(User.id == new_id, User.user_type == "supplier",
                                                      User.account_status == "active"))).first()
    if not ok:
        raise HTTPException(404, f"Fournisseur cible {new_id} introuvable")
    res = await session.execute(update(Product).where(Product.supplier_id == orphan_id,
                                                      Product.supplier_id.in_(_ORPHAN)).values(supplier_id=new_id))
    admin_name = u.get("full_name") or u.get("email", "admin")
    await log_action(u["id"], admin_name, "reassign_orphan_products",
                     f"{res.rowcount} produits réaffectés de {str(orphan_id)[:8]} vers {str(new_id)[:8]}", session=session)
    await session.commit()
    return {"ok": True, "modified": res.rowcount}

@router.delete("/products/orphans")
async def delete_orphan_products(u: dict = Depends(require_perm("manage_products")),
                                 session: AsyncSession = Depends(get_session)):
    """Supprime les produits orphelins qui ne figurent dans aucune commande ni RFQ
    (les autres sont désactivés : l'historique d'achat doit rester lisible)."""
    orphans = Product.supplier_id.in_(_ORPHAN)
    deactivated = (await session.execute(update(Product).where(orphans)
                   .values(is_available=False, is_approved=False))).rowcount
    res = await session.execute(delete(Product).where(orphans, ~Product.id.in_(
        select(RFQ.product_id).where(RFQ.product_id.is_not(None)))))
    admin_name = u.get("full_name") or u.get("email", "admin")
    await log_action(u["id"], admin_name, "delete_orphan_products",
                     f"{res.rowcount} produits orphelins supprimés, {deactivated - res.rowcount} désactivés", session=session)
    await session.commit()
    if not deactivated:
        return {"ok": True, "deleted": 0, "message": "Aucun produit orphelin"}
    return {"ok": True, "deleted": res.rowcount, "deactivated": deactivated - res.rowcount}

# ── Migration anonymous_id ───────────────────────────────────────────────────
@router.post("/migrate/anonymous-ids")
async def migrate_anonymous_ids(u: dict = Depends(require_perm("system"))):
    """Obsolète : anonymous_id est obligatoire en base (NOT NULL), renseigné à l'inscription
    et par le script de migration Mongo → Postgres. Conservé pour compatibilité."""
    return {"ok": True, "migrated": 0}
