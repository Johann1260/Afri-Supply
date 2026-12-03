"""Régressions des correctifs d'audit, vérifiées par le comportement (et non plus en lisant
les fichiers sources). Les cas qui ont besoin de la base sont dans test_auth.py
(refresh), test_orders_cart_messages.py (stock, confirmation Mobile Money, limit ≤ 100)."""
from jose import jwt

from config import get_settings
from services.auth_service import create_access_token, create_refresh_token

settings = get_settings()


def _claims(token):
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def test_c1_refresh_token_has_type_claim():
    assert _claims(create_refresh_token("u1"))["type"] == "refresh"


def test_c1_access_token_is_not_refresh():
    assert _claims(create_access_token("u1"))["type"] == "access"


async def test_c6_security_headers(client):
    r = await client.get("/api/categories/not-a-route-but-headers-still-set")
    assert "max-age=" in r.headers["Strict-Transport-Security"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"


async def test_c8_csp_no_unsafe_inline_script(client):
    r = await client.get("/api/categories/not-a-route-but-headers-still-set")
    csp = r.headers["Content-Security-Policy"]
    script_src = next(d for d in csp.split(";") if d.strip().startswith("script-src"))
    assert "'unsafe-inline'" not in script_src
