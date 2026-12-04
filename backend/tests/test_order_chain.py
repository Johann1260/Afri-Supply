"""Chaîne de commande : acceptation fournisseur, séquestre jusqu'à la livraison, annulation remboursée."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import update

from sqlalchemy import select

from db.models import Order, PaymentTransaction, Product, Refund, TradeAssurance
from db.session import get_sessionmaker
from routers.payments import release_expired


FEE = 3000  # livraison Douala du fournisseur de test


async def _rates(client, supplier, rates=None):
    rates = rates or [{"city": "Douala", "fee": FEE, "lead_days": 2}]
    r = await client.put("/api/delivery/rates/me", headers=supplier["headers"], json={"rates": rates})
    assert r.status_code == 200, r.text


async def _paid_order(client, buyer, admin, product, qty, supplier=None, city="Douala"):
    h = buyer["headers"]
    await _rates(client, supplier)
    await client.post("/api/cart/items", headers=h, json={"product_id": product["id"], "quantity": qty})
    r = await client.post("/api/checkout/mobile-money", headers=h,
                          json={"phone_number": "+237690000000", "network": "MTN", "shipping_city": city})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/checkout/mobile-money/{r.json()['transaction_id']}/confirm", headers=admin["headers"])
    assert r.status_code == 200, r.text
    orders = (await client.get("/api/orders", headers=h)).json()
    return orders[0]


async def _ta(order_id):
    async with get_sessionmaker()() as s:
        from sqlalchemy import select
        return await s.scalar(select(TradeAssurance).where(TradeAssurance.order_id == uuid.UUID(order_id)))


class TestOrderChain:
    async def test_paid_order_waits_for_supplier_and_is_protected(self, client, buyer, admin, supplier, product):
        o = await _paid_order(client, buyer, admin, product, 3, supplier)
        assert o["status"] == "pending" and o["payment_status"] == "paid"
        ta = await _ta(o["id"])
        assert ta is not None and ta.status == "held"

    async def test_escrow_not_released_before_delivery(self, client, buyer, admin, supplier, product):
        o = await _paid_order(client, buyer, admin, product, 3, supplier)
        async with get_sessionmaker()() as s:   # délai « dépassé » mais rien n'est livré
            await s.execute(update(TradeAssurance).where(TradeAssurance.order_id == uuid.UUID(o["id"]))
                            .values(hold_until=datetime.now(timezone.utc) - timedelta(days=1)))
            await s.commit()
            await release_expired(s)
        assert (await _ta(o["id"])).status == "held"

    async def test_escrow_window_starts_at_delivery(self, client, buyer, admin, supplier, product):
        o = await _paid_order(client, buyer, admin, product, 3, supplier)
        h = supplier["headers"]
        assert (await client.post(f"/api/orders/{o['id']}/accept", headers=h)).status_code == 200
        r = await client.post(f"/api/orders/{o['id']}/ship", headers=h, json={"carrier": "Transporteur test"})
        assert r.status_code == 200, r.text
        async with get_sessionmaker()() as s:
            code = (await s.get(Order, uuid.UUID(o["id"]))).delivery_code
        bad = "000000" if code != "000000" else "111111"
        assert (await client.post(f"/api/orders/{o['id']}/deliver", headers=h, json={"code": bad})).status_code == 400
        r = await client.post(f"/api/orders/{o['id']}/deliver", headers=h, json={"code": code})
        assert r.status_code == 200, r.text
        ta = await _ta(o["id"])
        assert ta.hold_until > datetime.now(timezone.utc) + timedelta(days=1)
        async with get_sessionmaker()() as s:
            await s.execute(update(TradeAssurance).where(TradeAssurance.id == ta.id)
                            .values(hold_until=datetime.now(timezone.utc) - timedelta(minutes=1)))
            await s.commit()
            await release_expired(s)
        assert (await _ta(o["id"])).status == "released"

    async def test_supplier_cancel_refunds_and_restocks(self, client, buyer, admin, supplier, product):
        o = await _paid_order(client, buyer, admin, product, 4, supplier)
        r = await client.post(f"/api/orders/{o['id']}/cancel", headers=supplier["headers"], json={"reason": "Rupture de stock"})
        assert r.status_code == 200, r.text
        async with get_sessionmaker()() as s:
            order = await s.get(Order, uuid.UUID(o["id"]))
            assert order.payment_status == "refunded" and order.ta_status == "refunded"
            assert (await s.get(Product, uuid.UUID(product["id"]))).stock_quantity == product["stock_quantity"]
            refund = await s.scalar(select(Refund).where(Refund.order_id == order.id))
            assert refund.status == "pending" and refund.amount == order.total  # marchandise + livraison
        assert (await _ta(o["id"])).status == "refunded"


class TestCartLimits:
    async def test_update_below_moq_or_above_stock_refused(self, client, buyer, make_product, supplier, category):
        p = await make_product(supplier, category, min_order_quantity=5, stock_quantity=20)
        h = buyer["headers"]
        assert (await client.post("/api/cart/items", headers=h, json={"product_id": p["id"], "quantity": 5})).status_code == 200
        assert (await client.put(f"/api/cart/items/{p['id']}", headers=h, params={"quantity": 2})).status_code == 400
        assert (await client.put(f"/api/cart/items/{p['id']}", headers=h, params={"quantity": 21})).status_code == 400
        assert (await client.post("/api/cart/items", headers=h, json={"product_id": p["id"], "quantity": 16})).status_code == 400


class TestDeliveryPricedBeforePayment:
    async def test_quote_and_payment_include_delivery(self, client, buyer, admin, supplier, product):
        o = await _paid_order(client, buyer, admin, product, 3, supplier)
        price = Decimal(str(product["price"]))
        assert o["delivery_fee"] == FEE and o["total"] == float(price * 3 + FEE)
        ta = await _ta(o["id"])
        assert ta.amount == price * 3 + FEE  # le séquestre couvre aussi la livraison
        async with get_sessionmaker()() as s:
            order = await s.get(Order, uuid.UUID(o["id"]))
            tx = await s.get(PaymentTransaction, order.payment_transaction_id)
            assert tx.amount_xaf == price * 3 + FEE

    async def test_quote_matches_city_without_accents_and_falls_back(self, client, buyer, supplier, product):
        await _rates(client, supplier, [{"city": "Yaoundé", "fee": 5000}, {"city": "*", "fee": 9000}])
        await client.post("/api/cart/items", headers=buyer["headers"], json={"product_id": product["id"], "quantity": 2})
        q = (await client.get("/api/checkout/quote", headers=buyer["headers"], params={"city": "yaounde"})).json()
        assert q["delivery_total"] == 5000 and q["deliverable"]
        q = (await client.get("/api/checkout/quote", headers=buyer["headers"], params={"city": "Kribi"})).json()
        assert q["delivery_total"] == 9000

    async def test_payment_refused_without_rate_for_city(self, client, buyer, supplier, product):
        await _rates(client, supplier)  # Douala seulement
        h = buyer["headers"]
        await client.post("/api/cart/items", headers=h, json={"product_id": product["id"], "quantity": 2})
        q = (await client.get("/api/checkout/quote", headers=h, params={"city": "Garoua"})).json()
        assert not q["deliverable"] and q["undeliverable"] == [product["name"]]
        r = await client.post("/api/checkout/mobile-money", headers=h,
                              json={"phone_number": "+237690000000", "network": "MTN", "shipping_city": "Garoua"})
        assert r.status_code == 409
        r = await client.post("/api/checkout/mobile-money", headers=h,
                              json={"phone_number": "+237690000000", "network": "MTN"})
        assert r.status_code == 400  # ville obligatoire

    async def test_supplier_cannot_change_fee_of_paid_order(self, client, buyer, admin, supplier, product):
        o = await _paid_order(client, buyer, admin, product, 3, supplier)
        await client.put(f"/api/orders/{o['id']}/status", headers=supplier["headers"], params={"status": "confirmed"})
        r = await client.put(f"/api/orders/{o['id']}/delivery-fee", headers=supplier["headers"], json={"delivery_fee": 1})
        assert r.status_code == 409

    async def test_only_suppliers_edit_rates_and_duplicates_refused(self, client, buyer, supplier):
        r = await client.put("/api/delivery/rates/me", headers=buyer["headers"], json={"rates": []})
        assert r.status_code == 403
        r = await client.put("/api/delivery/rates/me", headers=supplier["headers"],
                             json={"rates": [{"city": "Douala", "fee": 1}, {"city": "douala ", "fee": 2}]})
        assert r.status_code == 422
        pub = await client.get(f"/api/delivery/rates/{supplier['id']}")
        assert pub.status_code == 200


class TestStockShortfall:
    async def test_checkout_refused_when_cart_exceeds_stock(self, client, buyer, supplier, make_product, category):
        p = await make_product(supplier, category, stock_quantity=10)
        await _rates(client, supplier)
        h = buyer["headers"]
        await client.post("/api/cart/items", headers=h, json={"product_id": p["id"], "quantity": 8})
        async with get_sessionmaker()() as s:  # stock vendu ailleurs entre-temps
            await s.execute(update(Product).where(Product.id == uuid.UUID(p["id"])).values(stock_quantity=5))
            await s.commit()
        r = await client.post("/api/checkout/mobile-money", headers=h,
                              json={"phone_number": "+237690000000", "network": "MTN", "shipping_city": "Douala"})
        assert r.status_code == 409

    async def test_shortfall_after_payment_records_refund_with_delivery(self, client, buyer, admin, supplier,
                                                                        make_product, category):
        p = await make_product(supplier, category, stock_quantity=10)
        await _rates(client, supplier)
        h = buyer["headers"]
        await client.post("/api/cart/items", headers=h, json={"product_id": p["id"], "quantity": 8})
        r = await client.post("/api/checkout/mobile-money", headers=h,
                              json={"phone_number": "+237690000000", "network": "MTN", "shipping_city": "Douala"})
        tx_id = r.json()["transaction_id"]
        async with get_sessionmaker()() as s:  # rupture entre le paiement et sa confirmation
            await s.execute(update(Product).where(Product.id == uuid.UUID(p["id"])).values(stock_quantity=2))
            await s.commit()
        r = await client.post(f"/api/checkout/mobile-money/{tx_id}/confirm", headers=admin["headers"])
        assert r.status_code == 200 and r.json()["order_ids"] == []
        async with get_sessionmaker()() as s:
            refund = await s.scalar(select(Refund).where(Refund.payment_transaction_id == uuid.UUID(tx_id)))
            assert refund.reason == "stock_shortfall" and refund.status == "pending"
            assert refund.amount == Decimal(str(p["price"])) * 8 + FEE
        # L'admin solde le remboursement avec la référence de l'opération
        pending = (await client.get("/api/admin/refunds", headers=admin["headers"])).json()
        assert any(x["id"] == str(refund.id) for x in pending)
        r = await client.post(f"/api/admin/refunds/{refund.id}/complete", headers=admin["headers"],
                              json={"reference": "MP-TEST-001"})
        assert r.status_code == 200 and r.json()["status"] == "completed"
        r = await client.post(f"/api/admin/refunds/{refund.id}/complete", headers=admin["headers"],
                              json={"reference": "MP-TEST-001"})
        assert r.status_code == 400
