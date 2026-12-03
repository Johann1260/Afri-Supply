"""Migration des données MongoDB → Postgres (Supabase).

Usage (depuis backend/, après `alembic upgrade head`) :
    python -m scripts.migrate_mongo_to_pg --mongo-url mongodb://... --db afrisupply [--dry-run]
    python -m scripts.migrate_mongo_to_pg --json-dir export/ [--dry-run]     # fichiers <collection>.json (mongoexport --jsonArray)
Options :
    --legacy-dir PATH   dossier backend/ de l'ancienne API (contient uploads/) : copie les fichiers locaux
                        vers Supabase Storage (ou le repli local) et réécrit les URL / références.
    --dry-run           tout est inséré dans une transaction puis annulé ; aucun fichier n'est envoyé.

Idempotent : ON CONFLICT DO NOTHING partout, identifiants déterministes (UUID existant conservé,
sinon uuid5 de l'ancien identifiant). Doublons d'e-mail (users) et de nom (categories) : les
références sont redirigées vers la ligne déjà présente. Un rapport liste les lignes ignorées / corrigées.
Non migrés : otp_codes, email_verification_tokens (éphémères).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import mimetypes
import re
import sys
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, update  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402
from sqlalchemy.exc import DBAPIError  # noqa: E402

from db import models as M  # noqa: E402
from db.session import dispose_engine, get_sessionmaker  # noqa: E402
from services import storage_service as storage  # noqa: E402
from services.bypass_service import generate_anonymous_id  # noqa: E402

NS = uuid.UUID("6f1d6a52-6a3e-4c55-9a51-0e5d1c2b7a10")
UTC = timezone.utc


# ── Rapport ──────────────────────────────────────────────────────────────────
class Report:
    def __init__(self):
        self.read, self.inserted, self.existing = Counter(), Counter(), Counter()
        self.skipped, self.fixed = defaultdict(Counter), defaultdict(Counter)

    def skip(self, table, why): self.skipped[table][why] += 1
    def fix(self, table, why): self.fixed[table][why] += 1

    def print(self, dry):
        print(f"\n=== Rapport {'(DRY-RUN, annulé)' if dry else ''} ===")
        for t in sorted(set(self.read) | set(self.inserted)):
            print(f"{t:22} lus={self.read[t]:6} insérés={self.inserted[t]:6} déjà présents/conflit={self.existing[t]:6}")
            for why, n in self.skipped[t].items(): print(f"    ignoré  {n:5} × {why}")
            for why, n in self.fixed[t].items():   print(f"    corrigé {n:5} × {why}")


R = Report()


# ── Conversions ──────────────────────────────────────────────────────────────
def uid(v, kind: str) -> uuid.UUID | None:
    if v is None or v == "":
        return None
    s = str(v)
    try:
        return uuid.UUID(s)
    except ValueError:
        return uuid.uuid5(NS, f"{kind}:{s}")


def doc_id(d, kind):
    """Identifiant de la ligne : `id`, sinon `_id` Mongo, sinon empreinte stable du document."""
    key = d.get("id") or d.get("_id")
    if key is None:
        key = "sha:" + json.dumps(d, sort_keys=True, default=str)
    return uid(key, kind)


def dt(v):
    if v is None or v == "":
        return None
    if isinstance(v, dict) and "$date" in v:
        v = v["$date"]
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=UTC)
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, UTC)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    except ValueError:
        return None


def day(v):
    d = dt(v)
    if d:
        return d.date()
    return v if isinstance(v, date) else None


def dec(v, default=None):
    if v is None or v == "":
        return default
    try:
        return Decimal(str(v)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return default


def num(v, default=None):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def strs(v):
    if not v:
        return []
    return [str(x) for x in (v if isinstance(v, list) else [v]) if x]


def txt(v, maxlen=None, default=None):
    if v is None:
        return default
    s = str(v).strip()
    if not s:
        return default
    return s[:maxlen] if maxlen else s


def pick(v, allowed, mapping=None, default=None):
    v = (mapping or {}).get(v, v)
    return v if v in allowed else default


def slugify(s, maxlen=50):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:maxlen].strip("-")


def now():
    return datetime.now(UTC)


# ── Sources ──────────────────────────────────────────────────────────────────
class JsonSource:
    def __init__(self, folder): self.folder = Path(folder)

    async def docs(self, name):
        p = self.folder / f"{name}.json"
        if not p.exists():
            return []
        raw = p.read_text(encoding="utf-8").strip()
        if not raw:
            return []
        if raw.startswith("["):
            return json.loads(raw)
        return [json.loads(line) for line in raw.splitlines() if line.strip()]  # mongoexport ligne par ligne


class MongoSource:
    def __init__(self, url, db):
        from motor.motor_asyncio import AsyncIOMotorClient
        self.db = AsyncIOMotorClient(url)[db]

    async def docs(self, name):
        out = []
        async for d in self.db[name].find({}):
            d["_id"] = str(d["_id"])
            out.append(d)
        return out


# ── Fichiers locaux → Storage ────────────────────────────────────────────────
class Files:
    """Réécrit les URL locales de l'ancienne API (/uploads/...) vers le nouveau stockage."""

    def __init__(self, legacy_dir, dry):
        self.root = Path(legacy_dir) if legacy_dir else None
        self.dry, self.cache = dry, {}

    async def _move(self, url, bucket, owner):
        if not self.root or not isinstance(url, str) or not url.startswith("/uploads/"):
            return url                                            # URL absolue (CDN/S3) : conservée
        if url.count("/") > 3:
            return url                       # déjà au nouveau format /uploads/<dossier>/<owner>/<fichier>
        key = (url, bucket)
        if key in self.cache:
            return self.cache[key]
        src = self.root / url.lstrip("/")
        if not src.is_file():
            R.fix("files", "fichier introuvable, URL conservée")
            self.cache[key] = url
            return url
        name = src.name
        path = f"{owner}/{name}"
        if self.dry:
            new = (storage.public_url(bucket, path) if storage.settings.storage_enabled
                   else f"/{storage._LOCAL_PUBLIC[bucket].as_posix()}/{path}") if bucket in storage.PUBLIC_BUCKETS \
                else f"{bucket}/{path}"
        else:
            ct = mimetypes.guess_type(name)[0] or "application/octet-stream"
            try:
                new = await storage.store(bucket, path, src.read_bytes(), ct)
            except storage.StorageError as e:
                R.fix("files", f"échec d'envoi, URL conservée ({e})")
                new = url
        R.fix("files", f"copié vers {bucket}")
        self.cache[key] = new
        return new

    async def image(self, url, owner): return await self._move(url, storage.PRODUCT_IMAGES, owner)
    async def media(self, url, folder): return await self._move(url, storage.BLOG_MEDIA, folder)
    async def document(self, url, owner): return await self._move(url, storage.COMPANY_DOCUMENTS, owner)


