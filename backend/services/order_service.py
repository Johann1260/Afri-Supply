"""Règles d'argent de la chaîne de commande, partagées par les routes et les tâches planifiées.

  * Commission : figée à la création de la commande, sur la marchandise seulement (la livraison
    revient entière au fournisseur). Taux de la famille du produit, sinon le taux par défaut.
  * Libération du séquestre : crée la ligne « payout » (brut, commission, net) que l'admin
    reversera par lot. C'est le seul endroit où une commande devient « completed ».
  * Annulation : stock remis, séquestre rendu, remboursement enregistré. Une seule fonction
    pour l'acheteur, le fournisseur, l'administration et l'annulation automatique (72 h).
"""
from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from db.models import (Category, Dispute, Order, OrderTracking, Payout, PlatformSetting, Product,
                       TradeAssurance, User)
from services import delivery_service as delivery
from services.notification_service import add_notification

logger = logging.getLogger(__name__)
settings = get_settings()

DEFAULT_COMMISSION = Decimal("5.0")
ACCEPT_WINDOW_HOURS = 72          # sans réponse du fournisseur, la commande payée est annulée
CENT = Decimal("1")               # le franc CFA n'a pas de centimes


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_delivery_code() -> str:
    """Code à 6 chiffres remis à l'acheteur : il le donne au livreur à la réception."""
    return f"{secrets.randbelow(1_000_000):06d}"


# ── Commission ───────────────────────────────────────────────────────────────
async def default_commission(session: AsyncSession) -> Decimal:
    row = await session.get(PlatformSetting, "commission_default")
    try:
        return Decimal(str(row.value)) if row is not None else DEFAULT_COMMISSION
    except Exception:
        return DEFAULT_COMMISSION


async def commission_for(session: AsyncSession, lines: list[tuple[uuid.UUID | None, Decimal]]) -> tuple[Decimal, Decimal]:
    """lines = [(product_id, montant de la ligne)]. Retourne (taux effectif %, montant arrondi au franc)."""
    base = await default_commission(session)
    pids = [p for p, _ in lines if p]
    rates: dict = {}
    if pids:
        rows = (await session.execute(select(Product.id, Category.commission_rate)
                .outerjoin(Category, Category.id == Product.category_id).where(Product.id.in_(pids)))).all()
        rates = {pid: r for pid, r in rows}
    total = sum((amount for _, amount in lines), Decimal("0"))
    amount = sum((amount * (rates.get(pid) if rates.get(pid) is not None else base) / 100
                  for pid, amount in lines), Decimal("0")).quantize(CENT, ROUND_HALF_UP)
    rate = (amount * 100 / total).quantize(Decimal("0.01")) if total else base
    return rate, amount


async def apply_commission(session: AsyncSession, order: Order) -> None:
    order.commission_rate, order.commission_amount = await commission_for(
        session, [(i.product_id, i.price * i.quantity) for i in order.items])


# ── Libération du séquestre ──────────────────────────────────────────────────
async def release_escrow(session: AsyncSession, order: Order, ta: TradeAssurance | None, *,
                         auto: bool = False, refunded: Decimal = Decimal("0"), note: str = "") -> Payout:
    """Clôt la commande et crée ce que la plateforme doit au fournisseur.

    refunded : part déjà rendue à l'acheteur (litige tranché partiellement). La commission ne
    porte que sur la marchandise effectivement payée au fournisseur."""
    t = now()
    gross = max(order.total - refunded, Decimal("0"))
    goods_kept = max(order.subtotal - refunded, Decimal("0"))
    commission = (order.commission_amount * goods_kept / order.subtotal).quantize(CENT, ROUND_HALF_UP) \
        if order.subtotal else Decimal("0")
    commission = min(commission, gross)
    if ta is not None:
        ta.status, ta.released_at, ta.auto_released = "released", t, auto
        ta.buyer_confirmed = ta.buyer_confirmed or not auto
    order.ta_status, order.status, order.completed_at = "released", "completed", t
    payout = Payout(supplier_id=order.supplier_id, order_id=order.id, gross=gross, commission=commission,
                    net=gross - commission)
    session.add(payout)
    session.add(OrderTracking(order_id=order.id, status="completed",
                              description=note or ("Fonds libérés automatiquement" if auto else "Fonds libérés")))
    add_notification(session, order.supplier_id, "order", f"Fonds libérés — {order.order_number}",
                     f"{gross - commission:,.0f} XAF vous sont dus (brut {gross:,.0f} XAF, commission "
                     f"{commission:,.0f} XAF). Ils seront versés lors du prochain lot de reversements.", order.id)
    return payout


async def lock_order_ta(session: AsyncSession, order_id) -> TradeAssurance | None:
    return (await session.execute(select(TradeAssurance).where(TradeAssurance.order_id == order_id)
                                  .with_for_update())).scalar_one_or_none()


# ── Annulation ───────────────────────────────────────────────────────────────
CANCEL_LABEL = {"buyer": "l'acheteur", "supplier": "le fournisseur", "system": "AfriSupply (délai dépassé)",
                "admin": "l'administration"}


