"""Limiteur de débit partagé.

Sur Vercel, chaque instance a sa propre mémoire : sans stockage commun, les quotas (connexion,
OTP, paiements…) se comptent par instance. RATE_LIMIT_STORAGE_URI (ex. redis://…) les rend
communs ; si ce stockage tombe, slowapi repasse en mémoire au lieu de refuser les requêtes.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

from config import get_settings


def make_limiter(**kwargs) -> Limiter:
    uri = get_settings().rate_limit_storage_uri
    if uri:
        kwargs.setdefault("storage_uri", uri)
        kwargs.setdefault("in_memory_fallback_enabled", True)
    return Limiter(key_func=get_remote_address, **kwargs)
