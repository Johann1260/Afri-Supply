"""Temps réel : Supabase Realtime (Broadcast) avec repli sur le WebSocket intégré.

Chaque utilisateur a un canal privé « user:<id> ». L'API est seule à y publier (clé
service_role, endpoint REST Broadcast) ; le navigateur s'y abonne avec un jeton Realtime
court émis par GET /api/realtime/config, que la politique RLS de realtime.messages
(migration 0003) limite à son propre canal.

Avantage sur le WebSocket en mémoire : la diffusion marche quel que soit le serveur qui a
traité la requête (plusieurs workers ou instances). Le WebSocket /ws/messages reste servi
pour le dev sans Supabase et pour les clients pas encore mis à jour : on publie sur les deux.

Événements : « message » (payload = message au format API) et « notification »
(payload = type, title, message, related_id ; le client relit le compteur).
"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx
from jose import jwt
from sqlalchemy import event
from sqlalchemy.orm import Session

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_background: set[asyncio.Task] = set()   # garde une référence : sinon la tâche peut être collectée


def topic_for(user_id: str) -> str:
    return f"user:{user_id}"


def issue_token(user_id: str) -> tuple[str, int]:
    """Jeton Realtime (HS256, secret JWT du projet Supabase). Ne donne accès qu'au canal
    privé de l'utilisateur ; aucun droit sur les tables (RLS + aucun GRANT à authenticated)."""
    now = int(time.time())
    exp = now + settings.realtime_token_minutes * 60
    token = jwt.encode({"sub": str(user_id), "role": "authenticated", "aud": "authenticated",
                        "iat": now, "exp": exp}, settings.supabase_jwt_secret, algorithm="HS256")
    return token, exp


async def _broadcast(messages: list[dict]) -> None:
    key = settings.supabase_service_role_key
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(f"{settings.supabase_url.rstrip('/')}/realtime/v1/api/broadcast",
                                  json={"messages": messages},
                                  headers={"apikey": key, "Authorization": f"Bearer {key}"})
        if r.status_code >= 300:
            logger.warning(f"Realtime broadcast failed: {r.status_code} {r.text[:200]}")
    except httpx.HTTPError as e:
        logger.warning(f"Realtime broadcast unreachable: {e}")


async def publish_many(items: list[tuple[str, str, dict]]) -> None:
    """items = [(user_id, event, payload)]. Best-effort : une perte de diffusion n'est pas une
    perte de donnée (tout est en base, le client relit à la reconnexion)."""
    if not items:
        return
    from routers.websocket import manager  # import tardif : évite le cycle routers ↔ services
    for user_id, ev, payload in items:
        await manager.send_to(str(user_id), {"type": ev, **payload})
    if settings.realtime_enabled:
        await _broadcast([{"topic": topic_for(str(uid)), "event": ev, "payload": payload, "private": True}
                          for uid, ev, payload in items])


async def publish(user_id: str, ev: str, payload: dict) -> None:
    await publish_many([(user_id, ev, payload)])


# ── Notifications : diffusées après le commit de la transaction qui les crée ─────
_KEY = "realtime_pending"

def queue(session, user_id, ev: str, payload: dict) -> None:
    """À appeler dans une transaction : la diffusion n'a lieu que si elle est validée."""
    session.info.setdefault(_KEY, []).append((str(user_id), ev, payload))


@event.listens_for(Session, "after_commit")
def _after_commit(sync_session: Session) -> None:
    items = sync_session.info.pop(_KEY, None)
    if not items:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    task = loop.create_task(publish_many(items))
    _background.add(task)
    task.add_done_callback(_background.discard)


@event.listens_for(Session, "after_rollback")
def _after_rollback(sync_session: Session) -> None:
    sync_session.info.pop(_KEY, None)
