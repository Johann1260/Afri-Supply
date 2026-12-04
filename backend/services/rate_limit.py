"""Limiteur de débit partagé.

Sur Vercel, chaque instance a sa propre mémoire : sans stockage commun, les quotas (connexion,
OTP, paiements…) se comptent par instance. RATE_LIMIT_STORAGE_URI (ex. redis://…), ou à défaut REDIS_URL en
serverless, les rend communs ; si ce stockage tombe, slowapi repasse en mémoire au lieu de refuser les requêtes.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

from config import get_settings


def make_limiter(**kwargs) -> Limiter:
    st = get_settings()
    uri = st.rate_limit_storage_uri
    # Sans réglage explicite, en serverless, on réutilise le Redis du cache (déjà partagé).
    if not uri and st.serverless and st.redis_url and "localhost" not in st.redis_url:
        uri = st.redis_url
    if uri:
        kwargs.setdefault("storage_uri", uri)
        kwargs.setdefault("in_memory_fallback_enabled", True)
    return Limiter(key_func=get_remote_address, **kwargs)