# ── Écriture ─────────────────────────────────────────────────────────────────
async def insert(session, model, rows, table=None):
    """INSERT ... ON CONFLICT DO NOTHING par lots ; en cas d'erreur, ligne par ligne (savepoint)."""
    table = table or model.__tablename__
    if not rows:
        return
    pk = list(model.__table__.primary_key.columns)[0]

    async def run(batch):
        res = await session.execute(pg_insert(model).values(batch).on_conflict_do_nothing().returning(pk))
        return len(res.fetchall())

    for i in range(0, len(rows), 500):
        batch = rows[i:i + 500]
        try:
            async with session.begin_nested():
                n = await run(batch)
        except DBAPIError:
            n = 0
            for row in batch:
                try:
                    async with session.begin_nested():
                        n += await run([row])
                except DBAPIError as e:
                    R.skip(table, f"refusé par Postgres : {str(e.orig).splitlines()[0][:120]}")
                    batch = [r for r in batch if r is not row]
        R.inserted[table] += n
        R.existing[table] += len(batch) - n


async def ids(session, model, col="id"):
    return set((await session.execute(select(getattr(model, col)))).scalars())


# ── Migration ────────────────────────────────────────────────────────────────
USER_STATUS = {"pending_email", "pending_review", "active", "inactive", "suspended", "banned", "rejected", "deleted"}
ORDER_STATUS = {"pending", "confirmed", "processing", "quality_check", "shipped", "in_transit", "delivered",
                "completed", "cancelled", "disputed", "refunded"}
TX_STATUS = {"initiated", "pending", "paid", "completed", "failed", "needs_review"}
RFQ_STATUS = {"open", "comparing", "accepted", "ordered", "closed", "cancelled"}
TA_STATUS = {"held", "released", "disputed", "refunded"}


