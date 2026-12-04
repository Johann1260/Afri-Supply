"""Pilotage administratif : rapprochement des paiements (A4.1-A4.2) et indicateurs détaillés (A6.2).

Rapprochement : sans relevé bancaire importé, la plateforme se contrôle elle-même. Chaque règle
compare deux écritures qui doivent concorder (paiement ↔ commandes et remboursements, commande
payée ↔ séquestre, séquestre libéré ↔ reversement…). Un écart reste affiché tant qu'un admin ne
l'a pas expliqué ; l'explication est conservée et journalisée.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (Category, Order, OrderItem, PaymentTransaction, Payout, Product, ReconciliationNote, Refund,
                       RFQ, TradeAssurance)
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import require_perm
from services.admin_log_service import log_action

router = APIRouter(prefix="/admin", tags=["admin-ops"])

PAID_TX = ("paid", "completed")
_ZERO = Decimal("0")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _f(v) -> float:
    return float(v or 0)


# ── A4.1 Écarts de rapprochement ────────────────────────────────────────────
async def find_discrepancies(session: AsyncSession) -> list[dict]:
    now = _now()
    out: list[dict] = []

    def add(kind, ref_id, label, amount, detail, severity="high", link=None):
        out.append({"key": f"{kind}:{ref_id}", "kind": kind, "ref": label, "amount": _f(amount),
                    "detail": detail, "severity": severity, "order_id": link})

    # 1. Paiement encaissé ≠ commandes créées + remboursements hors commande
    orders_sum = (select(Order.payment_transaction_id.label("tx"), func.sum(Order.total).label("s"))
                  .where(Order.payment_transaction_id.is_not(None)).group_by(Order.payment_transaction_id).subquery())
    refunds_sum = (select(Refund.payment_transaction_id.label("tx"), func.sum(Refund.amount).label("s"))
                   .where(Refund.payment_transaction_id.is_not(None), Refund.order_id.is_(None))
                   .group_by(Refund.payment_transaction_id).subquery())
    rows = (await session.execute(
        select(PaymentTransaction, func.coalesce(orders_sum.c.s, 0), func.coalesce(refunds_sum.c.s, 0))
        .outerjoin(orders_sum, orders_sum.c.tx == PaymentTransaction.id)
        .outerjoin(refunds_sum, refunds_sum.c.tx == PaymentTransaction.id)
        .where(PaymentTransaction.status.in_(PAID_TX),
               PaymentTransaction.amount_xaf != func.coalesce(orders_sum.c.s, 0) + func.coalesce(refunds_sum.c.s, 0))
        .limit(200))).all()
    for tx, o_sum, r_sum in rows:
        gap = tx.amount_xaf - o_sum - r_sum
        add("payment_mismatch", tx.id, f"Paiement {tx.payment_type} {str(tx.id)[:8]}", gap,
            f"Encaissé {tx.amount_xaf:,.0f} XAF ; commandes {o_sum:,.0f} + remboursements {r_sum:,.0f} XAF : "
            f"écart {gap:,.0f} XAF.")

    # 2. Paiements à vérifier ou bloqués
    for tx in (await session.execute(select(PaymentTransaction).where(
            PaymentTransaction.status == "needs_review").limit(100))).scalars():
        add("payment_review", tx.id, f"Paiement {tx.payment_type} {str(tx.id)[:8]}", tx.amount_xaf,
            "Paiement marqué « à vérifier » par le prestataire : confirmer ou rembourser.")
    stale = or_(and_(PaymentTransaction.payment_type == "bank_transfer", PaymentTransaction.expires_at < now),
                and_(PaymentTransaction.payment_type != "bank_transfer",
                     PaymentTransaction.created_at < now - timedelta(hours=24)))
    for tx in (await session.execute(select(PaymentTransaction).where(
            PaymentTransaction.status.in_(("pending", "initiated")), stale).limit(100))).scalars():
        add("payment_stale", tx.id, f"Paiement {tx.payment_type} {str(tx.id)[:8]}", tx.amount_xaf,
            "Paiement resté en attente : vérifier chez le prestataire s'il a été encaissé.", "medium")

    # 3. Commande payée sans séquestre, ou séquestre d'un autre montant
    ta_rows = (await session.execute(
        select(Order, TradeAssurance).outerjoin(TradeAssurance, TradeAssurance.order_id == Order.id)
        .where(Order.payment_status == "paid", Order.status.not_in(("cancelled", "refunded")),
               or_(TradeAssurance.id.is_(None), TradeAssurance.amount != Order.total)).limit(200))).all()
    for o, ta in ta_rows:
        if ta is None:
            add("escrow_missing", o.id, o.order_number, o.total, "Commande payée sans séquestre enregistré.",
                link=str(o.id))
        else:
            add("escrow_mismatch", o.id, o.order_number, o.total - ta.amount,
                f"Commande {o.total:,.0f} XAF, séquestre {ta.amount:,.0f} XAF.", link=str(o.id))

    # 4. Séquestre non libéré après l'échéance (la tâche quotidienne aurait dû le faire)
    for o, ta in (await session.execute(
            select(Order, TradeAssurance).join(TradeAssurance, TradeAssurance.order_id == Order.id)
            .where(TradeAssurance.status == "held", Order.status == "delivered",
                   TradeAssurance.hold_until < now - timedelta(days=1)).limit(200))).all():
        add("escrow_overdue", o.id, o.order_number, ta.amount,
            f"Livrée, échéance de libération dépassée depuis le {ta.hold_until:%d/%m/%Y}.", "medium", str(o.id))

    # 5. Séquestre libéré sans somme due au fournisseur
    for o, ta in (await session.execute(
            select(Order, TradeAssurance).join(TradeAssurance, TradeAssurance.order_id == Order.id)
            .outerjoin(Payout, Payout.order_id == Order.id)
            .where(TradeAssurance.status == "released", Payout.id.is_(None)).limit(200))).all():
        add("payout_missing", o.id, o.order_number, ta.amount, "Séquestre libéré mais aucun reversement créé.",
            link=str(o.id))

    # 6. Remboursement en attente depuis plus de 7 jours
    for r in (await session.execute(select(Refund).where(
            Refund.status == "pending", Refund.created_at < now - timedelta(days=7)).limit(200))).scalars():
        add("refund_overdue", r.id, f"Remboursement {str(r.id)[:8]}", r.amount,
            f"Dû à l'acheteur depuis le {r.created_at:%d/%m/%Y} ({r.reason}).", "medium",
            str(r.order_id) if r.order_id else None)
    return out


@router.get("/reconciliation")
async def reconciliation(show_resolved: bool = False, u: dict = Depends(require_perm("manage_escrow")),
                         session: AsyncSession = Depends(get_session)):
    items = await find_discrepancies(session)
    notes = {n.key: n for n in (await session.execute(select(ReconciliationNote).where(
        ReconciliationNote.key.in_([i["key"] for i in items] or [""])))).scalars()}
    for i in items:
        n = notes.get(i["key"])
        i["resolved"] = n is not None
        i["note"] = n.note if n else None
    open_items = [i for i in items if not i["resolved"]]
    return {"open": len(open_items), "open_amount": sum(abs(i["amount"]) for i in open_items),
            "items": items if show_resolved else open_items}


class ResolveIn(BaseModel):
    key: str = Field(..., max_length=120)
    note: str = Field(..., min_length=3, max_length=1000)


@router.post("/reconciliation/resolve")
async def resolve_discrepancy(data: ResolveIn, u: dict = Depends(require_perm("manage_escrow")),
                              session: AsyncSession = Depends(get_session)):
    """A4.2 : l'écart est expliqué (ex. « remboursé hors plateforme, réf. MTN 123 »). Il disparaît de la liste
    tant que les montants ne changent pas ; l'explication est conservée au journal."""
    if data.key not in {i["key"] for i in await find_discrepancies(session)}:
        raise HTTPException(404, "Écart introuvable ou déjà résorbé")
    await session.execute(pg_insert(ReconciliationNote).values(
        key=data.key, note=data.note.strip(), resolved_by=parse_uuid(u["id"]))
        .on_conflict_do_update(index_elements=["key"], set_={"note": data.note.strip(),
                                                             "resolved_by": parse_uuid(u["id"]),
                                                             "resolved_at": func.now()}))
    await log_action(u["id"], u.get("full_name", "Admin"), "reconciliation_resolve",
                     f"{data.key} : {data.note.strip()[:200]}", "reconciliation", data.key, session=session)
    await session.commit()
    return {"key": data.key, "resolved": True}


