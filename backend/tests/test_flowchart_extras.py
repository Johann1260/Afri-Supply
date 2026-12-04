"""Compléments du logigramme : promotions, prolongation et relance des demandes de devis,
performance fournisseur, pièces jointes et conversations « résolu »."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from db.models import RFQInvitation
from db.session import get_sessionmaker

pytestmark = pytest.mark.asyncio

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def test_promo_only_filter(client, make_product, supplier, category):
    now = datetime.now(timezone.utc)
    promo = await make_product(supplier, category, name=f"Promo {uuid.uuid4().hex[:6]}", promo_price=Decimal("7000"),
                               promo_starts_at=now - timedelta(days=1), promo_ends_at=now + timedelta(days=5))
    plain = await make_product(supplier, category, name=f"Plain {uuid.uuid4().hex[:6]}")
    r = await client.get("/api/products", params={"promo_only": True, "category_id": category["id"]})
    assert r.status_code == 200
    ids = {p["id"] for p in (r.json()["products"] if isinstance(r.json(), dict) else r.json())}
    assert promo["id"] in ids and plain["id"] not in ids


async def _lot_rfq(client, buyer):
    r = await client.post("/api/rfq/lots", headers=buyer["headers"], json={
        "title": "Tôles et tubes", "delivery_location": "Douala", "closes_in_days": 5,
        "lots": [{"title": "Tôle 2 mm", "quantity": 50}]})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def test_buyer_extends_rfq_deadline(client, buyer, supplier):
    rid = await _lot_rfq(client, buyer)
    later = (datetime.now(timezone.utc) + timedelta(days=12)).isoformat()
    r = await client.post(f"/api/rfq/{rid}/extend", headers=buyer["headers"], json={"closes_at": later})
    assert r.status_code == 200, r.text
    # Pas avant la date actuelle, pas au-delà de 60 jours, pas par un tiers
    sooner = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert (await client.post(f"/api/rfq/{rid}/extend", headers=buyer["headers"],
                              json={"closes_at": sooner})).status_code == 400
    far = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()
    assert (await client.post(f"/api/rfq/{rid}/extend", headers=buyer["headers"],
                              json={"closes_at": far})).status_code == 400
    assert (await client.post(f"/api/rfq/{rid}/extend", headers=supplier["headers"],
                              json={"closes_at": later})).status_code == 403


async def test_silent_supplier_reminded_once(client, buyer, supplier):
    from services.rfq_jobs import remind_silent_suppliers
    rid = await _lot_rfq(client, buyer)
    async with get_sessionmaker()() as s:
        s.add(RFQInvitation(rfq_id=uuid.UUID(rid), supplier_id=uuid.UUID(supplier["id"]),
                            created_at=datetime.now(timezone.utc) - timedelta(days=3)))
        await s.commit()
    async with get_sessionmaker()() as s:
        assert rid in await remind_silent_suppliers(s)
    async with get_sessionmaker()() as s:
        assert rid not in await remind_silent_suppliers(s)
        inv = (await s.execute(select(RFQInvitation).where(RFQInvitation.rfq_id == uuid.UUID(rid)))).scalar_one()
        assert inv.reminded_at is not None


async def test_supplier_performance(client, supplier, buyer, product, make_order):
    await make_order(buyer, product, accepted_at=datetime.now(timezone.utc))
    r = await client.get("/api/supplier/performance", headers=supplier["headers"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["orders"] == 1
    acc = next(i for i in d["indicators"] if i["key"] == "acceptance_rate")
    assert acc["value"] == 100.0 and acc["level"] == "good"
    assert (await client.get("/api/supplier/performance", headers=buyer["headers"])).status_code == 403


async def test_attachment_needs_paid_order(client, buyer, supplier, product, make_order, make_user):
    files = {"file": ("plan.png", PNG, "image/png")}
    r = await client.post("/api/messages/attachment", headers=buyer["headers"],
                          data={"receiver_id": supplier["id"]}, files=files)
    assert r.status_code == 403
    await make_order(buyer, product)
    r = await client.post("/api/messages/attachment", headers=buyer["headers"],
                          data={"receiver_id": supplier["id"], "content": "Voici le plan"}, files=files)
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["attachment_name"] == "plan.png" and m["content"] == "Voici le plan"
    got = await client.get(f"/api/messages/attachment/{m['id']}", headers=supplier["headers"])
    assert got.status_code == 200 and got.content.startswith(b"\x89PNG")
    stranger = await make_user("buyer")
    assert (await client.get(f"/api/messages/attachment/{m['id']}",
                             headers=stranger["headers"])).status_code == 404


async def test_conversation_resolved_reopens_on_new_message(client, buyer, supplier, product, make_order):
    await make_order(buyer, product)
    await client.post("/api/messages", headers=buyer["headers"],
                      json={"receiver_id": supplier["id"], "content": "Bonjour, livraison jeudi ?"})
    r = await client.put(f"/api/messages/conversations/{buyer['id']}/resolved", headers=supplier["headers"],
                         json={"resolved": True})
    assert r.status_code == 200
    conv = lambda rows: next(c for c in rows if c["partner_id"] == buyer["id"])  # noqa: E731
    rows = (await client.get("/api/messages/conversations", headers=supplier["headers"])).json()
    assert conv(rows)["resolved"] is True
    await client.post("/api/messages", headers=buyer["headers"],
                      json={"receiver_id": supplier["id"], "content": "Et pour la facture ?"})
    rows = (await client.get("/api/messages/conversations", headers=supplier["headers"])).json()
    assert conv(rows)["resolved"] is False
