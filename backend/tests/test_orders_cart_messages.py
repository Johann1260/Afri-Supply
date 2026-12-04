import uuid

import pytest

from sqlalchemy import select

from db.models import Order, PaymentTransaction, Product
from db.session import get_sessionmaker


class TestCart:
    async def test_add_merge_update_remove(self, client, buyer, product):
        h = buyer["headers"]
        assert (await client.post("/api/cart/items", headers=h, json={"product_id": product["id"], "quantity": 2})).status_code == 200
        assert (await client.post("/api/cart/items", headers=h, json={"product_id": product["id"], "quantity": 1})).status_code == 200
        r = await client.get("/api/cart", headers=h)
        items = r.json()["items"]
        assert len(items) == 1 and items[0]["quantity"] == 3
        assert (await client.put(f"/api/cart/items/{product['id']}", headers=h, params={"quantity": 5})).status_code == 200
        assert (await client.delete(f"/api/cart/items/{product['id']}", headers=h)).status_code == 200
        assert (await client.get("/api/cart", headers=h)).json()["items"] == []

    async def test_supplier_cannot_buy(self, client, supplier, product):
        r = await client.post("/api/cart/items", headers=supplier["headers"], json={"product_id": product["id"], "quantity": 1})
        assert r.status_code in (400, 403)


class TestMobileMoneyCheckout:
    @pytest.fixture(autouse=True)
    def _supplier(self, supplier):
        self.supplier = supplier

    async def _checkout(self, client, buyer, product, qty=3):
        h = buyer["headers"]
        await client.put("/api/delivery/rates/me", headers=self.supplier["headers"],
                         json={"rates": [{"city": "*", "fee": 0}]})
        await client.post("/api/cart/items", headers=h, json={"product_id": product["id"], "quantity": qty})
        r = await client.post("/api/checkout/mobile-money", headers=h,
                              json={"phone_number": "+237690000000", "network": "MTN", "shipping_city": "Douala"})
        assert r.status_code == 200, r.text
        return r.json()["transaction_id"]

    async def test_unknown_network_rejected(self, client, buyer, product):
        await client.post("/api/cart/items", headers=buyer["headers"], json={"product_id": product["id"], "quantity": 1})
        r = await client.post("/api/checkout/mobile-money", headers=buyer["headers"],
                              json={"phone_number": "+237690000000", "network": "Wave"})
        assert r.status_code in (400, 422)

    async def test_buyer_cannot_confirm_own_payment(self, client, buyer, product):
        tx = await self._checkout(client, buyer, product)
        r = await client.post(f"/api/checkout/mobile-money/{tx}/confirm", headers=buyer["headers"])
        assert r.status_code == 403

    async def test_admin_confirm_creates_orders_and_decrements_stock(self, client, buyer, admin, product):
        tx = await self._checkout(client, buyer, product, qty=3)
        r = await client.post(f"/api/checkout/mobile-money/{tx}/confirm", headers=admin["headers"])
        assert r.status_code == 200, r.text
        async with get_sessionmaker()() as s:
            t = await s.get(PaymentTransaction, uuid.UUID(tx))
            assert t.status == "completed" and str(t.confirmed_by) == admin["id"]
            orders = (await s.scalars(select(Order).where(Order.payment_transaction_id == t.id))).all()
            assert len(orders) == 1 and orders[0].payment_status == "paid"
            assert (await s.get(Product, uuid.UUID(product["id"]))).stock_quantity == product["stock_quantity"] - 3
        # idempotent : une 2e confirmation ne recrée ni commande ni décrément
        r = await client.post(f"/api/checkout/mobile-money/{tx}/confirm", headers=admin["headers"])
        assert r.status_code == 200
        async with get_sessionmaker()() as s:
            assert (await s.get(Product, uuid.UUID(product["id"]))).stock_quantity == product["stock_quantity"] - 3
        assert (await client.get("/api/cart", headers=buyer["headers"])).json()["items"] == []