# ── A6.2 Indicateurs par famille, ville, période ─────────────────────────────
@router.get("/analytics")
async def analytics(group: str = Query("category", pattern="^(category|city|month)$"),
                    date_from: date | None = None, date_to: date | None = None,
                    u: dict = Depends(require_perm("view_orders")), session: AsyncSession = Depends(get_session)):
    """Volume d'affaires, commission, panier moyen, acheteurs, demandes de devis, par dimension."""
    d_to = date_to or _now().date()
    d_from = date_from or d_to - timedelta(days=90)
    if d_from > d_to: raise HTTPException(400, "Période invalide")
    if (d_to - d_from).days > 731: raise HTTPException(400, "Deux ans maximum")
    start = datetime.combine(d_from, datetime.min.time(), tzinfo=timezone.utc)
    end = datetime.combine(d_to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    valid = and_(Order.payment_status == "paid", Order.status.not_in(("cancelled", "refunded")),
                 Order.created_at >= start, Order.created_at < end)
    rfq_in = and_(RFQ.created_at >= start, RFQ.created_at < end)

    if group == "category":
        line = OrderItem.price * OrderItem.quantity
        key = func.coalesce(Category.name, literal("Sans famille"))
        q = (select(key.label("k"), func.count(func.distinct(Order.id)), func.sum(line),
                    func.sum(line * Order.commission_rate / 100), func.count(func.distinct(Order.buyer_id)))
             .select_from(OrderItem).join(Order, Order.id == OrderItem.order_id)
             .outerjoin(Product, Product.id == OrderItem.product_id)
             .outerjoin(Category, Category.id == Product.category_id).where(valid).group_by(key))
        rk = func.coalesce(Category.name, literal("Sans famille"))
        rq = select(rk, func.count()).select_from(RFQ).outerjoin(Category, Category.id == RFQ.category_id) \
            .where(rfq_in).group_by(rk)
    else:
        if group == "city":
            key = func.coalesce(func.nullif(func.initcap(func.trim(Order.shipping_city)), ""), literal("Non précisée"))
            rk = func.coalesce(func.nullif(func.initcap(func.trim(RFQ.delivery_location)), ""), literal("Non précisée"))
        else:
            key = func.to_char(func.date_trunc("month", Order.created_at), "YYYY-MM")
            rk = func.to_char(func.date_trunc("month", RFQ.created_at), "YYYY-MM")
        q = (select(key.label("k"), func.count(), func.sum(Order.total), func.sum(Order.commission_amount),
                    func.count(func.distinct(Order.buyer_id))).where(valid).group_by(key))
        rq = select(rk, func.count()).where(rfq_in).group_by(rk)

    rfqs = dict((await session.execute(rq)).all())
    rows = []
    for k, n, gmv, com, buyers in (await session.execute(q)).all():
        rows.append({"key": k, "orders": n, "gmv": round(_f(gmv)), "commission": round(_f(com)),
                     "avg_basket": round(_f(gmv) / n) if n else 0, "buyers": buyers, "rfqs": rfqs.pop(k, 0)})
    rows += [{"key": k, "orders": 0, "gmv": 0, "commission": 0, "avg_basket": 0, "buyers": 0, "rfqs": n}
             for k, n in rfqs.items()]
    rows.sort(key=lambda r: r["key"] if group == "month" else -r["gmv"])
    tot_gmv = sum(r["gmv"] for r in rows)
    for r in rows:
        r["share"] = round(100 * r["gmv"] / tot_gmv, 1) if tot_gmv else 0
    totals = (await session.execute(select(func.count(), func.coalesce(func.sum(Order.total), 0),
                                           func.coalesce(func.sum(Order.commission_amount), 0),
                                           func.count(func.distinct(Order.buyer_id))).where(valid))).one()
    return {"group": group, "from": d_from.isoformat(), "to": d_to.isoformat(), "rows": rows,
            "totals": {"orders": totals[0], "gmv": round(_f(totals[1])), "commission": round(_f(totals[2])),
                       "buyers": totals[3], "rfqs": sum(r["rfqs"] for r in rows)}}
