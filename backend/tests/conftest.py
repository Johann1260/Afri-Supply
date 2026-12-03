"""Fixtures communes : API FastAPI en mémoire (httpx ASGITransport) sur une base Postgres de test.

La base est donnée par TEST_DATABASE_URL (sinon DATABASE_URL), au format
`postgresql+asyncpg://user:pass@host:port/db`, déjà migrée (`alembic upgrade head`).
Elle doit être dédiée aux tests : les fixtures y créent des lignes uniques (uuid) sans
les supprimer. Sans base joignable, les tests qui en ont besoin sont ignorés ; les tests
purs (détection de contournement, en-têtes, jetons) tournent quand même.

Redis est volontairement injoignable : l'API doit fonctionner sans (repli documenté).
"""
import os
import sys
import tempfile
import uuid
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
# Les fichiers envoyés pendant les tests (repli local du stockage : uploads/, private_uploads/)
# atterrissent dans un dossier jetable, pas dans backend/.
os.chdir(tempfile.mkdtemp(prefix="afrisupply-tests-"))

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-testing-only-64chars-minimum-required-here!!")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/0")
os.environ.update({"ENVIRONMENT": "testing", "STRIPE_API_KEY": "", "RESEND_API_KEY": "",
                   "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": "",
                   "FRONTEND_URL": "http://localhost:3000"})

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import main  # noqa: E402
from db.models import Category, Order, OrderItem, Product, User  # noqa: E402
from db.session import get_sessionmaker  # noqa: E402
from services.auth_service import create_access_token, hash_password  # noqa: E402
from services.bypass_service import generate_anonymous_id  # noqa: E402

PASSWORD = "Test1234!"
PASSWORD_HASH = hash_password(PASSWORD)

# Les limites de débit (slowapi, une instance par router) faussent une suite qui enchaîne
# les inscriptions et connexions depuis la même « IP ».
for _mod in ("routers.auth", "routers.messages", "routers.otp", "routers.products"):
    getattr(__import__(_mod, fromlist=["limiter"]), "limiter").enabled = False
main.limiter.enabled = False
__import__("routers.payments", fromlist=["_limiter"])._limiter.enabled = False

_db_state: dict = {}


@pytest.fixture
async def db_ready():
    """Ignore le test si aucune base Postgres migrée n'est joignable."""
    if "ok" not in _db_state:
        if not os.environ["DATABASE_URL"]:
            _db_state.update(ok=False, why="TEST_DATABASE_URL non définie")
        else:
            try:
                async with get_sessionmaker()() as s:
                    await s.execute(text("select version_num from alembic_version"))
                _db_state["ok"] = True
            except Exception as e:  # base absente, non migrée, injoignable…
                _db_state.update(ok=False, why=f"base de test indisponible : {e.__class__.__name__}")
    if not _db_state["ok"]:
        pytest.skip(_db_state["why"])


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as c:
        yield c


def headers_for(user: dict) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user['id'])}"}


@pytest.fixture
def make_user(db_ready):
    """Fabrique : `await make_user("supplier", account_status="pending_review", ...)` → dict
    {id, email, password, headers, ...}. Mot de passe : PASSWORD."""
    async def _make(user_type="buyer", **fields):
        uid = uuid.uuid4()
        values = dict(
            id=uid, email=f"{user_type}-{uid.hex[:12]}@example.com", password_hash=PASSWORD_HASH,
            full_name=f"Test {user_type}", company_name="Test SARL" if user_type == "supplier" else None,
            phone="+237600000000", country="Cameroun", city="Douala", user_type=user_type,
            admin_role="superadmin" if user_type == "admin" else None, account_status="active",
            email_verified=True, anonymous_id=generate_anonymous_id(str(uid)),
        )
        values.update(fields)
        async with get_sessionmaker()() as s:
            s.add(User(**values))
            await s.commit()
        user = {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in values.items()}
        user.update(password=PASSWORD, headers=headers_for(user))
        return user
    return _make


@pytest.fixture
async def buyer(make_user):
    return await make_user("buyer")


@pytest.fixture
async def supplier(make_user):
    return await make_user("supplier")


@pytest.fixture
async def admin(make_user):
    return await make_user("admin")


@pytest.fixture
async def category(db_ready):
    cid = uuid.uuid4()
    async with get_sessionmaker()() as s:
        s.add(Category(id=cid, name=f"Métallurgie {cid.hex[:8]}", name_en="Metallurgy", icon="Gear"))
        await s.commit()
    return {"id": str(cid)}


@pytest.fixture
def make_product(db_ready):
    async def _make(supplier, category=None, **fields):
        pid = uuid.uuid4()
        values = dict(id=pid, supplier_id=uuid.UUID(supplier["id"]),
                      category_id=uuid.UUID(category["id"]) if category else None,
                      name="Tube acier 40x40", description="Tube acier carré", price=Decimal("8500"),
                      unit="ml", min_order_quantity=1, stock_quantity=100,
                      specifications={"Matière": "S235"}, is_available=True, is_approved=True)
        values.update(fields)
        async with get_sessionmaker()() as s:
            s.add(Product(**values))
            await s.commit()
        return {"id": str(pid), "name": values["name"], "price": values["price"],
                "stock_quantity": values["stock_quantity"], "supplier_id": supplier["id"]}
    return _make


@pytest.fixture
async def product(make_product, supplier, category):
    return await make_product(supplier, category)


@pytest.fixture
def make_order(db_ready):
    """Commande payée entre buyer et le fournisseur du produit (débloque la messagerie, les avis…)."""
    async def _make(buyer, product, quantity=2, **fields):
        oid = uuid.uuid4()
        price = Decimal(str(product["price"]))
        values = dict(id=oid, order_number=f"AS-TEST-{oid.hex[:10].upper()}", buyer_id=uuid.UUID(buyer["id"]),
                      supplier_id=uuid.UUID(product["supplier_id"]), payment_status="paid",
                      payment_method="mobile_money", subtotal=price * quantity, total=price * quantity)
        values.update(fields)
        async with get_sessionmaker()() as s:
            order = Order(**values)
            order.items = [OrderItem(product_id=uuid.UUID(product["id"]), product_name=product["name"],
                                     quantity=quantity, price=price)]
            s.add(order)
            await s.commit()
        return {"id": str(oid), "order_number": values["order_number"]}
    return _make
