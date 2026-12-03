from fastapi import APIRouter, Depends

from config import get_settings
from dependencies import get_current_user
from services import realtime_service

router = APIRouter(prefix="/realtime", tags=["realtime"])
settings = get_settings()


@router.get("/config")
async def realtime_config(u: dict = Depends(get_current_user)):
    """Paramètres d'abonnement du navigateur à son canal privé.
    enabled=false : pas de Supabase configuré, le client utilise le WebSocket /ws/messages."""
    if not settings.realtime_enabled:
        return {"enabled": False}
    token, exp = realtime_service.issue_token(u["id"])
    return {"enabled": True, "url": settings.supabase_url.rstrip("/"), "anon_key": settings.supabase_anon_key,
            "topic": realtime_service.topic_for(u["id"]), "token": token, "expires_at": exp}
