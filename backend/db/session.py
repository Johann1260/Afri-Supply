"""Accès PostgreSQL : moteur async SQLAlchemy + session par requête.

Usage dans un router :
    async def endpoint(session: AsyncSession = Depends(get_session)): ...

Un endpoint qui écrit appelle `await session.commit()` lui-même, AVANT de répondre :
un commit fait après le `yield` peut s'exécuter une fois la réponse envoyée, et un
échec y serait invisible pour le client. Tout ce qui n'est pas validé est annulé.
"""
import uuid
from collections.abc import AsyncIterator

from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine, _sessionmaker
    if _engine is None:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL non configurée")
        # Sans serveur : une instance peut être gelée entre deux requêtes, ses connexions
        # mortes ; on n'en garde aucune (NullPool), le pooler Supabase mutualise.
        pool_args = ({"poolclass": NullPool} if settings.serverless else
                     {"pool_size": settings.db_pool_size, "max_overflow": settings.db_max_overflow,
                      "pool_pre_ping": True, "pool_recycle": 1800})
        _engine = create_async_engine(
            settings.database_url,
            **pool_args,
            # Pooler Supabase (Supavisor, mode transaction) : plusieurs clients partagent une
            # même connexion serveur. Des noms de requêtes préparées uniques, et le cache de
            # requêtes d'asyncpg coupé (sinon il nomme les siennes __asyncpg_stmt_N__), évitent
            # l'erreur « prepared statement ... already exists ». Sans effet en connexion directe.
            connect_args={"prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4()}__",
                          "statement_cache_size": 0},
        )
        _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def get_session() -> AsyncIterator[AsyncSession]:
    """Dépendance FastAPI : une session (transaction) par requête, annulée si non validée."""
    async with get_sessionmaker()() as session:
        yield session  # la fermeture annule toute transaction non validée


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _sessionmaker = None
