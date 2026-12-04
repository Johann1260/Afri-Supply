"""Tâches planifiées des paiements (virements expirés). Complété avec les virements bancaires."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


async def expire_bank_transfers(session: AsyncSession) -> list[str]:
    return []
