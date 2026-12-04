"""Carnet d'adresses et créneau (B3.3), certificats sur devis et commande (F4.5, F5.4),
commande préparée (F5.4), préférences de notification (U.21), performance complétée (F6.4)."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException

from db.models import ProductView, Quotation
from db.session import get_sessionmaker

pytestmark = pytest.mark.asyncio

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def test_address_book_keeps_one_default(client, buyer, make_user):
    h = buyer["headers"]
    a = (await client.post("/api/addresses", headers=h, json={
        "label": "Dépôt", "address": "Rue 1.234, Bonabéri", "city": "Douala"})).json()
    assert a["is_default"] is True   # la première adresse devient l'adresse par défaut
    b = (await client.post("/api/addresses", headers=h, json={
        "label": "Chantier", "address": "Quartier Bastos", "city": "Yaoundé", "is_default": True})).json()
    rows = (await client.get("/api/addresses", headers=h)).json()
    assert [r["id"] for r in rows if r["is_default"]] == [b["id"]]
    other = await make_user("buyer")
    assert (await client.delete(f"/api/addresses/{b['id']}", headers=other["headers"])).status_code == 404
    assert (await client.delete(f"/api/addresses/{b['id']}", headers=h)).status_code == 200
    rows = (await client.get("/api/addresses", headers=h)).json()
    assert rows == [{**a, "is_default": True}]


async def test_delivery_slot_bounds():
    from models.payment import BankTransferRequest
    from routers.payments import _slot
    ok = BankTransferRequest(delivery_date=datetime.now(timezone.utc).date() + timedelta(days=3), delivery_window="morning")
    assert _slot(ok)["delivery_window"] == "morning"
    with pytest.raises(HTTPException):
        _slot(BankTransferRequest(delivery_date=datetime.now(timezone.utc).date()))
    with pytest.raises(Exception):
        BankTransferRequest(delivery_window="night")


async def test_supplier_marks_prepared_and_attaches_certificate(client, buyer, supplier, product, make_order,
                                                                make_user):
    o = await make_order(buyer, product, status="processing", delivery_date=datetime.now(timezone.utc).date() + timedelta(days=4),
                         delivery_window="afternoon")
    d = (await client.get(f"/api/orders/{o['id']}", headers=supplier["headers"])).json()
    assert "prepared" in d["actions"] and d["delivery_window"] == "afternoon"
    assert (await client.post(f"/api/orders/{o['id']}/prepared", headers=buyer["headers"])).status_code == 403
    assert (await client.post(f"/api/orders/{o['id']}/prepared", headers=supplier["headers"])).status_code == 200
    assert (await client.post(f"/api/orders/{o['id']}/prepared", headers=supplier["headers"])).status_code == 400
    files = {"file": ("certificat-conformite.png", PNG, "image/png")}
    assert (await client.post(f"/api/documents/order/{o['id']}", headers=buyer["headers"],
                              files=files)).status_code == 403
    r = await client.post(f"/api/documents/order/{o['id']}", headers=supplier["headers"],
                          data={"kind": "certificate"}, files=files)
    assert r.status_code == 201, r.text
    docs = (await client.get(f"/api/documents/order/{o['id']}", headers=buyer["headers"])).json()
    assert [x["name"] for x in docs] == ["certificat-conformite.png"]
    got = await client.get(f"/api/documents/{docs[0]['id']}/file", headers=buyer["headers"])
    assert got.status_code == 200 and got.content.startswith(b"\x89PNG")
    stranger = await make_user("buyer")
    assert (await client.get(f"/api/documents/{docs[0]['id']}/file",
                             headers=stranger["headers"])).status_code == 404
    assert (await client.delete(f"/api/documents/{docs[0]['id']}", headers=buyer["headers"])).status_code == 403


async def test_quotation_certificate_visible_to_buyer_only(client, buyer, supplier, make_user):
    r = await client.post("/api/rfq/lots", headers=buyer["headers"], json={
        "title": "Ciment", "delivery_location": "Douala", "closes_in_days": 5,
        "lots": [{"title": "CEM II", "quantity": 100}]})
    rid = r.json()["id"]
    qid = uuid.uuid4()
    async with get_sessionmaker()() as s:
        s.add(Quotation(id=qid, rfq_id=uuid.UUID(rid), supplier_id=uuid.UUID(supplier["id"]),
                        unit_price=Decimal("5000"), quantity=100, delivery_time_days=5))
        await s.commit()
    files = {"file": ("fiche.pdf", b"%PDF-1.4\n" + b"0" * 64, "application/pdf")}
    r = await client.post(f"/api/documents/quotation/{qid}", headers=supplier["headers"],
                          data={"kind": "datasheet"}, files=files)
    assert r.status_code == 201, r.text
    assert len((await client.get(f"/api/documents/quotation/{qid}", headers=buyer["headers"])).json()) == 1
    rival = await make_user("supplier")
    assert (await client.get(f"/api/documents/quotation/{qid}", headers=rival["headers"])).status_code == 404
    assert (await client.post(f"/api/documents/quotation/{qid}", headers=rival["headers"],
                              files=files)).status_code == 403


async def test_notification_preferences_gate_email(client, buyer, monkeypatch):
    h = buyer["headers"]
    prefs = (await client.get("/api/notifications/preferences", headers=h)).json()["preferences"]
    assert prefs["email"]["order"] is True and prefs["sms"]["order"] is False
    assert (await client.put("/api/notifications/preferences", headers=h,
                             json={"preferences": {"fax": {"order": True}}})).status_code == 400
    r = await client.put("/api/notifications/preferences", headers=h,
                         json={"preferences": {"email": {"order": False}, "sms": {"order": True}}})
    assert r.json()["preferences"]["email"]["quotation"] is True   # le reste est conservé
    sent = []

    async def fake_email(to, subject, html): sent.append(("email", to)); return True

    async def fake_sms(to, body): sent.append(("sms", to)); return True
    import services.email_service as es
    import services.otp_service as otp
    monkeypatch.setattr(es, "send_email", fake_email)
    monkeypatch.setattr(otp, "send_sms", fake_sms)
    from services.notification_prefs import dispatch
    async with get_sessionmaker()() as s:
        out = await dispatch(s, uuid.UUID(buyer["id"]), "order", "Sujet", "Texte")
    assert out == {"email": False, "sms": True} and [k for k, _ in sent] == ["sms"]


async def test_performance_has_views_and_win_rate(client, supplier, buyer, product):
    async with get_sessionmaker()() as s:
        s.add(ProductView(user_id=uuid.UUID(buyer["id"]), product_id=uuid.UUID(product["id"]),
                          viewed_at=datetime.now(timezone.utc)))
        await s.commit()
    d = (await client.get("/api/supplier/performance", headers=supplier["headers"])).json()
    assert d["product_views"] == 1 and d["viewed_products"] == 1
    assert any(i["key"] == "quote_win_rate" for i in d["indicators"])
