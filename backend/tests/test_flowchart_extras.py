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


async def test_attachment_never_between_buyer_and_supplier(client, buyer, supplier, admin, product, make_order, make_user):
    """Un fichier peut porter des coordonnées : jamais entre acheteur et fournisseur, même après commande."""
    files = {"file": ("plan.png", PNG, "image/png")}
    await make_order(buyer, product)
    r = await client.post("/api/messages/attachment", headers=buyer["headers"],
                          data={"receiver_id": supplier["id"], "content": "Voici le plan"}, files=files)
    assert r.status_code == 403
    # avec l'équipe AfriSupply, oui
    r = await client.post("/api/messages/attachment", headers=admin["headers"],
                          data={"receiver_id": buyer["id"], "content": "Votre facture"}, files=files)
    assert r.status_code == 200, r.text
    m = r.json()
    got = await client.get(f"/api/messages/attachment/{m['id']}", headers=buyer["headers"])
    assert got.status_code == 200 and got.content.startswith(PNG[:8])
    stranger = await make_user("buyer")
    assert (await client.get(f"/api/messages/attachment/{m['id']}",
                             headers=stranger["headers"])).status_code == 404


async def test_contacts_never_shared_even_after_orders(client, buyer, supplier, product, make_order):
    """Règle absolue : aucune coordonnée ne circule, quel que soit le nombre de commandes payées."""
    for _ in range(3):
        await make_order(buyer, product)
    r = await client.post("/api/messages", headers=buyer["headers"],
                          json={"receiver_id": supplier["id"], "content": "Mon numéro : 699 12 34 56"})
    assert r.json()["is_system_warning"] is True
    got = (await client.get(f"/api/messages/{buyer['id']}", headers=supplier["headers"])).json()["messages"]
    assert not any("699" in m["content"] for m in got)
    # fiche produit : le fournisseur ne peut pas y glisser un téléphone ou un e-mail
    r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"],
                         data={"description": "Qualité pro. Appelez 677 11 22 33 ou ventes@exemple.cm"})
    assert r.status_code == 200, r.text
    # la description modifiée repasse en revue (F2.8) : relue côté fournisseur
    desc = (await client.get(f"/api/products/{product['id']}", headers=supplier["headers"])).json()["description"]
    assert "677" not in desc and "@" not in desc and "[coordonnées masquées]" in desc
    # boutique publique : identité réelle et contacts jamais exposés
    store = (await client.get(f"/api/store/{supplier['id']}", headers=buyer["headers"])).json()["supplier"]
    assert store["phone"] is None and store["email"] is None and store["company_name"].startswith("Partenaire-")


async def test_order_free_text_masked(client, buyer, product, make_order):
    from db.models import Order
    from db.session import get_sessionmaker
    order = await make_order(buyer, product)
    async with get_sessionmaker()() as s:
        o = await s.get(Order, __import__("uuid").UUID(order["id"]))
        o.shipping_address = "Rue 12, Akwa — appeler le +237 6 99 00 11 22"
        o.notes = "écrire à acheteur@gmail.com"
        await s.commit()
        await s.refresh(o)
        assert "699" not in o.shipping_address.replace(" ", "") and "@" not in o.notes
        assert o.shipping_address.startswith("Rue 12, Akwa")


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


async def test_delivered_price_by_city(client, make_user, make_product, category):
    from db.models import DeliveryRate
    near, far = await make_user("supplier"), await make_user("supplier")
    cheap_far = await make_product(far, category, name="Tube far", price=Decimal("8000"), min_order_quantity=10)
    dear_near = await make_product(near, category, name="Tube near", price=Decimal("8200"), min_order_quantity=10)
    async with get_sessionmaker()() as s:
        s.add_all([DeliveryRate(supplier_id=uuid.UUID(near["id"]), city="Douala", fee=Decimal("2000"), lead_days=1),
                   DeliveryRate(supplier_id=uuid.UUID(far["id"]), city="Garoua", fee=Decimal("90000"), lead_days=5)])
        await s.commit()
    # Douala : seul le fournisseur local livre ; prix livré = (8 200 × 10 + 2 000) / 10
    r = await client.get("/api/products", params={"category_id": category["id"], "city": "douala",
                                                  "deliverable_only": True, "sort_by": "delivered_price",
                                                  "sort_order": "asc"})
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [p["id"] for p in rows] == [dear_near["id"]]
    assert rows[0]["delivery_city"] == "Douala" and rows[0]["delivered_unit_price"] == 8400.0
    assert rows[0]["delivered_total_moq"] == 84000.0
    # Garoua sans filtre : les deux produits, le non-livrable signalé et trié en dernier
    rows = (await client.get("/api/products", params={"category_id": category["id"], "city": "Garoua",
                                                      "sort_by": "delivered_price", "sort_order": "asc"})).json()
    assert rows[0]["id"] == cheap_far["id"] and rows[0]["delivered_unit_price"] == 17000.0
    assert rows[-1]["delivers_to_city"] is False
    count = (await client.get("/api/products/count", params={"category_id": category["id"], "city": "Garoua",
                                                             "deliverable_only": True})).json()
    assert count["count"] == 1
    detail = (await client.get(f"/api/products/{dear_near['id']}", params={"city": "Douala"})).json()
    assert detail["delivery_fee"] == 2000.0 and detail["delivery_lead_days"] == 1
    assert (await client.get("/api/products", params={"sort_by": "delivered_price"})).status_code == 400