async def cancel_order(session: AsyncSession, order: Order, *, by: str, reason: str, actor_id=None) -> None:
    """Annule une commande non expédiée. Si elle est payée : stock remis, séquestre rendu, remboursement."""
    previous = order.status
    t = now()
    order.status, order.cancel_reason, order.cancelled_by, order.cancelled_at = "cancelled", reason[:500], by, t
    if order.payment_status == "paid":
        for it in order.items:
            if it.product_id:
                await session.execute(update(Product).where(Product.id == it.product_id).values(
                    stock_quantity=Product.stock_quantity + it.quantity))
        await session.execute(update(TradeAssurance).where(TradeAssurance.order_id == order.id)
                              .values(status="refunded"))
        order.ta_status, order.payment_status = "refunded", "refunded"
        due = order.total
        order.refunded_amount = order.refunded_amount + due
        delivery.add_refund(session, buyer_id=order.buyer_id, amount=due, reason="order_cancelled",
                            details=f"Annulation de {order.order_number} par {CANCEL_LABEL.get(by, by)} : {reason}"[:1000],
                            order_id=order.id, payment_transaction_id=order.payment_transaction_id)
        refund_txt = f" {due:,.0f} XAF vous seront remboursés sur le moyen de paiement utilisé."
    else:
        refund_txt = ""
    session.add(OrderTracking(order_id=order.id, status="cancelled", actor_id=actor_id,
                              description=f"Annulée par {CANCEL_LABEL.get(by, by)} ({previous}) : {reason}"[:1000]))
    if by != "buyer":
        add_notification(session, order.buyer_id, "order", f"Commande annulée — {order.order_number}",
                         f"Annulée par {CANCEL_LABEL.get(by, by)}. Motif : {reason}.{refund_txt}", order.id)
    if by != "supplier":
        add_notification(session, order.supplier_id, "order", f"Commande annulée — {order.order_number}",
                         f"Annulée par {CANCEL_LABEL.get(by, by)}. Motif : {reason}.", order.id)


# ── Rupture partielle ────────────────────────────────────────────────────────
async def apply_stockout(session: AsyncSession, order: Order, available: dict[uuid.UUID, int]) -> Decimal:
    """Le fournisseur ne peut livrer qu'une partie : quantités réduites, différence remboursée.
    available = {product_id: quantité livrable}. Retourne le montant remboursé."""
    refund = Decimal("0")
    changed = []
    for it in list(order.items):
        if it.product_id not in available:
            continue
        keep = available[it.product_id]
        if keep < 0 or keep > it.quantity:
            raise ValueError(f"Quantité invalide pour {it.product_name}")
        missing = it.quantity - keep
        if missing == 0:
            continue
        refund += it.price * missing
        changed.append(f"{it.product_name} : {keep}/{it.quantity}")
        await session.execute(update(Product).where(Product.id == it.product_id).values(
            stock_quantity=Product.stock_quantity + missing))
        if keep == 0:
            order.items.remove(it)
            await session.delete(it)
        else:
            it.quantity = keep
    if refund == 0:
        return refund
    if not order.items:
        raise ValueError("Aucun article livrable : annulez la commande")
    order.subtotal -= refund
    order.total = order.subtotal + order.delivery_fee
    order.refunded_amount = order.refunded_amount + refund
    await apply_commission(session, order)
    await session.execute(update(TradeAssurance).where(TradeAssurance.order_id == order.id)
                          .values(amount=order.total))
    delivery.add_refund(session, buyer_id=order.buyer_id, amount=refund, reason="partial_stockout",
                        details=f"Rupture partielle sur {order.order_number} — " + "; ".join(changed),
                        order_id=order.id, payment_transaction_id=order.payment_transaction_id)
    session.add(OrderTracking(order_id=order.id, status=order.status,
                              description="Rupture partielle : " + "; ".join(changed)))
    add_notification(session, order.buyer_id, "order", f"Rupture partielle — {order.order_number}",
                     f"Le fournisseur ne peut livrer qu'une partie : {'; '.join(changed)}. "
                     f"{refund:,.0f} XAF vous seront remboursés ; le reste de la commande suit son cours.", order.id)
    return refund


# ── Tâches planifiées ────────────────────────────────────────────────────────
async def release_expired(session: AsyncSession) -> list[str]:
    """Libère les séquestres des commandes livrées dont le délai de protection est passé."""
    t = now()
    rows = (await session.execute(
        select(TradeAssurance, Order).join(Order, Order.id == TradeAssurance.order_id).where(
            TradeAssurance.status == "held", TradeAssurance.hold_until < t, Order.status == "delivered")
        .order_by(TradeAssurance.hold_until).limit(500)
        .with_for_update(of=TradeAssurance, skip_locked=True))).all()
    for ta, order in rows:
        await release_escrow(session, order, ta, auto=True,
                             note=f"Fonds libérés automatiquement ({settings.escrow_hold_days} jours sans litige)")
        add_notification(session, ta.buyer_id, "order", "Protection acheteur expirée",
                         "Sans litige ouvert, les fonds ont été libérés automatiquement au fournisseur.", ta.order_id)
    await session.commit()
    return [str(ta.id) for ta, _ in rows]


