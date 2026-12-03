"""Script de migration Mongo → Postgres, sur des exports JSON simulés."""
import json
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select

import scripts.migrate_mongo_to_pg as mig
from db.models import CartItem, Favorite, Message, Order, OrderItem, Product, RFQ, User
from db.session import get_sessionmaker

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def export(tmp_path, db_ready, monkeypatch):
    async def _noop():
        pass
    monkeypatch.setattr(mig, "dispose_engine", _noop)   # le pool reste partagé avec les autres tests
    monkeypatch.setattr(mig, "R", mig.Report())
    t = uuid.uuid4().hex[:8]
    ids = {k: str(uuid.uuid4()) for k in ("buyer", "sup", "p1", "o1", "rfq")}
    data = {
        "users": [
            {"_id": "1", "id": ids["buyer"], "email": f"Buyer-{t}@Example.com", "full_name": "A", "user_type": "buyer",
             "account_status": "active", "favorites": [ids["p1"], "missing"], "token_invalidated_at": 1735689600},
            {"_id": "2", "id": ids["sup"], "email": f"sup-{t}@example.com", "full_name": "", "user_type": "supplier",
             "account_status": "pending"},
            {"_id": "3", "email": f"BUYER-{t}@example.com", "full_name": "Doublon"},
            {"_id": f"legacy-{t}", "email": f"legacy-{t}@example.com", "full_name": "L", "user_type": "admin"},
        ],
        "products": [{"id": ids["p1"], "supplier_id": ids["sup"], "name": "Tôle", "price": "1500",
                      "min_order_quantity": 0, "rating": 9, "images": [f"/uploads/products/i-{t}.png"]},
                     {"id": str(uuid.uuid4()), "supplier_id": "ghost", "name": "Orphelin", "price": 1}],
        "carts": [{"user_id": ids["buyer"], "items": [{"product_id": ids["p1"], "quantity": 2},
                                                      {"product_id": ids["p1"], "quantity": 1}]}],
        "rfqs": [{"id": ids["rfq"], "rfq_number": f"RFQ-{t}", "buyer_id": ids["buyer"], "rfq_type": "private",
                  "product_name": "Tôle", "quantity": 0}],
        "orders": [{"id": ids["o1"], "order_number": f"AS-{t}", "buyer_id": ids["buyer"], "supplier_id": ids["sup"],
                    "product_id": ids["p1"], "product_name": "Tôle", "quantity": 4, "unit_price": 25,
                    "delivery_fee": 999999, "source": "rfq"}],
        "messages": [{"sender_id": ids["buyer"], "receiver_id": ids["sup"], "content": "[bloqué]", "is_system_warning": True}],
        "otp_codes": [{"user_id": ids["buyer"], "code": "123456"}],
    }
    exp, legacy = tmp_path / "export", tmp_path / "legacy"
    exp.mkdir()
    for k, v in data.items():
        (exp / f"{k}.json").write_text(json.dumps(v), encoding="utf-8")
    (legacy / "uploads" / "products").mkdir(parents=True)
    (legacy / "uploads" / "products" / f"i-{t}.png").write_bytes(PNG)
    return dict(ids=ids, tag=t, args=["--json-dir", str(exp), "--legacy-dir", str(legacy)])


async def _count(model):
    async with get_sessionmaker()() as s:
        return await s.scalar(select(func.count()).select_from(model))


async def test_dry_run_writes_nothing(export):
    before = await _count(User)
    await mig.main(export["args"] + ["--dry-run"])
    assert await _count(User) == before


async def test_migration_transforms_and_is_idempotent(export, monkeypatch):
    ids, t = export["ids"], export["tag"]
    r = await mig.main(export["args"])
    assert r.inserted["users"] == 3 and r.inserted["products"] == 1, (r.inserted["users"], dict(r.skipped["users"]), dict(r.fixed["users"]), r.existing["users"])

    async with get_sessionmaker()() as s:
        b = await s.get(User, uuid.UUID(ids["buyer"]))
        assert b.email == f"buyer-{t}@example.com" and b.token_invalidated_at.year == 2025
        sp = await s.get(User, uuid.UUID(ids["sup"]))
        assert sp.account_status == "pending_review" and sp.full_name == f"sup-{t}"
        legacy = await s.scalar(select(User).where(User.email == f"legacy-{t}@example.com"))
        assert legacy.id == uuid.uuid5(mig.NS, f"users:legacy-{t}") and legacy.admin_role == "superadmin"
        p = await s.get(Product, uuid.UUID(ids["p1"]))
        assert p.min_order_quantity == 1 and p.rating == 5
        assert p.images == [f"/uploads/products/{ids['sup']}/i-{t}.png"]
        assert (await s.scalar(select(func.count()).select_from(Favorite).where(Favorite.user_id == b.id))) == 1
        cart = (await s.scalars(select(CartItem).where(CartItem.user_id == b.id))).all()
        assert [c.quantity for c in cart] == [3]
        rfq = await s.get(RFQ, uuid.UUID(ids["rfq"]))
        assert rfq.rfq_type == "public" and rfq.title == "Tôle" and rfq.quantity == 1
        o = await s.get(Order, uuid.UUID(ids["o1"]))
        items = (await s.scalars(select(OrderItem).where(OrderItem.order_id == o.id))).all()
        assert len(items) == 1 and o.delivery_fee == 500000 and o.total == Decimal(100) + 500000
        assert o.payment_method == "rfq"
        warn = await s.scalar(select(Message).where(Message.receiver_id == b.id, Message.is_system.is_(True)))
        assert warn is not None and warn.sender_id is None

    monkeypatch.setattr(mig, "R", mig.Report())
    r2 = await mig.main(export["args"])
    assert sum(r2.inserted.values()) == 0
