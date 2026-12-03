"""Journal des actions admin (PostgreSQL).

Avec `session`, l'entrée est ajoutée à la transaction de l'appelant : elle n'existe que si
l'action est validée. Sans session, elle est écrite à part et une erreur n'interrompt jamais
l'action principale.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AdminLog
from db.serialize import parse_uuid, row_to_dict
from db.session import get_sessionmaker

logger = logging.getLogger(__name__)


async def log_action(
    admin_id: str,
    admin_name: str,
    action: str,
    detail: str,
    target_type: str | None = None,
    target_id: str | None = None,
    session: AsyncSession | None = None,
) -> dict:
    entry = AdminLog(admin_id=parse_uuid(admin_id), admin_name=admin_name or "", action=action,
                     detail=detail, target_type=target_type,
                     target_id=str(target_id) if target_id is not None else None)
    if session is not None:
        session.add(entry)
        return {"admin_id": admin_id, "admin_name": admin_name, "action": action, "detail": detail,
                "target_type": target_type, "target_id": entry.target_id}
    try:
        async with get_sessionmaker()() as s:
            s.add(entry)
            await s.commit()
            await s.refresh(entry)
            return row_to_dict(entry)
    except Exception as e:  # ne jamais bloquer l'action principale pour un log
        logger.error(f"[ADMIN LOG] {e}")
        return {"admin_id": admin_id, "action": action, "detail": detail}
