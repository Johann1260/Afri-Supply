from fastapi import APIRouter, Depends
from sqlalchemy import false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Category, Product
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from services.cache_service import cache_get, cache_set, CACHE_TTL, CATEGORIES_KEY

router = APIRouter(prefix="/categories", tags=["categories"])

@router.get("")
async def get_categories(session: AsyncSession = Depends(get_session)):
    cached = await cache_get(CATEGORIES_KEY)
    if cached: return cached
    rows = (await session.execute(select(Category).order_by(Category.name).limit(100))).scalars().all()
    cats = [row_to_dict(c) for c in rows]
    await cache_set(CATEGORIES_KEY, cats, CACHE_TTL["categories"])
    return cats

@router.get("/{cat_id}/products/count")
async def count_products(cat_id: str, session: AsyncSession = Depends(get_session)):
    cid = parse_uuid(cat_id)
    q = select(func.count()).select_from(Product).where(
        Product.category_id == cid if cid else false(),
        Product.is_available.is_(True), Product.is_approved.is_(True))
    return {"count": (await session.execute(q)).scalar_one()}


# ── Chiffres publics (page d'accueil) : uniquement des comptages réels ──────────
stats_router = APIRouter(prefix="/stats", tags=["stats"])


@stats_router.get("/public")
async def public_stats(session: AsyncSession = Depends(get_session)):
    """Comptages réels affichés sur le site. Le frontend masque un chiffre nul."""
    cached = await cache_get("stats:public")
    if cached: return cached
    from db.models import Order, Quotation, RFQ, User
    active_supplier = select(User.id).where(User.user_type == "supplier", User.account_status == "active")
    row = (await session.execute(select(
        select(func.count()).select_from(User).where(User.user_type == "supplier",
                                                     User.account_status == "active").scalar_subquery(),
        select(func.count()).select_from(Product).where(
            Product.is_available.is_(True), Product.is_approved.is_(True),
            Product.supplier_id.in_(active_supplier)).scalar_subquery(),
        select(func.count()).select_from(Category).scalar_subquery(),
        select(func.count()).select_from(Order).where(Order.status.in_(("delivered", "completed"))).scalar_subquery(),
        select(func.count()).select_from(RFQ).scalar_subquery(),
        select(func.count()).select_from(Quotation).scalar_subquery(),
    ))).one()
    data = {"suppliers": row[0], "products": row[1], "categories": row[2], "orders_delivered": row[3],
            "rfqs": row[4], "quotes": row[5],
            "countries": ["Cameroun"]}
    await cache_set("stats:public", data, 600)
    return data


# ── Sitemap pour les moteurs de recherche : pages publiques + produits et catégories réels ──
from fastapi import Response as _Response
from xml.sax.saxutils import escape as _xesc


@stats_router.get("/sitemap.xml", include_in_schema=False)
async def sitemap(session: AsyncSession = Depends(get_session)):
    from config import get_settings
    from db.models import User
    base = get_settings().frontend_url.rstrip("/")
    urls = [(f"{base}{p}", None) for p in ("/", "/products", "/categories", "/suppliers", "/blog", "/terms", "/privacy", "/legal")]
    active = select(User.id).where(User.user_type == "supplier", User.account_status == "active")
    rows = (await session.execute(select(Product.id, Product.updated_at).where(
        Product.is_approved.is_(True), Product.is_available.is_(True), Product.supplier_id.in_(active))
        .order_by(Product.updated_at.desc()).limit(45000))).all()
    urls += [(f"{base}/products/{pid}", ts) for pid, ts in rows]
    cats = (await session.execute(select(Category.id))).scalars().all()
    urls += [(f"{base}/products?category_id={cid}", None) for cid in cats]
    body = "".join(f"<url><loc>{_xesc(u)}</loc>" + (f"<lastmod>{ts.date().isoformat()}</lastmod>" if ts else "") + "</url>"
                   for u, ts in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
    return _Response(content=xml, media_type="application/xml")