class TestOrders:
    async def test_list_and_limit_cap(self, client, buyer, product, make_order):
        await make_order(buyer, product)
        r = await client.get("/api/orders", headers=buyer["headers"])
        assert r.status_code == 200 and len(r.json()) == 1
        assert (await client.get("/api/orders", headers=buyer["headers"], params={"limit": 101})).status_code == 422

    async def test_other_user_cannot_read_order(self, client, make_user, buyer, product, make_order):
        order = await make_order(buyer, product)
        other = await make_user("buyer")
        assert (await client.get(f"/api/orders/{order['id']}", headers=other["headers"])).status_code in (403, 404)

    async def test_status_transitions(self, client, buyer, supplier, product, make_order):
        order = await make_order(buyer, product)
        oid = order["id"]
        assert (await client.post(f"/api/orders/{oid}/accept", headers=buyer["headers"])).status_code == 403
        r = await client.post(f"/api/orders/{oid}/ship", headers=supplier["headers"], json={"carrier": "Test"})
        assert r.status_code == 400  # pending → shipped interdit
        r = await client.put(f"/api/orders/{oid}/status", headers=supplier["headers"], params={"status": "confirmed"})
        assert r.status_code == 400  # l'ancienne route ne sert plus aux étapes guidées
        assert (await client.post(f"/api/orders/{oid}/accept", headers=supplier["headers"])).status_code == 200
        r = await client.get(f"/api/orders/{oid}/tracking", headers=buyer["headers"])
        assert r.status_code == 200 and len(r.json()) >= 1

    async def test_delivery_fee_updates_total(self, client, buyer, supplier, product, make_order):
        # Commande non payée (issue d'un devis) : le fournisseur peut encore fixer la livraison
        order = await make_order(buyer, product, quantity=2, status="confirmed", payment_status="pending")
        r = await client.put(f"/api/orders/{order['id']}/delivery-fee", headers=supplier["headers"], json={"delivery_fee": 2000})
        assert r.status_code == 200, r.text
        async with get_sessionmaker()() as s:
            o = await s.get(Order, uuid.UUID(order["id"]))
            assert o.total == o.subtotal + 2000
        r = await client.put(f"/api/orders/{order['id']}/delivery-fee", headers=supplier["headers"], json={"delivery_fee": 600000})
        assert r.status_code == 422

    async def test_invoice_pdf(self, client, buyer, product, make_order):
        order = await make_order(buyer, product)
        r = await client.get(f"/api/orders/{order['id']}/invoice", headers=buyer["headers"])
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"

    async def test_invoice_list_filters_and_csv(self, client, buyer, make_user, make_product, category, make_order):
        """B7.5–B7.7 : liste filtrable par période, identité fiscale du vendeur, HT/TVA, export CSV."""
        from datetime import datetime, timedelta, timezone
        seller = await make_user("supplier", nui="M012345678901A", rc_number="RC/DLA/2024/B/123", vat_registered=True)
        prod = await make_product(seller, category, price=11925)
        recent = await make_order(buyer, prod, quantity=1)
        old = await make_order(buyer, prod, quantity=1, created_at=datetime.now(timezone.utc) - timedelta(days=400))
        await make_order(buyer, prod, quantity=1, payment_status="pending")       # pas de facture

        r = await client.get("/api/orders/invoices", headers=buyer["headers"])
        assert r.status_code == 200
        mine = {o["id"]: o for o in r.json()}
        assert set(mine) == {recent["id"], old["id"]}
        inv = mine[recent["id"]]
        assert inv["seller_nui"] == "M012345678901A" and inv["seller_rccm"] == "RC/DLA/2024/B/123"
        assert inv["direction"] == "purchase"
        assert inv["total_ht"] == 10000 and inv["total_vat"] == 1925          # 11 925 TTC à 19,25 %

        since = (datetime.now(timezone.utc) - timedelta(days=30)).date().isoformat()
        r = await client.get("/api/orders/invoices", headers=buyer["headers"], params={"date_from": since})
        assert [o["id"] for o in r.json()] == [recent["id"]]
        assert (await client.get("/api/orders/invoices", headers=buyer["headers"],
                                 params={"date_from": "pas-une-date"})).status_code == 400

        r = await client.get("/api/orders/invoices", headers=buyer["headers"], params={"date_from": since, "format": "csv"})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        lines = r.content.decode("utf-8-sig").strip().splitlines()
        assert lines[0].startswith("Facture;Date;Sens;Vendeur;NIU vendeur") and len(lines) == 2
        assert recent["order_number"] in lines[1] and "M012345678901A" in lines[1] and ";10000;1925;11925;" in lines[1]

        # le vendeur voit la même facture comme une vente ; un tiers ne voit rien
        r = await client.get("/api/orders/invoices", headers=seller["headers"], params={"role": "supplier"})
        assert {o["direction"] for o in r.json()} == {"sale"} and len(r.json()) == 2
        other = await make_user("buyer")
        assert (await client.get("/api/orders/invoices", headers=other["headers"])).json() == []