async def migrate(src, session, files: Files):
    users_remap, cat_remap = {}, {}

    def U(v):
        u = uid(v, "users")
        return users_remap.get(u, u)

    def C(v):
        c = uid(v, "categories")
        return cat_remap.get(c, c)

    # users
    raw_users = await src.docs("users")
    R.read["users"] = len(raw_users)
    by_email = {e.lower(): i for e, i in (await session.execute(select(M.User.email, M.User.id))).all()}
    rows = []
    for d in raw_users:
        email = txt(d.get("email"))
        if not email or "@" not in email:
            R.skip("users", "e-mail absent"); continue
        email, i = email.lower(), doc_id(d, "users")
        if email in by_email and by_email[email] != i:   # déjà en base ou plus haut dans l'export
            users_remap[i] = by_email[email]; R.fix("users", "e-mail en double : fusionné"); continue
        by_email[email] = i
        utype = pick(d.get("user_type"), {"buyer", "supplier", "admin"}, default="buyer")
        role = pick(d.get("admin_role"), {"superadmin", "moderator", "support", "finance"}) if utype == "admin" else None
        if utype == "admin" and not role:
            role = "superadmin"; R.fix("users", "admin sans rôle → superadmin")
        status = pick(d.get("account_status"), USER_STATUS,
                      {"pending": "pending_review", "pending_approval": "pending_review", "approved": "active"})
        if not status:
            status = "active"; R.fix("users", "statut inconnu → active")
        docs = [await files.document(x, i) for x in strs(d.get("company_documents"))]
        rows.append(dict(
            id=i, email=email, password_hash=d.get("password_hash"),
            full_name=txt(d.get("full_name"), 200, email.split("@")[0][:200]),
            company_name=txt(d.get("company_name")), phone=txt(d.get("phone")),
            country=txt(d.get("country")), city=txt(d.get("city")),
            user_type=utype, admin_role=role, account_status=status,
            anonymous_id=txt(d.get("anonymous_id")) or generate_anonymous_id(str(i)),
            email_verified=bool(d.get("email_verified") or d.get("is_email_verified")),
            must_change_password=bool(d.get("must_change_password")),
            token_invalidated_at=dt(d.get("token_invalidated_at")),
            company_documents=docs, documents_submitted_at=dt(d.get("documents_submitted_at")),
            admin_badges=strs(d.get("admin_badges")), nui=txt(d.get("nui")), rc_number=txt(d.get("rc_number")),
            created_at=dt(d.get("created_at")) or now(), updated_at=dt(d.get("updated_at")) or now(),
            deleted_at=dt(d.get("deleted_at")),
        ))
    await insert(session, M.User, rows)
    known_users = await ids(session, M.User)

    # categories
    raw = await src.docs("categories"); R.read["categories"] = len(raw)
    by_name = {n: i for n, i in (await session.execute(select(M.Category.name, M.Category.id))).all()}
    rows = []
    for d in raw:
        name, i = txt(d.get("name")), doc_id(d, "categories")
        if not name:
            R.skip("categories", "nom absent"); continue
        if name in by_name and by_name[name] != i:
            cat_remap[i] = by_name[name]; continue
        by_name[name] = i
        rows.append(dict(id=i, name=name, name_en=txt(d.get("name_en")), icon=txt(d.get("icon")),
                         description=txt(d.get("description")), created_at=dt(d.get("created_at")) or now()))
    await insert(session, M.Category, rows)
    known_cats = await ids(session, M.Category)

    # products
    raw = await src.docs("products"); R.read["products"] = len(raw)
    rows, owner_of = [], {}
    for d in raw:
        i, sup = doc_id(d, "products"), U(d.get("supplier_id"))
        if sup not in known_users:
            R.skip("products", "fournisseur inconnu"); continue
        cat = C(d.get("category_id"))
        if cat and cat not in known_cats:
            cat = None; R.fix("products", "catégorie inconnue → NULL")
        rating = min(max(dec(d.get("rating"), Decimal(0)), Decimal(0)), Decimal(5))
        count = max(num(d.get("review_count"), 0), 0)
        spec = d.get("specifications")
        if spec is not None and not isinstance(spec, dict):
            spec = {"text": str(spec)}
        owner_of[i] = sup
        rows.append(dict(
            id=i, supplier_id=sup, category_id=cat, name=txt(d.get("name"), 300, "Produit"),
            name_en=txt(d.get("name_en")), description=txt(d.get("description"), default=""),
            description_en=txt(d.get("description_en")), price=max(dec(d.get("price"), Decimal(0)), Decimal(0)),
            unit=txt(d.get("unit"), default="unité"), min_order_quantity=max(num(d.get("min_order_quantity"), 1), 1),
            stock_quantity=max(num(d.get("stock_quantity"), 0), 0), specifications=spec,
            images=[await files.image(x, sup) for x in strs(d.get("images"))],
            is_available=d.get("is_available", True) is not False, is_approved=d.get("is_approved", True) is not False,
            rating=rating, rating_sum=dec(d.get("rating_sum"), rating * count), review_count=count,
            created_at=dt(d.get("created_at")) or now(), updated_at=dt(d.get("updated_at")) or now(),
        ))
    await insert(session, M.Product, rows)
    known_products = await ids(session, M.Product)

    # favorites / product_views (ex users.favorites / users.viewed_products)
    favs, views = {}, {}
    for d in raw_users:
        u = U(d.get("id") or d.get("_id"))
        if u not in known_users:
            continue
        for p in d.get("favorites") or []:
            p = uid(p, "products")
            if p in known_products: favs[(u, p)] = dict(user_id=u, product_id=p)
        for v in d.get("viewed_products") or []:
            p, at = (uid(v.get("product_id"), "products"), dt(v.get("viewed_at"))) if isinstance(v, dict) else (uid(v, "products"), None)
            if p in known_products: views[(u, p)] = dict(user_id=u, product_id=p, viewed_at=at or now())
    R.read["favorites"], R.read["product_views"] = len(favs), len(views)
    await insert(session, M.Favorite, list(favs.values()))
    await insert(session, M.ProductView, list(views.values()))

    # storefronts
    raw = await src.docs("storefronts"); R.read["storefronts"] = len(raw)
    taken = set((await session.execute(select(M.Storefront.slug))).scalars())
    rows = []
    for d in raw:
        sup = U(d.get("supplier_id"))
        if sup not in known_users:
            R.skip("storefronts", "fournisseur inconnu"); continue
        slug = slugify(d.get("slug"))
        if not slug or slug in taken:
            slug = str(sup); R.fix("storefronts", "slug invalide ou pris → id fournisseur")
        taken.add(slug)
        year = num(d.get("year_established"))
        rows.append(dict(
            supplier_id=sup, slug=slug, headline=txt(d.get("headline")), headline_en=txt(d.get("headline_en")),
            about=txt(d.get("about")), about_en=txt(d.get("about_en")),
            banner_image=await files.image(d.get("banner_image"), sup), logo=await files.image(d.get("logo"), sup),
            specialties=strs(d.get("specialties")), certifications=strs(d.get("certifications")),
            year_established=year if year and 1800 <= year <= 2100 else None,
            employee_count=txt(d.get("employee_count")), annual_revenue=txt(d.get("annual_revenue")),
            export_countries=strs(d.get("export_countries")),
            social_links=d.get("social_links") if isinstance(d.get("social_links"), dict) else {},
            updated_at=dt(d.get("updated_at")) or now(),
        ))
    await insert(session, M.Storefront, rows)

    # cart_items (ex carts.items[])
    raw = await src.docs("carts")
    items = {}
    for d in raw:
        u = U(d.get("user_id"))
        for it in d.get("items") or []:
            p, q = uid(it.get("product_id"), "products"), num(it.get("quantity"), 0)
            if u in known_users and p in known_products and q > 0:
                key = (u, p)
                prev = items.get(key)
                items[key] = dict(user_id=u, product_id=p, quantity=q + (prev["quantity"] if prev else 0))
            else:
                R.skip("cart_items", "utilisateur/produit inconnu ou quantité nulle")
    R.read["cart_items"] = len(items)
    await insert(session, M.CartItem, list(items.values()))

    # payment_transactions
    raw = await src.docs("payment_transactions"); R.read["payment_transactions"] = len(raw)
    rows, tx_of_order = [], {}
    for d in raw:
        i, u = doc_id(d, "payment_transactions"), U(d.get("user_id"))
        if u not in known_users:
            R.skip("payment_transactions", "utilisateur inconnu"); continue
        ptype = d.get("payment_type") or ("stripe" if d.get("session_id") else "mobile_money")
        if ptype not in ("stripe", "mobile_money"):
            R.skip("payment_transactions", f"type {ptype}"); continue
        amount = dec(d.get("amount_xaf"), dec(d.get("amount")))
        if not amount or amount <= 0:
            R.skip("payment_transactions", "montant nul"); continue
        if ptype == "stripe" and not d.get("session_id") or ptype == "mobile_money" and not d.get("phone_number"):
            R.skip("payment_transactions", "session Stripe / téléphone absent"); continue
        status = pick(d.get("status"), TX_STATUS, {"success": "paid", "confirmed": "paid", "cancelled": "failed",
                                                   "expired": "failed", "rejected": "failed"}, "needs_review")
        net = {"mtn": "MTN", "orange": "Orange", "airtel": "Airtel"}.get(str(d.get("network") or "").lower())
        for o in d.get("order_ids") or []:
            tx_of_order[uid(o, "orders")] = i
        conf = U(d.get("confirmed_by"))
        rows.append(dict(
            id=i, user_id=u, payment_type=ptype, status=status, amount_xaf=amount,
            amount_usd=dec(d.get("amount_usd")), amount_cents=num(d.get("amount_cents")),
            currency=txt(d.get("currency"), default="XAF"), session_id=txt(d.get("session_id")),
            phone_number=txt(d.get("phone_number")), network=net if ptype == "mobile_money" else None,
            cart_snapshot=d.get("cart_snapshot") if isinstance(d.get("cart_snapshot"), list) else [],
            trade_assurance=bool(d.get("trade_assurance")), shipping_address=txt(d.get("shipping_address")),
            shipping_city=txt(d.get("shipping_city")), shipping_country=txt(d.get("shipping_country")),
            notes=txt(d.get("notes")), confirmed_by=conf if conf in known_users else None,
            created_at=dt(d.get("created_at")) or now(), paid_at=dt(d.get("paid_at")),
            completed_at=dt(d.get("completed_at")),
        ))
    await insert(session, M.PaymentTransaction, rows)
    known_tx = await ids(session, M.PaymentTransaction)

    # rfqs (accepted_quotation_id renseigné après les devis)
    raw_rfqs = await src.docs("rfqs"); R.read["rfqs"] = len(raw_rfqs)
    rows, accepted = [], {}
    for d in raw_rfqs:
        i, b = doc_id(d, "rfqs"), U(d.get("buyer_id"))
        if b not in known_users:
            R.skip("rfqs", "acheteur inconnu"); continue
        p, s = uid(d.get("product_id"), "products"), U(d.get("supplier_id"))
        p = p if p in known_products else None
        s = s if s in known_users else None
        rtype = d.get("rfq_type") or ("private" if p and s else "public")
        if rtype == "private" and not (p and s):
            rtype = "public"; R.fix("rfqs", "RFQ privée incomplète → publique")
        title = txt(d.get("title")) or txt(d.get("product_name")) or txt(d.get("rfq_number"), default="Demande de devis")
        if d.get("accepted_quotation_id"):
            accepted[i] = uid(d["accepted_quotation_id"], "quotations")
        cat = C(d.get("category_id"))
        rows.append(dict(
            id=i, rfq_number=txt(d.get("rfq_number")) or f"RFQ-{i.hex[:10].upper()}", rfq_type=rtype,
            buyer_id=b, product_id=p, product_name=txt(d.get("product_name")), supplier_id=s,
            title=title if rtype == "public" else txt(d.get("title")), description=txt(d.get("description")),
            category_id=cat if cat in known_cats else None, quantity=max(num(d.get("quantity"), 1), 1),
            unit=txt(d.get("unit"), default="unité"), target_price=dec(d.get("target_price")),
            delivery_location=txt(d.get("delivery_location"), default="Non précisé"),
            delivery_deadline=day(d.get("delivery_deadline")), specifications=txt(d.get("specifications")),
            notes=txt(d.get("notes")), attachments=strs(d.get("attachments")),
            status=pick(d.get("status"), RFQ_STATUS, default="open"), quote_count=max(num(d.get("quote_count"), 0), 0),
            best_price=dec(d.get("best_price")), created_at=dt(d.get("created_at")) or now(),
            updated_at=dt(d.get("updated_at")) or now(),
        ))
    await insert(session, M.RFQ, rows)
    known_rfqs = await ids(session, M.RFQ)

    # quotations
    raw = await src.docs("quotations"); R.read["quotations"] = len(raw)
    rows = []
    for d in raw:
        r, s = uid(d.get("rfq_id"), "rfqs"), U(d.get("supplier_id"))
        if r not in known_rfqs or s not in known_users:
            R.skip("quotations", "RFQ ou fournisseur inconnu"); continue
        moq = num(d.get("moq"))
        rows.append(dict(
            id=doc_id(d, "quotations"), rfq_id=r, supplier_id=s,
            unit_price=max(dec(d.get("unit_price"), Decimal(0)), Decimal(0)), quantity=max(num(d.get("quantity"), 1), 1),
            currency=txt(d.get("currency"), default="XAF"), delivery_time_days=max(num(d.get("delivery_time_days"), 0), 0),
            validity_days=max(num(d.get("validity_days"), 30), 1), moq=moq if moq and moq > 0 else None,
            conditions=txt(d.get("conditions")), notes=txt(d.get("notes")),
            status=pick(d.get("status"), {"pending", "accepted", "rejected", "expired"}, {"declined": "rejected"}, "pending"),
            reject_reason=txt(d.get("reject_reason")), created_at=dt(d.get("created_at")) or now(),
            updated_at=dt(d.get("updated_at")) or now(),
        ))
    await insert(session, M.Quotation, rows)
    known_q = await ids(session, M.Quotation)
    for r, q in accepted.items():
        if r in known_rfqs and q in known_q:
            await session.execute(update(M.RFQ).where(M.RFQ.id == r).values(accepted_quotation_id=q))

    # orders + order_items
    raw = await src.docs("orders"); R.read["orders"] = len(raw)
    orows, irows, first_order = [], [], {}
    for d in raw:
        i, b, s = doc_id(d, "orders"), U(d.get("buyer_id")), U(d.get("supplier_id"))
        if b not in known_users or s not in known_users or b == s:
            R.skip("orders", "acheteur/fournisseur inconnu ou identiques"); continue
        items = d.get("items") or ([{k: d.get(k) for k in ("product_id", "product_name", "quantity", "unit_price", "unit")}]
                                    if d.get("product_id") or d.get("product_name") else [])
        sub = Decimal(0)
        for n, it in enumerate(items):
            q, price = num(it.get("quantity"), 0), dec(it.get("price"), dec(it.get("unit_price"), Decimal(0)))
            if q <= 0 or price < 0:
                R.skip("order_items", "quantité/prix invalide"); continue
            p = uid(it.get("product_id"), "products")
            img = it.get("product_image") or it.get("image")
            irows.append(dict(
                id=uuid.uuid5(NS, f"order_item:{i}:{n}"), order_id=i, product_id=p if p in known_products else None,
                product_name=txt(it.get("product_name") or it.get("name"), default="Produit"),
                product_image=await files.image(img, s) if img else None, unit=txt(it.get("unit"), default=""),
                quantity=q, price=price))
            sub += price * q
        subtotal = dec(d.get("subtotal"), sub)
        fee = min(max(dec(d.get("delivery_fee"), Decimal(0)), Decimal(0)), Decimal(500000))
        method = pick(d.get("payment_method"), {"stripe", "mobile_money", "rfq"}, {"momo": "mobile_money"})
        if not method and d.get("source") == "rfq":
            method = "rfq"
        tx = uid(d.get("payment_transaction_id"), "payment_transactions") or tx_of_order.get(i)
        rfq = uid(d.get("rfq_id"), "rfqs")
        ta = bool(d.get("trade_assurance"))
        first_order.setdefault((b, s), i)
        orows.append(dict(
            id=i, order_number=txt(d.get("order_number")) or f"AS-{i.hex[:12].upper()}", buyer_id=b, supplier_id=s,
            payment_transaction_id=tx if tx in known_tx else None, rfq_id=rfq if rfq in known_rfqs else None,
            status=pick(d.get("status"), ORDER_STATUS, default="pending"),
            payment_status=pick(d.get("payment_status"), {"pending", "paid", "refunded"}, {"completed": "paid"}, "pending"),
            payment_method=method, subtotal=subtotal, delivery_fee=fee, total=subtotal + fee,
            trade_assurance=ta, ta_status=pick(d.get("ta_status"), TA_STATUS) if ta else None,
            shipping_address=txt(d.get("shipping_address") or d.get("delivery_location")),
            shipping_city=txt(d.get("shipping_city")), shipping_country=txt(d.get("shipping_country")),
            notes=txt(d.get("notes")), created_at=dt(d.get("created_at")) or now(),
            updated_at=dt(d.get("updated_at")) or now(), shipped_at=dt(d.get("shipped_at")),
            delivered_at=dt(d.get("delivered_at")), completed_at=dt(d.get("completed_at")),
        ))
    await insert(session, M.Order, orows)
    known_orders = await ids(session, M.Order)
    R.read["order_items"] = len(irows)
    await insert(session, M.OrderItem, [r for r in irows if r["order_id"] in known_orders])

    # order_tracking
    raw = await src.docs("order_tracking"); R.read["order_tracking"] = len(raw)
    rows = []
    for d in raw:
        o, a = uid(d.get("order_id"), "orders"), U(d.get("actor_id"))
        if o not in known_orders or not d.get("status"):
            R.skip("order_tracking", "commande inconnue / statut absent"); continue
        rows.append(dict(id=doc_id(d, "order_tracking"), order_id=o, status=str(d["status"]),
                         description=txt(d.get("description"), default=""), location=txt(d.get("location")),
                         actor_id=a if a in known_users else None, created_at=dt(d.get("created_at")) or now()))
    await insert(session, M.OrderTracking, rows)

    # trade_assurance
    raw = await src.docs("trade_assurance"); R.read["trade_assurance"] = len(raw)
    rows = []
    for d in raw:
        o, b, s = uid(d.get("order_id"), "orders"), U(d.get("buyer_id")), U(d.get("supplier_id"))
        amount = dec(d.get("amount"), dec(d.get("total")))
        if o not in known_orders or b not in known_users or s not in known_users or amount is None:
            R.skip("trade_assurance", "commande/parties/montant manquant"); continue
        created = dt(d.get("created_at")) or now()
        hold = dt(d.get("hold_until"))
        if not hold:
            hold = created + timedelta(days=7); R.fix("trade_assurance", "hold_until absent → création + 7 j")
        rows.append(dict(id=doc_id(d, "trade_assurance"), order_id=o, buyer_id=b, supplier_id=s, amount=amount,
                         currency=txt(d.get("currency"), default="XAF"),
                         status=pick(d.get("status"), TA_STATUS, default="held"),
                         buyer_confirmed=bool(d.get("buyer_confirmed")), auto_released=bool(d.get("auto_released")),
                         hold_until=hold, created_at=created, released_at=dt(d.get("released_at"))))
    await insert(session, M.TradeAssurance, rows)
    known_ta = await ids(session, M.TradeAssurance)

    # disputes
    raw = await src.docs("disputes"); R.read["disputes"] = len(raw)
    rows = []
    for d in raw:
        t, o, b, s = uid(d.get("ta_id"), "trade_assurance"), uid(d.get("order_id"), "orders"), U(d.get("buyer_id")), U(d.get("supplier_id"))
        if t not in known_ta or o not in known_orders or b not in known_users or s not in known_users:
            R.skip("disputes", "références inconnues"); continue
        rb = U(d.get("resolved_by"))
        rows.append(dict(id=doc_id(d, "disputes"), ta_id=t, order_id=o, buyer_id=b, supplier_id=s,
                         reason=txt(d.get("reason"), default="autre"), description=txt(d.get("description"), default=""),
                         status=pick(d.get("status"), {"open", "resolved", "rejected"}, default="resolved"),
                         resolution=txt(d.get("resolution")), resolved_by=rb if rb in known_users else None,
                         created_at=dt(d.get("created_at")) or now(), resolved_at=dt(d.get("resolved_at"))))
    await insert(session, M.Dispute, rows)

    # reviews / supplier_ratings
    raw = await src.docs("reviews"); R.read["reviews"] = len(raw)
    rrows, srows = [], {}
    for d in raw:
        u = U(d.get("user_id") or d.get("buyer_id"))
        rating = dec(d.get("rating"))
        if u not in known_users or rating is None or not 1 <= rating <= 5:
            R.skip("reviews", "auteur inconnu / note hors 1-5"); continue
        rating = rating.quantize(Decimal("0.1"))
        p = uid(d.get("product_id"), "products")
        if p:
            if p not in known_products:
                R.skip("reviews", "produit inconnu"); continue
            s = owner_of.get(p) or U(d.get("supplier_id"))
            o = uid(d.get("order_id"), "orders")
            if o not in known_orders:
                o = first_order.get((u, s))
            if not o:
                R.skip("reviews", "aucune commande liée"); continue
            rrows.append(dict(id=doc_id(d, "reviews"), product_id=p, order_id=o, supplier_id=s, user_id=u,
                              rating=rating, comment=txt(d.get("comment"), default=""),
                              created_at=dt(d.get("created_at")) or now()))
        else:
            s = U(d.get("supplier_id"))
            if s not in known_users or s == u:
                R.skip("reviews", "fournisseur inconnu"); continue
            srows[(s, u)] = dict(supplier_id=s, buyer_id=u, rating=rating, comment=txt(d.get("comment"), default=""),
                                 created_at=dt(d.get("created_at")) or now(), updated_at=dt(d.get("updated_at")) or now())
    await insert(session, M.Review, rrows)
    await insert(session, M.SupplierRating, list(srows.values()), "supplier_ratings")

    # messages
    raw = await src.docs("messages"); R.read["messages"] = len(raw)
    rows = []
    for d in raw:
        snd, rcv = U(d.get("sender_id")) if d.get("sender_id") != "system" else None, U(d.get("receiver_id"))
        system = bool(d.get("is_system_warning") or d.get("is_system") or d.get("sender_id") == "system")
        if system and snd:   # avertissement anti-contournement : montré à l'auteur de la tentative
            rcv, snd = snd, None
        if rcv not in known_users or (not system and snd not in known_users):
            R.skip("messages", "expéditeur/destinataire inconnu"); continue
        p = uid(d.get("product_id"), "products")
        rows.append(dict(id=doc_id(d, "messages"), sender_id=snd, receiver_id=rcv,
                         product_id=p if p in known_products else None,
                         content=txt(d.get("content"), 5000, ""), is_read=bool(d.get("is_read")), is_system=system,
                         created_at=dt(d.get("created_at")) or now()))
    await insert(session, M.Message, rows)

    # bypass_attempts
    raw = await src.docs("bypass_attempts"); R.read["bypass_attempts"] = len(raw)
    rows = []
    for d in raw:
        u, t = U(d.get("user_id") or d.get("sender_id")), U(d.get("target_id") or d.get("receiver_id"))
        if u not in known_users:
            R.skip("bypass_attempts", "utilisateur inconnu"); continue
        rows.append(dict(id=doc_id(d, "bypass_attempts"), user_id=u, target_id=t if t in known_users else None,
                         original_content=txt(d.get("original_content") or d.get("content"), default=""),
                         reason=txt(d.get("reason"), default="contact_hors_plateforme"),
                         created_at=dt(d.get("created_at")) or now()))
    await insert(session, M.BypassAttempt, rows)

    # notifications
    raw = await src.docs("notifications"); R.read["notifications"] = len(raw)
    rows = []
    for d in raw:
        u = U(d.get("user_id"))
        if u not in known_users:
            R.skip("notifications", "utilisateur inconnu"); continue
        try:
            rel = uuid.UUID(str(d.get("related_id"))) if d.get("related_id") else None
        except ValueError:
            rel = None
        rows.append(dict(id=doc_id(d, "notifications"), user_id=u, type=txt(d.get("type"), default="info"),
                         title=txt(d.get("title"), default=""), message=txt(d.get("message"), default=""),
                         related_id=rel, is_read=bool(d.get("is_read")), created_at=dt(d.get("created_at")) or now()))
    await insert(session, M.Notification, rows)

    # actualites
    raw = await src.docs("actualites"); R.read["actualites"] = len(raw)
    taken = set((await session.execute(select(M.Actualite.slug))).scalars())
    rows = []
    for d in raw:
        i, a = doc_id(d, "actualites"), U(d.get("author_id"))
        slug = slugify(d.get("slug") or d.get("title"), 120) or i.hex[:12]
        if slug in taken:
            slug = f"{slug[:100]}-{i.hex[:8]}"
        taken.add(slug)
        media = []
        for m in d.get("media") or []:
            if isinstance(m, dict) and m.get("url"):
                media.append({**m, "url": await files.media(m["url"], str(i))})
        rows.append(dict(id=i, slug=slug, title=txt(d.get("title"), default="Sans titre"),
                         content=txt(d.get("content"), default=""), excerpt=txt(d.get("excerpt")),
                         image_url=await files.media(d.get("image_url"), str(i)), tags=strs(d.get("tags")),
                         category=txt(d.get("category")), media=media, author_id=a if a in known_users else None,
                         is_published=bool(d.get("is_published")), published_at=dt(d.get("published_at")),
                         created_at=dt(d.get("created_at")) or now(), updated_at=dt(d.get("updated_at")) or now()))
    await insert(session, M.Actualite, rows)

    # blog_posts
    raw = await src.docs("blog_posts"); R.read["blog_posts"] = len(raw)
    rows = []
    for d in raw:
        i, a = doc_id(d, "blog_posts"), U(d.get("author_id"))
        rows.append(dict(id=i, title=txt(d.get("title"), default="Sans titre"), title_en=txt(d.get("title_en")),
                         content=txt(d.get("content"), default=""), content_en=txt(d.get("content_en")),
                         excerpt=txt(d.get("excerpt")), cover_image=await files.media(d.get("cover_image"), str(i)),
                         tags=strs(d.get("tags")), author_id=a if a in known_users else None,
                         is_published=bool(d.get("is_published")), views=max(num(d.get("views"), 0), 0),
                         created_at=dt(d.get("created_at")) or now(), updated_at=dt(d.get("updated_at")) or now()))
    await insert(session, M.BlogPost, rows)

    # admin_logs
    raw = await src.docs("admin_logs"); R.read["admin_logs"] = len(raw)
    rows = []
    for d in raw:
        a = U(d.get("admin_id"))
        rows.append(dict(id=doc_id(d, "admin_logs"), admin_id=a if a in known_users else None,
                         admin_name=txt(d.get("admin_name"), default=""), action=txt(d.get("action"), default="unknown"),
                         target_type=txt(d.get("target_type")), target_id=txt(d.get("target_id")),
                         detail=txt(d.get("detail"), default=""), created_at=dt(d.get("created_at")) or now()))
    await insert(session, M.AdminLog, rows)


async def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--mongo-url")
    g.add_argument("--json-dir")
    ap.add_argument("--db", default="afrisupply")
    ap.add_argument("--legacy-dir")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")   # console Windows (cp1252)
    src = MongoSource(a.mongo_url, a.db) if a.mongo_url else JsonSource(a.json_dir)
    files = Files(a.legacy_dir, a.dry_run)
    try:
        async with get_sessionmaker()() as session:
            await migrate(src, session, files)
            if a.dry_run:
                await session.rollback()
            else:
                await session.commit()
        R.print(a.dry_run)
    finally:
        await dispose_engine()
    return R


if __name__ == "__main__":
    asyncio.run(main())
