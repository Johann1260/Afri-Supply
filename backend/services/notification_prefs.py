"""Préférences de notification par canal et par catégorie (logigramme U.21).

Les notifications dans l'application partent toujours. L'email et le SMS ne partent que si
l'utilisateur les a gardés pour la catégorie. Les messages de sécurité (code, mot de passe,
activation du compte) ne passent pas par ici : ils sont toujours envoyés."""
from __future__ import annotations

import html
import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

CHANNELS = ("email", "sms")
CATEGORIES = ("order", "quotation", "message", "marketing")
DEFAULTS: dict[str, dict[str, bool]] = {
    "email": {"order": True, "quotation": True, "message": False, "marketing": False},
    "sms": {"order": False, "quotation": False, "message": False, "marketing": False},
}


def effective(prefs: dict[str, Any] | None) -> dict[str, dict[str, bool]]:
    prefs = prefs or {}
    return {ch: {cat: bool((prefs.get(ch) or {}).get(cat, DEFAULTS[ch][cat])) for cat in CATEGORIES}
            for ch in CHANNELS}


def wants(prefs: dict[str, Any] | None, channel: str, category: str) -> bool:
    return effective(prefs)[channel][category]


async def dispatch(session: AsyncSession, user_id: uuid.UUID, category: str, subject: str, text: str,
                   html_body: str | None = None) -> dict[str, bool]:
    """Envoie l'email et/ou le SMS selon les préférences. Jamais bloquant : appeler après le commit."""
    from db.models import User
    from services.email_service import send_email
    from services.otp_service import send_sms
    sent = {"email": False, "sms": False}
    try:
        user = await session.get(User, user_id)
        if user is None or user.account_status != "active":
            return sent
        if user.email and wants(user.notification_prefs, "email", category):
            sent["email"] = await send_email(user.email, subject, html_body or f"<p>{html.escape(text)}</p>")
        if user.phone and wants(user.notification_prefs, "sms", category):
            sent["sms"] = await send_sms(user.phone, text[:300])
    except Exception:  # noqa: BLE001 — une notification ne doit jamais faire échouer l'action
        logger.exception("dispatch notification failed")
    return sent
