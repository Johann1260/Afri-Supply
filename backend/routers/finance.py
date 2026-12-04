"""Argent de la plateforme : commission, sommes dues aux fournisseurs, lots de reversements.

Côté fournisseur : ce qui est bloqué en séquestre, dû, versé ; commission de chaque commande ;
relevé PDF ; coordonnées de versement.
Côté administration : taux de commission (par défaut et par famille), synthèse, sommes dues,
lots de virements à double signature (préparé par un admin, approuvé par un autre, puis marqué
payé avec la référence de l'opération).
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Category, Order, Payout, PayoutBatch, PlatformSetting, Refund, TradeAssurance, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, require_perm
from services import invoice_service as invoice
from services import order_service as svc
from services.admin_log_service import log_action
from services.notification_service import add_notification

router = APIRouter(tags=["finance"])


def _require_supplier(u: dict) -> None:
    if u.get("user_type") != "supplier":
        raise HTTPException(403, "Fournisseur uniquement")


def _sum(col):
    return func.coalesce(func.sum(col), 0)


# ── Fournisseur ──────────────────────────────────────────────────────────────
@router.get("/suppliers/me/finance")
async def my_finance(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    _require_supplier(u)
    sid = parse_uuid(u["id"])
    held = (await session.execute(select(_sum(Order.total - Order.commission_amount), func.count(Order.id))
            .join(TradeAssurance, TradeAssurance.order_id == Order.id)
            .where(Order.supplier_id == sid, TradeAssurance.status.in_(("held", "disputed"))))).one()
    by_status = dict((await session.execute(select(Payout.status, _sum(Payout.net)).where(Payout.supplier_id == sid)
                                            .group_by(Payout.status))).all())
    commissions = (await session.execute(select(_sum(Payout.commission)).where(Payout.supplier_id == sid))).scalar()
    payouts = (await session.execute(select(Payout, Order.order_number).join(Order, Order.id == Payout.order_id)
               .where(Payout.supplier_id == sid).order_by(Payout.created_at.desc()).limit(100))).all()
    user = await session.get(User, sid)
    return {
        "escrowed": float(held[0]), "escrowed_orders": held[1],
        "due": float(by_status.get("due", 0)), "in_transfer": float(by_status.get("batched", 0)),
        "paid": float(by_status.get("paid", 0)), "commissions": float(commissions),
        "commission_default": float(await svc.default_commission(session)),
        "payout_details": user.payout_details if user else None,
        "payouts": [{**row_to_dict(p), "order_number": n} for p, n in payouts],
    }


@router.get("/suppliers/me/statement")
async def my_statement(month: str = Query(..., pattern=r"^\d{4}-\d{2}$"), u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    """Relevé PDF des fonds libérés pendant le mois (AAAA-MM)."""
    _require_supplier(u)
    y, m = map(int, month.split("-"))
    if not 1 <= m <= 12: raise HTTPException(400, "Mois invalide")
    start = datetime(y, m, 1, tzinfo=timezone.utc)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
    sid = parse_uuid(u["id"])
    rows = (await session.execute(select(Payout, Order.order_number).join(Order, Order.id == Payout.order_id)
            .where(Payout.supplier_id == sid, Payout.created_at >= start, Payout.created_at < end)
            .order_by(Payout.created_at))).all()
    user = await session.get(User, sid)
    pdf = invoice.build_payout_statement(
        {c: getattr(user, c) for c in ("company_name", "full_name", "city", "country", "nui", "rc_number")},
        [{**row_to_dict(p), "order_number": n} for p, n in rows], month)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="Releve_AfriSupply_{month}.pdf"'})


class PayoutDetails(BaseModel):
    method: str = Field(..., pattern="^(mobile_money|bank_transfer)$")
    holder_name: str = Field(..., min_length=2, max_length=120)
    network: str | None = Field(None, pattern="^(MTN|Orange)$")
    phone_number: str | None = Field(None, pattern=r"^\+?[0-9 ]{8,16}$")
    bank_name: str | None = Field(None, max_length=120)
    account_number: str | None = Field(None, max_length=40)


@router.put("/suppliers/me/payout-details")
async def set_payout_details(data: PayoutDetails, u: dict = Depends(get_current_user),
                             session: AsyncSession = Depends(get_session)):
    _require_supplier(u)
    if data.method == "mobile_money" and not (data.network and data.phone_number):
        raise HTTPException(400, "Réseau et numéro Mobile Money requis")
    if data.method == "bank_transfer" and not (data.bank_name and data.account_number):
        raise HTTPException(400, "Banque et numéro de compte (RIB) requis")
    user = await session.get(User, parse_uuid(u["id"]))
    user.payout_details = data.model_dump(exclude_none=True)
    await session.commit()
    return {"message": "Coordonnées de versement enregistrées", "payout_details": user.payout_details}


# ── Administration : commission ──────────────────────────────────────────────
class CommissionUpdate(BaseModel):
    rate: float = Field(..., ge=0, le=50)


@router.get("/admin/finance/commission")
async def get_commission(u: dict = Depends(require_perm("view_orders")), session: AsyncSession = Depends(get_session)):
    cats = (await session.execute(select(Category.id, Category.name, Category.commission_rate)
                                  .order_by(Category.name))).all()
    return {"default": float(await svc.default_commission(session)),
            "categories": [{"id": str(i), "name": n, "rate": float(r) if r is not None else None} for i, n, r in cats]}


@router.put("/admin/finance/commission")
async def set_default_commission(data: CommissionUpdate, u: dict = Depends(require_perm("manage_escrow")),
                                 session: AsyncSession = Depends(get_session)):
    """Nouveau taux par défaut : s'applique aux commandes créées ensuite (les commandes passées gardent le leur)."""
    row = await session.get(PlatformSetting, "commission_default")
    if row is None:
        row = PlatformSetting(key="commission_default", value=data.rate)
        session.add(row)
    old = row.value
    row.value, row.updated_by, row.updated_at = data.rate, parse_uuid(u["id"]), svc.now()
    await log_action(u["id"], u.get("full_name", "Admin"), "set_commission",
                     f"Commission par défaut : {old} % → {data.rate} %", "settings", "commission_default",
                     session=session)
    await session.commit()
    return {"default": data.rate}


