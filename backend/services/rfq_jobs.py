"""Tâches quotidiennes du sourcing."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import RFQ, Quotation, RFQInvitation
from services.notification_service import add_notification

REMIND_AFTER = timedelta(days=2)


async def remind_silent_suppliers(session: AsyncSession) -> list:
    """Relance une fois, à J+2, les fournisseurs invités qui n'ont ni répondu ni décliné."""
    now = datetime.now(timezone.utc)
    quoted = select(Quotation.id).where(Quotation.rfq_id == RFQInvitation.rfq_id,
                                        Quotation.supplier_id == RFQInvitation.supplier_id).exists()
    rows = (await session.execute(
        select(RFQInvitation, RFQ.title, RFQ.closes_at).join(RFQ, RFQ.id == RFQInvitation.rfq_id)
        .where(RFQInvitation.created_at <= now - REMIND_AFTER, RFQInvitation.reminded_at.is_(None),
               RFQInvitation.declined_at.is_(None), ~quoted,
               RFQ.status.in_(("open", "comparing")),
               (RFQ.closes_at.is_(None)) | (RFQ.closes_at > now))
        .limit(500))).all()
    for inv, title, closes_at in rows:
        when = f" avant le {closes_at:%d/%m/%Y}" if closes_at else ""
        add_notification(session, inv.supplier_id, "rfq", "Rappel : une demande de devis vous attend",
                         f"« {title} » : répondez{when}, ou déclinez en indiquant pourquoi.", inv.rfq_id)
        inv.reminded_at = now
    await session.commit()
    return [str(inv.rfq_id) for inv, _, _ in rows]
