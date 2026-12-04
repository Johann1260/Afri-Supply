"""Tâches planifiées des paiements : virements non reçus dans le délai."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import PaymentTransaction, Product
from db.serialize import parse_uuid
from services.notification_service import add_notification


async def expire_bank_transfers(session: AsyncSession) -> list[str]:
    """Virement non reçu à l'échéance : transaction expirée, stock réservé rendu."""
    now = datetime.now(timezone.utc)
    txs = (await session.execute(select(PaymentTransaction).where(
        PaymentTransaction.payment_type == "bank_transfer", PaymentTransaction.status == "pending",
        PaymentTransaction.expires_at < now).limit(200).with_for_update(skip_locked=True))).scalars().all()
    for tx in txs:
        tx.status = "expired"
        if tx.stock_reserved:
            for i in tx.cart_snapshot or []:
                pid = parse_uuid(i.get("product_id"))
                if pid:
                    await session.execute(update(Product).where(Product.id == pid).values(
                        stock_quantity=Product.stock_quantity + int(i["quantity"])))
            tx.stock_reserved = False
        add_notification(session, tx.user_id, "order", "Virement non reçu : réservation levée",
                         f"Nous n'avons pas reçu votre virement de {tx.amount_xaf:,.0f} XAF dans le délai. "
                         "Les articles ont été remis en vente ; si vous avez déjà viré, contactez-nous avec la "
                         "preuve de virement.")
    await session.commit()
    return [str(tx.id) for tx in txs]