@router.put("/admin/finance/commission/categories/{category_id}")
async def set_category_commission(category_id: str, data: dict, u: dict = Depends(require_perm("manage_escrow")),
                                  session: AsyncSession = Depends(get_session)):
    """{"rate": 3.5} pour un taux propre à la famille, {"rate": null} pour revenir au taux par défaut."""
    cat = await session.get(Category, parse_uuid(category_id)) if parse_uuid(category_id) else None
    if not cat: raise HTTPException(404, "Catégorie non trouvée")
    rate = data.get("rate")
    if rate is not None:
        try:
            rate = Decimal(str(rate))
        except Exception:
            raise HTTPException(400, "Taux invalide")
        if not 0 <= rate <= 50: raise HTTPException(400, "Taux entre 0 et 50 %")
    cat.commission_rate = rate
    await log_action(u["id"], u.get("full_name", "Admin"), "set_commission",
                     f"Commission {cat.name} : {rate if rate is not None else 'par défaut'}", "category", category_id,
                     session=session)
    await session.commit()
    return {"id": category_id, "rate": float(rate) if rate is not None else None}


# ── Administration : synthèse et reversements ────────────────────────────────
@router.get("/admin/finance/summary")
async def finance_summary(u: dict = Depends(require_perm("view_orders")), session: AsyncSession = Depends(get_session)):
    escrow = (await session.execute(select(_sum(TradeAssurance.amount), func.count(TradeAssurance.id))
                                    .where(TradeAssurance.status.in_(("held", "disputed"))))).one()
    payouts = dict((await session.execute(select(Payout.status, _sum(Payout.net)).group_by(Payout.status))).all())
    commission = (await session.execute(select(_sum(Payout.commission)))).scalar()
    refunds = dict((await session.execute(select(Refund.status, _sum(Refund.amount)).group_by(Refund.status))).all())
    return {"escrowed": float(escrow[0]), "escrowed_orders": escrow[1],
            "payouts_due": float(payouts.get("due", 0)), "payouts_in_transfer": float(payouts.get("batched", 0)),
            "payouts_paid": float(payouts.get("paid", 0)), "commission_earned": float(commission),
            "refunds_pending": float(refunds.get("pending", 0)), "refunds_paid": float(refunds.get("completed", 0))}


@router.get("/admin/payouts")
async def list_payouts(status: str = Query("due", pattern="^(due|batched|paid)$"),
                       u: dict = Depends(require_perm("manage_escrow")), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Payout, Order.order_number, User.company_name, User.full_name,
                                         User.payout_details)
            .join(Order, Order.id == Payout.order_id).join(User, User.id == Payout.supplier_id)
            .where(Payout.status == status).order_by(Payout.created_at).limit(500))).all()
    return [{**row_to_dict(p), "order_number": n, "supplier_name": c or f, "payout_details": d}
            for p, n, c, f, d in rows]


@router.get("/admin/payout-batches")
async def list_batches(u: dict = Depends(require_perm("manage_escrow")), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(PayoutBatch).order_by(PayoutBatch.created_at.desc()).limit(100))).scalars()
    out = []
    for b in rows:
        d = row_to_dict(b)
        d["count"] = (await session.execute(select(func.count(Payout.id)).where(Payout.batch_id == b.id))).scalar()
        out.append(d)
    return out


