"""Administration : rapprochement, indicateurs détaillés, grille de commission avec préavis,
appel et recommandation de sourcing, médiation à trois des litiges."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from db.models import Category, Dispute, Notification, PaymentTransaction, PlatformSetting, TradeAssurance
from db.session import get_sessionmaker

pytestmark = pytest.mark.asyncio


async def test_reconciliation_flags_and_resolves_gap(client, admin, buyer, product, make_order):
    txid = uuid.uuid4()
    async with get_sessionmaker()() as s:
        s.add(PaymentTransaction(id=txid, user_id=uuid.UUID(buyer["id"]), payment_type="mobile_money", status="paid",
                                 amount_xaf=Decimal("20000"), cart_snapshot=[], phone_number="+237670000000", network="MTN"))
        await s.commit()
    await make_order(buyer, product, quantity=2, payment_transaction_id=txid)   # 17 000 XAF : 3 000 XAF d'écart
    r = await client.get("/api/admin/reconciliation", headers=admin["headers"])
    assert r.status_code == 200, r.text
    item = next(i for i in r.json()["items"] if i["key"] == f"payment_mismatch:{txid}")
    assert item["amount"] == 3000.0
    # La commande payée sans séquestre est aussi signalée
    assert any(i["kind"] == "escrow_missing" for i in r.json()["items"])
    assert (await client.post("/api/admin/reconciliation/resolve", headers=admin["headers"],
                              json={"key": item["key"], "note": "Frais opérateur, réf. MTN 42"})).status_code == 200
    keys = {i["key"] for i in (await client.get("/api/admin/reconciliation", headers=admin["headers"])).json()["items"]}
    assert item["key"] not in keys
    assert (await client.post("/api/admin/reconciliation/resolve", headers=admin["headers"],
                              json={"key": "payment_mismatch:nope", "note": "test"})).status_code == 404
    assert (await client.get("/api/admin/reconciliation", headers=buyer["headers"])).status_code == 403


@pytest.mark.parametrize("group", ["category", "city", "month"])
async def test_analytics_groups(client, admin, buyer, product, make_order, group):
    await make_order(buyer, product, shipping_city="douala")
    r = await client.get("/api/admin/analytics", headers=admin["headers"], params={"group": group})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["totals"]["orders"] >= 1 and d["rows"]
    if group == "city":
        assert any(row["key"] == "Douala" for row in d["rows"])


async def test_commission_increase_needs_notice(client, admin, supplier, category):
    r = await client.put(f"/api/admin/finance/commission/categories/{category['id']}", headers=admin["headers"],
                         json={"rate": 49})
    assert r.status_code == 400
    soon = (datetime.now(timezone.utc).date() + timedelta(days=10)).isoformat()
    assert (await client.post("/api/admin/finance/commission/schedule", headers=admin["headers"],
                              json={"categories": {category["id"]: 7}, "effective_date": soon})).status_code == 400
    later = (datetime.now(timezone.utc).date() + timedelta(days=31)).isoformat()
    r = await client.post("/api/admin/finance/commission/schedule", headers=admin["headers"],
                          json={"categories": {category["id"]: 7}, "effective_date": later, "note": "Test"})
    assert r.status_code == 201, r.text
    try:
        grid = (await client.get("/api/commission/grid")).json()
        assert grid["upcoming"]["effective_date"] == later
        async with get_sessionmaker()() as s:
            n = (await s.execute(select(Notification).where(Notification.user_id == uuid.UUID(supplier["id"]),
                                                            Notification.title == "Évolution de la commission"))).first()
            assert n is not None
            # Le jour venu, la tâche quotidienne applique la grille
            row = await s.get(PlatformSetting, "commission_schedule")
            row.value = {**row.value, "effective_date": datetime.now(timezone.utc).date().isoformat()}
            await s.commit()
        from routers.finance import apply_commission_schedule
        async with get_sessionmaker()() as s:
            assert await apply_commission_schedule(s) == 1
        async with get_sessionmaker()() as s:
            assert (await s.get(Category, uuid.UUID(category["id"]))).commission_rate == Decimal("7")
            assert await s.get(PlatformSetting, "commission_schedule") is None
    finally:
        async with get_sessionmaker()() as s:
            row = await s.get(PlatformSetting, "commission_schedule")
            if row is not None:
                await s.delete(row)
                await s.commit()


async def test_sourcing_call_and_recommendation(client, admin, buyer, supplier):
    r = await client.post("/api/rfq/lots", headers=buyer["headers"], json={
        "title": "Sourcing ciment", "delivery_location": "Yaoundé", "mode": "accompanied",
        "lots": [{"title": "Ciment CEM II", "quantity": 200}]})
    assert r.status_code in (200, 201), r.text
    rid = r.json()["id"]
    call = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    r = await client.put(f"/api/admin/sourcing/{rid}", headers=admin["headers"], json={
        "assign_to_me": True, "call_at": call, "recommendation": "Retenir le lot 1 chez le fournisseur B.",
        "invite": [supplier["id"]]})
    assert r.status_code == 200, r.text
    d = (await client.get(f"/api/rfq/{rid}/details", headers=buyer["headers"])).json()
    assert d["sourcing_call_at"] and d["sourcing_recommendation"] is None
    assert "sourcing_recommendation" not in (await client.get(f"/api/rfq/{rid}/details",
                                                              headers=supplier["headers"])).json()
    await client.put(f"/api/admin/sourcing/{rid}", headers=admin["headers"], json={"publish_recommendation": True})
    d = (await client.get(f"/api/rfq/{rid}/details", headers=buyer["headers"])).json()
    assert d["sourcing_recommendation"].startswith("Retenir") and d["sourcing_status"] == "quotes_ready"


async def test_three_way_dispute_thread(client, admin, buyer, supplier, product, make_order, make_user):
    o = await make_order(buyer, product)
    async with get_sessionmaker()() as s:
        ta = TradeAssurance(order_id=uuid.UUID(o["id"]), buyer_id=uuid.UUID(buyer["id"]),
                            supplier_id=uuid.UUID(supplier["id"]), amount=Decimal("17000"), status="disputed",
                            hold_until=datetime.now(timezone.utc) + timedelta(days=14))
        s.add(ta)
        await s.flush()
        d = Dispute(ta_id=ta.id, order_id=ta.order_id, buyer_id=ta.buyer_id, supplier_id=ta.supplier_id,
                    reason="Marchandise non conforme", description="Tubes rouillés")
        s.add(d)
        await s.commit()
        did = str(d.id)
    r = await client.post(f"/api/disputes/{did}/messages", headers=buyer["headers"], json={"content": "Photos jointes."})
    assert r.status_code == 201
    r = await client.post(f"/api/disputes/{did}/messages", headers=supplier["headers"],
                          json={"content": "Je propose un remplacement."})
    await client.post(f"/api/disputes/{did}/messages", headers=admin["headers"], json={"content": "Accord ?"})
    thread = (await client.get(f"/api/disputes/by-order/{o['id']}", headers=buyer["headers"])).json()
    assert [m["role"] for m in thread["messages"]] == ["buyer", "supplier", "admin"]
    stranger = await make_user("buyer")
    assert (await client.get(f"/api/disputes/{did}", headers=stranger["headers"])).status_code == 404