async def auto_cancel_unaccepted(session: AsyncSession) -> list[str]:
    """Commandes payées que le fournisseur n'a pas acceptées sous 72 h : annulées et remboursées."""
    cutoff = now() - timedelta(hours=ACCEPT_WINDOW_HOURS)
    orders = (await session.execute(select(Order).where(
        Order.status == "pending", Order.payment_status == "paid", Order.created_at < cutoff)
        .order_by(Order.created_at).limit(200).with_for_update(skip_locked=True))).scalars().all()
    for o in orders:
        await cancel_order(session, o, by="system",
                           reason=f"le fournisseur n'a pas accepté la commande sous {ACCEPT_WINDOW_HOURS} h")
    await session.commit()
    return [o.order_number for o in orders]


UNPAID_QUOTE_DAYS = 14


async def expire_unpaid_quote_orders(session: AsyncSession) -> list[str]:
    """Commandes issues d'un devis restées impayées 14 jours : annulées (rien à rembourser)."""
    cutoff = now() - timedelta(days=UNPAID_QUOTE_DAYS)
    orders = (await session.execute(select(Order).where(
        Order.status == "pending", Order.payment_status == "pending", Order.created_at < cutoff)
        .limit(200).with_for_update(skip_locked=True))).scalars().all()
    for o in orders:
        await cancel_order(session, o, by="system", reason=f"commande non payée sous {UNPAID_QUOTE_DAYS} jours")
    await session.commit()
    return [o.order_number for o in orders]


async def alert_late_shipments(session: AsyncSession) -> list[str]:
    """Commandes acceptées non expédiées à la date promise : acheteur, fournisseur et admins prévenus."""
    t = now()
    orders = (await session.execute(select(Order).where(
        Order.status.in_(("confirmed", "processing", "quality_check")), Order.ship_by < t,
        Order.late_alerted_at.is_(None)).limit(200).with_for_update(skip_locked=True))).scalars().all()
    admins = (await session.execute(select(User.id).where(User.user_type == "admin",
                                                          User.account_status == "active"))).scalars().all()
    for o in orders:
        o.late_alerted_at = t
        add_notification(session, o.supplier_id, "order", f"Expédition en retard — {o.order_number}",
                         "La date d'expédition promise est dépassée. Expédiez, déclarez une rupture ou annulez : "
                         "l'acheteur peut maintenant annuler et être remboursé.", o.id)
        add_notification(session, o.buyer_id, "order", f"Expédition en retard — {o.order_number}",
                         "Le fournisseur n'a pas expédié à la date promise. Vous pouvez attendre ou annuler la "
                         "commande et être remboursé.", o.id)
        for a in admins:
            add_notification(session, a, "admin", f"Retard d'expédition — {o.order_number}",
                             "Commande acceptée non expédiée à la date promise.", o.id)
    await session.commit()
    return [o.order_number for o in orders]


async def alert_old_disputes(session: AsyncSession, days: int = 3) -> int:
    """Litiges ouverts depuis plus de `days` jours : rappel quotidien aux administrateurs."""
    cutoff = now() - timedelta(days=days)
    n = (await session.execute(select(Dispute.id).where(Dispute.status == "open", Dispute.created_at < cutoff)
                               )).scalars().all()
    if n:
        admins = (await session.execute(select(User.id).where(User.user_type == "admin",
                                                              User.account_status == "active"))).scalars().all()
        for a in admins:
            add_notification(session, a, "admin", f"{len(n)} litige(s) ouvert(s) depuis plus de {days} jours",
                             "Des acheteurs attendent une décision : voir l'onglet Litiges.")
        await session.commit()
    return len(n)


async def run_daily_jobs(session_factory) -> dict:
    """Toutes les tâches quotidiennes ; chacune dans sa propre transaction (une erreur n'arrête pas les autres)."""
    from services import payment_jobs  # import tardif : évite un cycle avec routers.payments
    from services.rfq_jobs import remind_silent_suppliers
    from routers.finance import apply_commission_schedule
    jobs = {
        "released": release_expired,
        "auto_cancelled": auto_cancel_unaccepted,
        "unpaid_quotes_cancelled": expire_unpaid_quote_orders,
        "late_shipments": alert_late_shipments,
        "old_disputes": alert_old_disputes,
        "expired_transfers": payment_jobs.expire_bank_transfers,
        "rfq_reminders": remind_silent_suppliers,
        "commission_schedule": apply_commission_schedule,
    }
    out = {}
    for name, job in jobs.items():
        try:
            async with session_factory() as session:
                r = await job(session)
            out[name] = len(r) if isinstance(r, list) else r
        except Exception as e:  # noqa: BLE001 — une tâche en échec ne bloque pas les suivantes
            logger.exception(f"Tâche {name} en échec")
            out[name] = f"erreur: {e.__class__.__name__}"
    return out