class BatchCreate(BaseModel):
    payout_ids: list[str] = Field(..., min_length=1, max_length=500)


@router.post("/admin/payout-batches", status_code=201)
async def create_batch(data: BatchCreate, u: dict = Depends(require_perm("manage_escrow")),
                       session: AsyncSession = Depends(get_session)):
    """Premier admin : regroupe des sommes dues dans un lot. Un autre admin devra l'approuver."""
    ids = [i for i in (parse_uuid(x) for x in data.payout_ids) if i]
    payouts = (await session.execute(select(Payout).where(Payout.id.in_(ids), Payout.status == "due")
                                     .with_for_update())).scalars().all()
    if len(payouts) != len(set(ids)):
        raise HTTPException(409, "Certaines sommes ne sont plus « à verser » : rechargez la liste")
    batch = PayoutBatch(created_by=parse_uuid(u["id"]), total=sum((p.net for p in payouts), Decimal("0")))
    session.add(batch)
    await session.flush()
    for p in payouts:
        p.status, p.batch_id = "batched", batch.id
    await log_action(u["id"], u.get("full_name", "Admin"), "create_payout_batch",
                     f"Lot {batch.id} : {len(payouts)} reversements, {batch.total} XAF", "payout_batch", str(batch.id),
                     session=session)
    await session.commit()
    return row_to_dict(batch)


async def _batch(session: AsyncSession, batch_id: str) -> PayoutBatch:
    bid = parse_uuid(batch_id)
    b = (await session.execute(select(PayoutBatch).where(PayoutBatch.id == bid).with_for_update())
         ).scalar_one_or_none() if bid else None
    if not b: raise HTTPException(404, "Lot non trouvé")
    return b


@router.post("/admin/payout-batches/{batch_id}/approve")
async def approve_batch(batch_id: str, u: dict = Depends(require_perm("manage_escrow")),
                        session: AsyncSession = Depends(get_session)):
    """Deuxième signature : un admin différent de celui qui a préparé le lot."""
    b = await _batch(session, batch_id)
    if b.status != "draft": raise HTTPException(400, "Lot déjà approuvé ou clos")
    if str(b.created_by) == u["id"]:
        raise HTTPException(403, "Double signature : un autre administrateur doit approuver ce lot")
    b.status, b.approved_by, b.approved_at = "approved", parse_uuid(u["id"]), svc.now()
    await log_action(u["id"], u.get("full_name", "Admin"), "approve_payout_batch", f"Lot {batch_id} approuvé",
                     "payout_batch", batch_id, session=session)
    await session.commit()
    return row_to_dict(b)


class BatchPaid(BaseModel):
    reference: str = Field(..., min_length=3, max_length=200)


@router.post("/admin/payout-batches/{batch_id}/paid")
async def mark_batch_paid(batch_id: str, data: BatchPaid, u: dict = Depends(require_perm("manage_escrow")),
                          session: AsyncSession = Depends(get_session)):
    b = await _batch(session, batch_id)
    if b.status != "approved": raise HTTPException(400, "Le lot doit d'abord être approuvé")
    t = svc.now()
    b.status, b.paid_by, b.paid_at, b.reference = "paid", parse_uuid(u["id"]), t, data.reference.strip()
    payouts = (await session.execute(select(Payout).where(Payout.batch_id == b.id))).scalars().all()
    for p in payouts:
        p.status, p.paid_at = "paid", t
        add_notification(session, p.supplier_id, "order", "Reversement effectué",
                         f"{p.net:,.0f} XAF vous ont été versés (référence {b.reference}).", p.order_id)
    await log_action(u["id"], u.get("full_name", "Admin"), "pay_payout_batch",
                     f"Lot {batch_id} payé, réf. {b.reference}", "payout_batch", batch_id, session=session)
    await session.commit()
    return row_to_dict(b)


@router.post("/admin/payout-batches/{batch_id}/cancel")
async def cancel_batch(batch_id: str, u: dict = Depends(require_perm("manage_escrow")),
                       session: AsyncSession = Depends(get_session)):
    """Lot non payé abandonné : ses sommes redeviennent « à verser »."""
    b = await _batch(session, batch_id)
    if b.status not in ("draft", "approved"): raise HTTPException(400, "Lot déjà payé ou annulé")
    b.status = "cancelled"
    for p in (await session.execute(select(Payout).where(Payout.batch_id == b.id))).scalars():
        p.status, p.batch_id = "due", None
    await log_action(u["id"], u.get("full_name", "Admin"), "cancel_payout_batch", f"Lot {batch_id} annulé",
                     "payout_batch", batch_id, session=session)
    await session.commit()
    return {"message": "Lot annulé"}
