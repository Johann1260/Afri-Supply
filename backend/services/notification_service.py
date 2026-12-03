"""Notifications (PostgreSQL).

Ajoutée à la session de l'appelant : la notification est validée dans la même
transaction que l'action qui la déclenche (pas de notification pour une action annulée).
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Notification
from db.serialize import parse_uuid
from services import realtime_service


def add_notification(session: AsyncSession, user_id, type: str, title: str, message: str,
                     related_id=None) -> None:
    uid = parse_uuid(user_id)
    if uid is None:
        return
    session.add(Notification(user_id=uid, type=type, title=title, message=message,
                             related_id=parse_uuid(related_id)))
    # Poussée temps réel après le commit (rien n'est diffusé si la transaction est annulée)
    realtime_service.queue(session, uid, "notification", {
        "type": type, "title": title, "message": message,
        "related_id": str(related_id) if related_id else None})
