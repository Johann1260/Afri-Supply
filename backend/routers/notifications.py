from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Notification, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session, get_sessionmaker
from dependencies import get_current_user
from services.notification_service import add_notification
from services import notification_prefs as prefs_svc

router = APIRouter(prefix="/notifications", tags=["notifications"])

async def create_notification(user_id: str, type: str, title: str, message: str, related_id: str = None):
    """Notification isolée (sa propre transaction). Dans un endpoint qui écrit déjà,
    préférer services.notification_service.add_notification(session, ...)."""
    async with get_sessionmaker()() as s:
        add_notification(s, user_id, type, title, message, related_id)
        await s.commit()

def _mine(u: dict):
    return Notification.user_id == parse_uuid(u["id"])

@router.get("")
async def get_notifications(u: dict = Depends(get_current_user), skip: int = Query(0, ge=0),
                            limit: int = Query(20, ge=1, le=100),
                            session: AsyncSession = Depends(get_session)):
    items = (await session.execute(select(Notification).where(_mine(u))
             .order_by(Notification.created_at.desc()).offset(skip).limit(limit))).scalars().all()
    total, unread = (await session.execute(select(
        func.count(), func.count().filter(Notification.is_read.is_(False))).where(_mine(u)))).one()
    return {"items": [row_to_dict(n) for n in items], "total": total, "unread": unread}

@router.get("/preferences")
async def get_preferences(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Canaux email/SMS choisis par catégorie (U.21) ; l'application reçoit toujours tout."""
    user = await session.get(User, parse_uuid(u["id"]))
    return {"preferences": prefs_svc.effective(user.notification_prefs if user else None),
            "channels": list(prefs_svc.CHANNELS), "categories": list(prefs_svc.CATEGORIES),
            "has_phone": bool(user and user.phone)}


class PreferencesIn(BaseModel):
    preferences: dict[str, dict[str, bool]]


@router.put("/preferences")
async def put_preferences(data: PreferencesIn, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    for ch, cats in data.preferences.items():
        if ch not in prefs_svc.CHANNELS or any(c not in prefs_svc.CATEGORIES for c in cats):
            raise HTTPException(400, "Canal ou catégorie inconnu")
    user = await session.get(User, parse_uuid(u["id"]))
    merged = prefs_svc.effective(user.notification_prefs)
    for ch, cats in data.preferences.items():
        merged[ch].update(cats)
    user.notification_prefs = merged
    await session.commit()
    return {"preferences": merged}


@router.get("/unread-count")
async def unread_count(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    count = (await session.execute(select(func.count()).select_from(Notification)
             .where(_mine(u), Notification.is_read.is_(False)))).scalar_one()
    return {"unread_count": count}

@router.post("/{notification_id}/read")  # legacy POST compat
@router.put("/{notification_id}/read")
async def mark_read(notification_id: str, u: dict = Depends(get_current_user),
                    session: AsyncSession = Depends(get_session)):
    nid = parse_uuid(notification_id)
    if nid:
        await session.execute(update(Notification).where(Notification.id == nid, _mine(u))
                              .values(is_read=True))
        await session.commit()
    return {"message": "Lu"}

@router.post("/read-all")  # legacy POST compat
@router.put("/read-all")
async def mark_all_read(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    await session.execute(update(Notification).where(_mine(u), Notification.is_read.is_(False))
                          .values(is_read=True))
    await session.commit()
    return {"message": "Tout marqué comme lu"}

@router.delete("")
async def clear_notifications(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    await session.execute(delete(Notification).where(_mine(u)))
    await session.commit()
    return {"message": "Notifications supprimées"}
