"""Client Notch Pay (https://developer.notchpay.co) : Mobile Money MTN / Orange au Cameroun.

Flux : on initialise un paiement avec NOTRE référence (l'id de la transaction), puis on
déclenche la demande sur le téléphone de l'acheteur (il valide avec son code secret).
La confirmation ne se fie jamais au contenu d'un webhook : on relit le paiement chez
Notch Pay (GET /payments/{référence}) et on vérifie montant et devise avant de créer
les commandes.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
from decimal import Decimal

import httpx

from config import get_settings

logger = logging.getLogger(__name__)
CHANNELS = {"MTN": "cm.mtn", "Orange": "cm.orange"}


class NotchPayError(Exception):
    pass


def _headers() -> dict:
    s = get_settings()
    h = {"Authorization": s.notchpay_public_key, "Accept": "application/json"}
    if s.notchpay_private_key:
        h["X-Grant"] = s.notchpay_private_key
    return h


async def _call(method: str, path: str, json: dict | None = None) -> dict:
    s = get_settings()
    try:
        async with httpx.AsyncClient(base_url=s.notchpay_base_url, timeout=20) as c:
            r = await c.request(method, path, json=json, headers=_headers())
    except httpx.HTTPError as e:
        raise NotchPayError(f"Notch Pay injoignable : {e.__class__.__name__}") from e
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code >= 400:
        logger.warning("Notch Pay %s %s → %s %s", method, path, r.status_code, str(body)[:300])
        raise NotchPayError(body.get("message") or f"Erreur Notch Pay ({r.status_code})")
    return body


async def initialize(*, reference: str, amount: Decimal, email: str, phone: str, network: str,
                     callback: str, description: str) -> dict:
    """Crée le paiement chez Notch Pay ; retourne {provider_reference, authorization_url}."""
    body = await _call("POST", "/payments", {
        "amount": int(amount), "currency": "XAF", "email": email, "phone": phone,
        "reference": reference, "callback": callback, "description": description[:250],
        "locked_currency": "XAF", "locked_country": "CM", "locked_channel": CHANNELS.get(network)})
    tx = body.get("transaction") or {}
    return {"provider_reference": tx.get("reference") if isinstance(tx, dict) else None,
            "authorization_url": body.get("authorization_url")}


async def charge(reference: str, network: str, phone: str) -> None:
    """Envoie la demande de paiement sur le téléphone (USSD / notification de l'opérateur)."""
    await _call("POST", f"/payments/{reference}", {"channel": CHANNELS[network], "data": {"phone": phone}})


async def fetch(reference: str) -> dict:
    """État réel du paiement : {status, amount, currency}."""
    body = await _call("GET", f"/payments/{reference}")
    tx = body.get("transaction") or {}
    return {"status": (tx.get("status") or "").lower(), "amount": tx.get("amount"),
            "currency": (tx.get("currency") or "").upper(), "merchant_reference": tx.get("merchant_reference")}


def valid_signature(payload: bytes, signature: str | None) -> bool:
    secret = get_settings().notchpay_webhook_secret
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())
