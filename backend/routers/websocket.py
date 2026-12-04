from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import jwt
from jwt import PyJWTError as JWTError
from database import get_redis
from db.session import get_sessionmaker
from services import message_service as ms, realtime_service
from config import get_settings
import json, asyncio, logging

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])
settings = get_settings()

class ConnectionManager:
    def __init__(self):
        self.active: dict[str, list[WebSocket]] = {}

    def connect(self, user_id: str, ws: WebSocket):
        self.active.setdefault(user_id, []).append(ws)

    def disconnect(self, user_id: str, ws: WebSocket):
        conns = self.active.get(user_id, [])
        if ws in conns: conns.remove(ws)
        if not conns: self.active.pop(user_id, None)

    async def send_to(self, user_id: str, data: dict):
        for ws in list(self.active.get(user_id, [])):
            try:
                await ws.send_json(data)
            except (WebSocketDisconnect, RuntimeError, ConnectionError):
                self.disconnect(user_id, ws)
            except Exception as e:
                logger.error(f"WS send_to {user_id} unexpected error: {e}")

manager = ConnectionManager()

@router.websocket("/ws/messages")
async def ws_messages(websocket: WebSocket):
    """JWT transmis dans le premier message JSON {type:"auth", token:"..."} — jamais dans l URL."""
    await websocket.accept()
    try:
        auth_raw = await asyncio.wait_for(websocket.receive_text(), timeout=10)
        auth_msg = json.loads(auth_raw)
        if auth_msg.get("type") != "auth":
            await websocket.close(4001); return
        token = auth_msg.get("token", "")
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id = payload.get("sub")
        if not user_id or payload.get("type") != "access":
            await websocket.close(4001); return
    except (JWTError, asyncio.TimeoutError, json.JSONDecodeError, ValueError, KeyError):
        await websocket.close(4001); return

    from dependencies import _load_user  # session courte : pas de connexion tenue pendant le WS
    user = await _load_user(user_id)
    if not user or user.get("account_status", "active") in (
        "pending_email", "inactive", "suspended", "banned", "rejected", "deleted"
    ):
        await websocket.close(4001); return
    # Vérifie que le token n'a pas été invalidé (logout, reset password, etc.)
    inv_at = user.get("token_invalidated_at")
    if inv_at and payload.get("iat", 0) < inv_at:
        await websocket.close(4001); return

    manager.connect(user_id, websocket)
    r = await get_redis()
    rate_key = f"ws_rate:{user_id}"

    try:
        while True:
            raw = await asyncio.wait_for(websocket.receive_text(), timeout=60)
            try:
                data = json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                continue

            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            receiver_id = data.get("receiver_id")
            content = str(data.get("content", "")).strip()[:2000]
            if not receiver_id or not content:
                continue

            # Rate limiting atomique Redis (pipeline INCR+EXPIRE)
            if r:
                try:
                    pipe = r.pipeline()
                    pipe.incr(rate_key)
                    pipe.expire(rate_key, 60)
                    results = await pipe.execute()
                    if results[0] > 30:
                        await websocket.send_json({"type": "error", "message": "Limite de messages atteinte"})
                        continue
                except Exception:
                    pass  # Redis down -> pas de rate limiting, on continue

            # Même règles que POST /messages (commande payée, anti-contournement)
            async with get_sessionmaker()() as session:
                try:
                    msg, blocked = await ms.send(session, user, receiver_id, content,
                                                 data.get("product_id"), "ws_bypass")
                except ms.MessageRefused as e:
                    await websocket.send_json({"type": "error", "message": e.detail})
                    continue
                await session.commit()
            out = ms.message_dict(msg, user_id)
            if not blocked:  # destinataire : Supabase Realtime et WebSocket intégré
                await realtime_service.publish(receiver_id, "message", out)
            await websocket.send_json({"type": "message", **out})

    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        manager.disconnect(user_id, websocket)
