from redis.asyncio import Redis
from config import get_settings
import logging

logger = logging.getLogger(__name__)
settings = get_settings()

# PostgreSQL : voir db/session.py.
# Redis (with reconnect backoff to avoid log/connect storm when down)
import time
_redis: Redis | None = None
_redis_failed_at: float = 0.0
_REDIS_RETRY_AFTER = 30  # seconds

async def get_redis() -> Redis | None:
    global _redis, _redis_failed_at
    if _redis is not None:
        # Vérifier que la connexion est toujours vivante (évite stale connection crash)
        try:
            await _redis.ping()
            return _redis
        except Exception:
            # Connexion périmée (réseau, ou boucle asyncio différente en serverless) :
            # on se reconnecte tout de suite au lieu de couper le cache 30 s.
            _redis = None
            logger.warning("Redis connection lost — reconnecting")
    if _redis_failed_at and (time.monotonic() - _redis_failed_at) < _REDIS_RETRY_AFTER:
        return None  # backoff: skip silently until retry window
    try:
        client = Redis.from_url(settings.redis_url, decode_responses=True,
                                # Redis distant (Upstash) : ne jamais bloquer une requête
                                socket_connect_timeout=3, socket_timeout=3, retry_on_timeout=True)
        await client.ping()
        _redis = client
        _redis_failed_at = 0.0
        logger.info("Redis connected")
        return _redis
    except Exception as e:
        _redis_failed_at = time.monotonic()
        logger.warning(f"Redis unavailable ({e}) — cache disabled, retry in {_REDIS_RETRY_AFTER}s")
        return None

async def close_connections():
    global _redis
    if _redis:
        await _redis.close()