from fastapi import APIRouter, Depends, HTTPException, Request, Query
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Message
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from models.message import MessageCreate
from services import message_service as ms, realtime_service
from services.bypass_service import generate_anonymous_id, localize_anonymous_id

router = APIRouter(prefix="/messages", tags=["messages"])
limiter = Limiter(key_func=get_remote_address)

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

@router.post("")
@limiter.limit("30/minute")
async def send_message(request: Request, msg: MessageCreate, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    try:
        m, _ = await ms.send(session, u, msg.receiver_id, msg.content, msg.product_id, "contact_hors_plateforme")
    except ms.MessageRefused as e:
        raise HTTPException(e.status, e.detail)
    await session.commit()
    out = ms.message_dict(m, u["id"], _get_lang(request))
    # Temps réel : canal privé du destinataire (Supabase Realtime et WebSocket intégré)
    if not m.is_system:
        await realtime_service.publish(msg.receiver_id, "message", out)
    return out

@router.get("/conversations")
async def get_conversations(request: Request, u: dict = Depends(get_current_user),
                            session: AsyncSession = Depends(get_session)):
    """Dernier message par partenaire + non-lus, en une requête (DISTINCT ON)."""
    lang = _get_lang(request)
    uid = parse_uuid(u["id"])
    partner = case((Message.sender_id == uid, Message.receiver_id), else_=Message.sender_id).label("partner_id")
    mine = or_(Message.sender_id == uid, Message.receiver_id == uid)
    unread = func.count().filter(and_(Message.receiver_id == uid, Message.is_read.is_(False))) \
        .over(partition_by=partner).label("unread")
    latest = (select(partner, Message.content, Message.created_at, unread)
              .where(mine).distinct(partner).order_by(partner, Message.created_at.desc())).subquery()
    rows = (await session.execute(select(latest).order_by(latest.c.created_at.desc()).limit(50))).all()
    out = []
    for pid, content, created, n_unread in rows:
        pid_s = str(pid) if pid else ms.SYSTEM_ID   # sender NULL = messages système
        out.append({
            "partner_id": pid_s,
            "partner_name": ms.SYSTEM_NAME if pid is None else localize_anonymous_id(generate_anonymous_id(pid_s), lang),
            "partner_company": None,
            "last_message": (content or "")[:100],
            "last_message_time": created.isoformat(),
            "unread_count": n_unread,
        })
    return out

@router.get("/{partner_id}")
async def get_messages(
    partner_id: str,
    request: Request,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    u: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    lang = _get_lang(request)
    uid = parse_uuid(u["id"])
    if partner_id == ms.SYSTEM_ID:
        cond = and_(Message.sender_id.is_(None), Message.receiver_id == uid)
    else:
        pid = parse_uuid(partner_id)
        if pid is None:
            return {"messages": [], "skip": skip, "limit": limit, "has_more": False}
        cond = or_(and_(Message.sender_id == uid, Message.receiver_id == pid),
                   and_(Message.sender_id == pid, Message.receiver_id == uid))
    msgs = (await session.execute(select(Message).where(cond).order_by(Message.created_at)
            .offset(skip).limit(limit))).scalars().all()
    return {"messages": [ms.message_dict(m, u["id"], lang, you_label=True) for m in msgs],
            "skip": skip, "limit": limit, "has_more": len(msgs) == limit}
