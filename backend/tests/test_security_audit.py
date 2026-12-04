"""Audit de sécurité (décembre 2026) : pas de lecture directe des tables par le jeton Realtime,
pas de redirection ouverte après Stripe."""
import pytest
from sqlalchemy import text

from db.session import get_sessionmaker

pytestmark = pytest.mark.asyncio


async def test_client_roles_cannot_read_tables():
    async with get_sessionmaker()() as s:
        roles = (await s.execute(text(
            "select rolname from pg_roles where rolname in ('anon','authenticated')"))).scalars().all()
        for role in roles:
            rows = (await s.execute(text(
                "select table_name, privilege_type from information_schema.role_table_grants "
                "where table_schema = 'public' and grantee = :r"), {"r": role})).all()
            assert rows == [], f"{role} garde des droits : {rows}"
        policies = (await s.execute(text(
            "select policyname from pg_policies where schemaname = 'public' "
            "and 'authenticated' = any(roles)"))).scalars().all()
        assert policies == []


def test_stripe_return_url_is_allow_listed():
    from config import get_settings
    settings = get_settings()
    from routers.payments import _return_base
    base = settings.frontend_url.rstrip("/")
    assert _return_base("https://evil.example") == base
    assert _return_base(base + "/") == base


def test_native_telemetry_disabled():
    """Régression : la télémétrie native de FastAPI faisait répondre 500 à toute requête sur Vercel."""
    from main import app
    assert not any(app._telemetry.get(k) for k in ("tracing", "metrics", "logs"))
