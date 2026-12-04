"""Médiation à trois d'un litige (logigramme A5.2) : acheteur, fournisseur et AfriSupply échangent
dans un même fil, visible des trois, avant la décision de l'administrateur."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Dispute, DisputeMessage, Order, User
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from services.message_service import sanitize
from services.notification_service import add_notification

router = APIRouter(prefix="/disputes", tags=["disputes"])

ROLE_LABEL = {"buyer": "Acheteur", "supplier": "Fournisseur", "admin": "AfriSupply"}


def _role(d: Dispute, u: dict) -> str:
    if u.get("user_type") == "admin": return "admin"
    if u["id"] == str(d.buyer_id): return "buyer"
    if u["id"] == str(d.supplier_id): return "supplier"
    raise HTTPException(404, "Litige introuvable")


async def _load(session: AsyncSession, dispute_id: str, u: dict) -> tuple[Dispute, str]:
    did = parse_uuid(dispute_id)
    d = await session.get(Dispute, did) if did else None
    if d is None: raise HTTPException(404, "Litige introuvable")
    return d, _role(d, u)


async def _view(session: AsyncSession, d: Dispute) -> dict:
    order_number = await session.scalar(select(Order.order_number).where(Order.id == d.order_id))
    msgs = (await session.execute(select(DisputeMessage).where(DisputeMessage.dispute_id == d.id)
                                  .order_by(DisputeMessage.created_at))).scalars().all()
    return {"id": str(d.id), "order_id": str(d.order_id), "order_number": order_number, "reason": d.reason,
            "description": d.description, "status": d.status, "decision": d.decision,
            "refund_amount": float(d.refund_amount) if d.refund_amount is not None else None,
            "resolution": d.resolution, "created_at": d.created_at.isoformat(),
            "resolved_at": d.resolved_at.isoformat() if d.resolved_at else None,
            "messages": [{"id": str(m.id), "role": m.author_role, "author": ROLE_LABEL[m.author_role],
                          "content": m.content, "created_at": m.created_at.isoformat()} for m in msgs]}


@router.get("/by-order/{order_id}")
async def dispute_for_order(order_id: str, u: dict = Depends(get_current_user),
                            session: AsyncSession = Depends(get_session)):
    oid = parse_uuid(order_id)
    d = (await session.execute(select(Dispute).where(Dispute.order_id == oid)
                               .order_by(Dispute.created_at.desc()).limit(1))).scalar_one_or_none() if oid else None
    if d is None: raise HTTPException(404, "Aucun litige sur cette commande")
    _role(d, u)
    return await _view(session, d)


@router.get("/{dispute_id}")
async def get_dispute(dispute_id: str, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    d, _ = await _load(session, dispute_id, u)
    return await _view(session, d)


class DisputeMessageIn(BaseModel):
    content: str = Field(..., min_length=1, max_length=3000)


@router.post("/{dispute_id}/messages", status_code=201)
async def post_dispute_message(dispute_id: str, data: DisputeMessageIn, u: dict = Depends(get_current_user),
                               session: AsyncSession = Depends(get_session)):
    d, role = await _load(session, dispute_id, u)
    if d.status != "open": raise HTTPException(400, "Litige clos : la décision a été rendue")
    content = sanitize(data.content, 3000)
    if not content: raise HTTPException(400, "Message vide")
    session.add(DisputeMessage(dispute_id=d.id, author_id=parse_uuid(u["id"]), author_role=role, content=content))
    title = f"Litige — message de {ROLE_LABEL[role].lower() if role != 'admin' else 'AfriSupply'}"
    for uid, r in ((d.buyer_id, "buyer"), (d.supplier_id, "supplier")):
        if r != role:
            add_notification(session, uid, "order", title, content[:300], d.order_id)
    if role != "admin":
        admins = (await session.execute(select(User.id).where(User.user_type == "admin",
                                                              User.account_status == "active"))).scalars()
        for a in admins:
            add_notification(session, a, "admin", title, content[:300], d.order_id)
    await session.commit()
    return await _view(session, d)
