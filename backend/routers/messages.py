import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import insert as pg_insert
from slowapi import Limiter
from services.rate_limit import make_limiter
from slowapi.util import get_remote_address
from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import ConversationFlag, Message, User
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from models.message import MessageCreate
from services import message_service as ms, realtime_service, storage_service as storage
from services.bypass_service import generate_anonymous_id, localize_anonymous_id

router = APIRouter(prefix="/messages", tags=["messages"])
limiter = make_limiter()

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

@router.post("")
@limiter.limit("30/minute")
async def send_message(request: Request, msg: MessageCreate, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    try:
        m, _ = await ms.send(session, u, msg.receiver_id, msg.content, msg.product_id, "contact_hors_plateforme",
                            order_id=msg.order_id, rfq_id=msg.rfq_id)
    except ms.MessageRefused as e:
        raise HTTPException(e.status, e.detail)
    await session.commit()
    out = ms.message_dict(m, u["id"], _get_lang(request))
    # Temps réel : canal privé du destinataire (Supabase Realtime et WebSocket intégré)
    if not m.is_system:
        await realtime_service.publish(msg.receiver_id, "message", out)
    return out

@router.post("/attachment")
@limiter.limit("10/minute")
async def send_attachment(request: Request, receiver_id: str = Form(...), content: Optional[str] = Form(None),
                          file: UploadFile = File(...), u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    """Photo ou PDF joint, uniquement avec l'équipe AfriSupply : entre acheteur et fournisseur,
    un fichier (carte de visite, en-tête de facture) ferait passer des coordonnées, ce qui
    est interdit quel que soit l'historique de commandes. Les documents commerciaux passent
    par les documents de commande, contrôlés par la plateforme."""
    rid = parse_uuid(receiver_id)
    receiver = await session.get(User, rid) if rid else None
    if u.get("user_type") != "admin" and not (receiver and receiver.user_type == "admin"):
        raise HTTPException(403, "Les pièces jointes ne sont possibles qu'avec l'équipe AfriSupply")
    data = await file.read()
    name = Path(file.filename or "fichier").name[:120]
    try:
        m, blocked = await ms.send(session, u, receiver_id, (content or "").strip() or f"📎 {name}", None,
                                   "contact_hors_plateforme")
        if blocked:
            await session.commit()
            return ms.message_dict(m, u["id"], _get_lang(request))
        m.attachment = await storage.upload_document(
            data, f"{uuid.uuid4()}{Path(name).suffix.lower()}", f"messages/{u['id']}")
        m.attachment_name = name
    except ms.MessageRefused as e:
        raise HTTPException(e.status, e.detail)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    await session.commit()
    out = ms.message_dict(m, u["id"], _get_lang(request))
    await realtime_service.publish(receiver_id, "message", out)
    return out


@router.get("/attachment/{message_id}")
async def get_attachment(message_id: str, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    """Lien signé de courte durée, seulement pour l'expéditeur, le destinataire ou un admin."""
    mid = parse_uuid(message_id)
    m = await session.get(Message, mid) if mid else None
    if not m or not m.attachment or (u.get("user_type") != "admin"
                                     and u["id"] not in (str(m.sender_id), str(m.receiver_id))):
        raise HTTPException(404, "Pièce jointe introuvable")
    try:
        url = await storage.signed_document_url(m.attachment)
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    if url:
        return {"url": url, "name": m.attachment_name}
    path = storage.local_document_path(m.attachment)
    if not path: raise HTTPException(404, "Pièce jointe introuvable")
    return FileResponse(path, filename=m.attachment_name or path.name)


class ResolvedIn(BaseModel):
    resolved: bool = True


@router.put("/conversations/{partner_id}/resolved")
async def set_resolved(partner_id: str, data: ResolvedIn, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    """Marque la conversation « résolu » pour soi seul (B8.4) ; un nouveau message la rouvre."""
    uid, pid = parse_uuid(u["id"]), parse_uuid(partner_id)
    if pid is None: raise HTTPException(404, "Conversation introuvable")
    if data.resolved:
        await session.execute(pg_insert(ConversationFlag).values(user_id=uid, partner_id=pid)
                              .on_conflict_do_update(index_elements=["user_id", "partner_id"],
                                                     set_={"resolved_at": func.now()}))
    else:
        await session.execute(ConversationFlag.__table__.delete().where(
            ConversationFlag.user_id == uid, ConversationFlag.partner_id == pid))
    await session.commit()
    return {"partner_id": partner_id, "resolved": data.resolved}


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
    flags = dict((await session.execute(select(ConversationFlag.partner_id, ConversationFlag.resolved_at)
                                        .where(ConversationFlag.user_id == uid))).all())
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
            # Résolu tant qu'aucun message n'est arrivé depuis le marquage
            "resolved": pid in flags and flags[pid] >= created,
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
    # Les plus récents d'abord (skip remonte dans l'historique), puis remis dans l'ordre chronologique
    msgs = (await session.execute(select(Message).where(cond).order_by(Message.created_at.desc())
            .offset(skip).limit(limit))).scalars().all()[::-1]
    # Ouvrir la conversation vaut lecture : l'expéditeur voit « Lu »
    unread_ids = [m.id for m in msgs if m.receiver_id == uid and not m.is_read]
    if unread_ids:
        await session.execute(update(Message).where(Message.id.in_(unread_ids)).values(is_read=True))
        await session.commit()
        for m in msgs:
            if m.id in unread_ids:
                m.is_read = True
    return {"messages": [ms.message_dict(m, u["id"], lang, you_label=True) for m in msgs],
            "skip": skip, "limit": limit, "has_more": len(msgs) == limit}
