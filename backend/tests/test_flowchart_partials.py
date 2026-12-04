"""Étapes partielles du logigramme terminées (décembre 2026) : prix réservé 24 h, panier par fournisseur,
re-revue d'une fiche modifiée, référence des promotions, NIU déjà inscrit, liste de contrôle KYC,
fiche de revue produit, attributs par famille, pièces jointes relues, fil rattaché, signalements,
recherche globale, indicateurs."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import update

from db.models import CartItem, Product, User
from db.session import get_sessionmaker

pytestmark = pytest.mark.asyncio
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


async def test_price_reserved_24h_and_cart_groups(client, buyer, supplier, product):
    r = await client.post("/api/cart/items", headers=buyer["headers"], json={"product_id": product["id"], "quantity": 2})
    assert r.status_code == 200, r.text
    # le fournisseur augmente son prix : l'acheteur garde le prix réservé
    async with get_sessionmaker()() as s:
        await s.execute(update(Product).where(Product.id == uuid.UUID(product["id"])).values(price=Decimal("9900")))
        await s.commit()
    cart = (await client.get("/api/cart", headers=buyer["headers"], params={"city": "Douala"})).json()
    item = cart["items"][0]
    assert item["price"] == 8500.0 and item["reserved_until"]
    g = cart["groups"][0]
    assert g["supplier_id"] == supplier["id"] and g["subtotal"] == 17000.0
    assert g["total_ht"] + g["total_vat"] == g["subtotal"]
    # réservation expirée : prix courant
    async with get_sessionmaker()() as s:
        await s.execute(update(CartItem).where(CartItem.user_id == uuid.UUID(buyer["id"]))
                        .values(added_at=datetime.now(timezone.utc) - timedelta(hours=25)))
        await s.commit()
    cart = (await client.get("/api/cart", headers=buyer["headers"])).json()
    assert cart["items"][0]["price"] == 9900.0 and cart["items"][0]["reserved_until"] is None


async def test_content_edit_goes_back_to_review_but_price_does_not(client, supplier, product):
    r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"], data={"stock_quantity": "40",
                                                                                              "price": "8000"})
    assert r.status_code == 200 and r.json()["is_approved"] is True
    r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"],
                         data={"description": "Tube acier carré galvanisé, longueur 6 m"})
    assert r.status_code == 200 and r.json()["is_approved"] is False


async def test_promo_must_beat_price_before_recent_raise(client, supplier, product):
    r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"], data={"price": "12000"})
    assert r.status_code == 200
    now = datetime.now(timezone.utc)
    promo = {"promo_price": "10000", "promo_starts_at": now.isoformat(),
             "promo_ends_at": (now + timedelta(days=5)).isoformat()}
    r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"], data=promo)
    assert r.status_code == 400 and "30 jours" in r.json()["detail"]
    r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"], data={**promo, "promo_price": "8000"})
    assert r.status_code == 200, r.text


async def test_register_detects_existing_nui(client, supplier):
    nui = f"M{uuid.uuid4().int % 10**12:012d}A"
    async with get_sessionmaker()() as s:
        await s.execute(update(User).where(User.id == uuid.UUID(supplier["id"])).values(nui=nui))
        await s.commit()
    body = {"email": f"n{uuid.uuid4().hex[:8]}@example.com", "password": "Motdepasse-2026", "full_name": "Test NIU",
            "phone": f"+2376{uuid.uuid4().int % 10**8:08d}", "user_type": "supplier", "nui": nui.lower()}
    r = await client.post("/api/auth/register", json=body)
    assert r.status_code == 409 and "déjà inscrite" in r.json()["detail"]
    r = await client.post("/api/auth/register", json={**body, "nui": "123"})
    assert r.status_code == 400


async def test_kyc_checklist_gates_approval(client, admin, make_user):
    sup = await make_user("supplier")
    async with get_sessionmaker()() as s:
        await s.execute(update(User).where(User.id == uuid.UUID(sup["id"])).values(
            nui=f"M{uuid.uuid4().int % 10**12:012d}B", rc_number="RC/DLA/2019/B/1234", phone_verified=True,
            phone=f"+2376{uuid.uuid4().int % 10**8:08d}",
            company_documents=["kyc/doc.pdf"], account_status="pending_review"))
        await s.commit()
    c = (await client.get(f"/api/admin/users/{sup['id']}/kyc-checklist", headers=admin["headers"])).json()
    assert all(i["ok"] for i in c["items"] if i["auto"])
    manual = [i["key"] for i in c["items"] if not i["auto"]]
    r = await client.post(f"/api/admin/users/{sup['id']}/verify", headers=admin["headers"], json={"checked": manual[:1]})
    assert r.status_code == 400
    r = await client.post(f"/api/admin/users/{sup['id']}/verify", headers=admin["headers"], json={"checked": manual})
    assert r.status_code == 200, r.text


async def test_product_review_sheet_and_duplicates(client, admin, supplier, category, make_product):
    a = await make_product(supplier, category, name=f"Ciment CPJ 42.5 sac {uuid.uuid4().hex[:4]}")
    await make_product(supplier, category, name=a["name"] + " x")
    r = (await client.get(f"/api/admin/products/{a['id']}/review", headers=admin["headers"])).json()
    assert 0 <= r["score"] <= 100 and r["missing"]
    assert any(d["same_supplier"] for d in r["duplicates"])


async def test_category_attributes(client, admin, category):
    r = await client.put(f"/api/admin/categories/{category['id']}/attributes", headers=admin["headers"],
                         json={"attributes": ["Nuance", "Épaisseur (mm)", "Nuance"]})
    assert r.status_code == 200
    got = (await client.get(f"/api/categories/{category['id']}/attributes")).json()
    assert got["attributes"] == ["Nuance", "Épaisseur (mm)"]


async def test_rfq_attachments_need_team_review(client, buyer, supplier, admin):
    r = await client.post("/api/rfq/lots", headers=buyer["headers"], json={
        "title": "Charpente métallique", "delivery_location": "Douala", "closes_in_days": 5,
        "lots": [{"title": "IPE 200", "quantity": 20, "unit": "barre", "grade": "S275",
                  "certificates": ["Certificat matière 3.1"]}]})
    rid = r.json()["id"]
    r = await client.post(f"/api/rfq/{rid}/attachments", headers=buyer["headers"],
                          files={"file": ("plan.pdf", PDF, "application/pdf")})
    assert r.status_code == 201, r.text
    seen = (await client.get(f"/api/rfq/{rid}/attachments", headers=supplier["headers"])).json()
    assert seen["attachments"] == [] and seen["pending_review"] is True
    assert (await client.get(f"/api/rfq/{rid}/attachments/0", headers=supplier["headers"])).status_code == 403
    # demande ouverte (non accompagnée) : l'équipe valide quand même les pièces, sans autre modification possible
    r = await client.put(f"/api/admin/sourcing/{rid}", headers=admin["headers"], json={"approve_attachments": True})
    assert r.status_code == 200, r.text
    assert (await client.put(f"/api/admin/sourcing/{rid}", headers=admin["headers"],
                             json={"approve_attachments": True, "title": "Autre"})).status_code == 400
    mine = (await client.get(f"/api/rfq/{rid}/attachments", headers=buyer["headers"])).json()
    assert mine["approved"] is True and mine["attachments"][0]["name"] == "plan.pdf"
    d =(await client.get(f"/api/rfq/{rid}/details", headers=buyer["headers"])).json()
    assert d["lots"][0]["grade"] == "S275" and d["lots"][0]["certificates"] == ["Certificat matière 3.1"]


async def test_message_thread_linked_to_order(client, buyer, supplier, product, make_order):
    o = await make_order(buyer, product)
    r = await client.post("/api/messages", headers=buyer["headers"],
                          json={"receiver_id": supplier["id"], "content": "Livraison prévue jeudi ?", "order_id": o["id"]})
    assert r.status_code == 200 and r.json()["order_id"] == o["id"]
    r = await client.post("/api/messages", headers=buyer["headers"],
                          json={"receiver_id": supplier["id"], "content": "Et celle-ci ?", "order_id": str(uuid.uuid4())})
    assert r.status_code == 404


async def test_report_message_and_moderation(client, buyer, supplier, admin, product, make_order):
    await make_order(buyer, product)
    m = (await client.post("/api/messages", headers=supplier["headers"],
                           json={"receiver_id": buyer["id"], "content": "Message désagréable"})).json()
    r = await client.post("/api/reports", headers=buyer["headers"],
                          json={"kind": "message", "target_id": m["id"], "reason": "Propos déplacés"})
    assert r.status_code == 201
    rows = (await client.get("/api/admin/content-reports", headers=admin["headers"])).json()
    rep = next(x for x in rows if x["target_id"] == m["id"])
    r = await client.put(f"/api/admin/content-reports/{rep['id']}", headers=admin["headers"], json={"action": "remove"})
    assert r.status_code == 200


async def test_global_search_scoped_to_user(client, buyer, supplier, category, make_product, make_order, make_user):
    tag = uuid.uuid4().hex[:8]
    product = await make_product(supplier, category, name=f"Grillage soudé {tag}")
    o = await make_order(buyer, product)
    num = o.get("order_number") or ""
    r = (await client.get("/api/search", headers=buyer["headers"], params={"q": tag})).json()
    assert any(p["id"] == product["id"] for p in r["products"])
    if num:
        mine = (await client.get("/api/search", headers=buyer["headers"], params={"q": num})).json()
        assert any(x["number"] == num for x in mine["orders"])
        other = await make_user("buyer")
        theirs = (await client.get("/api/search", headers=other["headers"], params={"q": num})).json()
        assert theirs["orders"] == []


async def test_admin_kpis(client, admin):
    s = (await client.get("/api/admin/stats", headers=admin["headers"])).json()
    assert "platform_revenue" in s and "rfq_liquidity" in s and "gmv_30d" in s