class TestMessaging:
    async def test_blocked_without_paid_order(self, client, buyer, supplier):
        r = await client.post("/api/messages", headers=buyer["headers"], json={"receiver_id": supplier["id"], "content": "Bonjour"})
        assert r.status_code == 403

    async def test_presale_question_about_supplier_product(self, client, buyer, supplier, product):
        r = await client.post("/api/messages", headers=buyer["headers"], json={
            "receiver_id": supplier["id"], "content": "Frais de livraison vers Douala ?", "product_id": product["id"]})
        assert r.status_code == 200, r.text
        # le fournisseur peut répondre sans commande payée
        r = await client.post("/api/messages", headers=supplier["headers"],
                              json={"receiver_id": buyer["id"], "content": "2000 FCFA par palette"})
        assert r.status_code == 200, r.text

    async def test_presale_question_refused_for_other_supplier_product(self, client, buyer, make_user, product):
        other = await make_user("supplier")
        r = await client.post("/api/messages", headers=buyer["headers"], json={
            "receiver_id": other["id"], "content": "Bonjour", "product_id": product["id"]})
        assert r.status_code == 403

    async def test_supplier_cannot_cold_message_buyer(self, client, buyer, supplier, product):
        r = await client.post("/api/messages", headers=supplier["headers"], json={
            "receiver_id": buyer["id"], "content": "Promo", "product_id": product["id"]})
        assert r.status_code == 403

    async def test_allowed_after_paid_order(self, client, buyer, supplier, product, make_order):
        await make_order(buyer, product)
        r = await client.post("/api/messages", headers=buyer["headers"],
                              json={"receiver_id": supplier["id"], "content": "Bonjour, livraison quand ?"})
        assert r.status_code == 200, r.text
        r = await client.get(f"/api/messages/{buyer['id']}", headers=supplier["headers"])
        assert r.status_code == 200 and any(m["content"].startswith("Bonjour") for m in r.json()["messages"])

    async def test_read_receipt_and_single_notification(self, client, buyer, supplier, product, make_order):
        """Le destinataire est notifié une fois (pas à chaque message) ; ouvrir le fil vaut lecture."""
        await make_order(buyer, product)
        for txt in ("Bonjour", "Vous êtes là ?"):
            r = await client.post("/api/messages", headers=buyer["headers"],
                                  json={"receiver_id": supplier["id"], "content": txt})
            assert r.status_code == 200 and r.json()["is_read"] is False
        notifs = (await client.get("/api/notifications", headers=supplier["headers"])).json()
        notifs = notifs["items"]
        msg_notifs = [n for n in notifs if n["type"] == "message"]
        assert len(msg_notifs) == 1 and msg_notifs[0]["related_id"] == buyer["id"]
        # le fournisseur ouvre la conversation : l'acheteur voit « Lu »
        await client.get(f"/api/messages/{buyer['id']}", headers=supplier["headers"])
        mine = (await client.get(f"/api/messages/{supplier['id']}", headers=buyer["headers"])).json()["messages"]
        assert [m["is_read"] for m in mine] == [True, True]

    async def test_latest_messages_returned_first_page(self, client, buyer, supplier, product, make_order):
        await make_order(buyer, product)
        for i in range(55):
            await client.post("/api/messages", headers=buyer["headers"],
                              json={"receiver_id": supplier["id"], "content": f"m{i}"})
        msgs = (await client.get(f"/api/messages/{supplier['id']}", headers=buyer["headers"])).json()["messages"]
        assert msgs[-1]["content"] == "m54" and msgs[0]["content"] == "m5"   # les 50 plus récents, dans l'ordre

    async def test_contact_details_blocked(self, client, buyer, supplier, product, make_order):
        await make_order(buyer, product)
        r = await client.post("/api/messages", headers=buyer["headers"],
                              json={"receiver_id": supplier["id"], "content": "appelez moi sur whatsapp +237 690 11 22 33"})
        assert r.status_code == 200
        assert r.json().get("is_system_warning") is True
        r = await client.get(f"/api/messages/{buyer['id']}", headers=supplier["headers"])
        assert not any("690" in m["content"] for m in r.json()["messages"])
