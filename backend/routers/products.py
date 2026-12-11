from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import Optional, List
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid, json, re, html

from sqlalchemy import and_, case, false, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Category, DeliveryRate, Favorite, Order, OrderItem, Product, ProductReport, ProductView, Review, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, get_current_user_optional, require_active_supplier, require_onboarding_supplier
from models.product import ProductOut as ProductResponse
from services.pricing import clean_tiers, promo_active, unit_price
from services.delivery_service import OTHER_CITIES, canonical_city, pick_rate, rates_for
from services.cache_service import cache_get, cache_set, cache_del_pattern, CACHE_TTL
from services.pdf_service import generate_product_pdf
from services.bypass_service import generate_anonymous_id, localize_anonymous_id
from services.storage_service import (StorageError, check_product_video, delete_public, signed_video_upload,
                                     upload_document, upload_image as _upload_image)
from services.media_standard import (VIDEO_MAX_BYTES, VIDEO_MAX_PER_PRODUCT, VIDEO_MAX_SECONDS, VIDEO_TYPES,
                                     store_standard_image, thumb_of)
from config import get_settings
from slowapi import Limiter
from services.rate_limit import make_limiter
from slowapi.util import get_remote_address

router = APIRouter(prefix="/products", tags=["products"])
settings = get_settings()
limiter = make_limiter()

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

def sanitize(v, n=500):
    return re.sub(r'<[^>]+>', '', html.unescape(str(v)))[:n].strip()

# Colonnes autorisées pour le tri (jamais un nom de champ arbitraire venu du client)
_SORTABLE = {"created_at": Product.created_at, "price": Product.price, "rating": Product.rating,
             "name": Product.name, "review_count": Product.review_count,
             "lead_time_days": Product.lead_time_days}

def _like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

def _fee_for(city: str):
    """Frais de livraison du fournisseur du produit vers `city` (tarif de la ville, sinon « autres villes »)."""
    canon = canonical_city(city)
    exact = select(DeliveryRate.fee).where(DeliveryRate.supplier_id == Product.supplier_id,
                                           func.lower(DeliveryRate.city) == canon.lower()).scalar_subquery()
    other = select(DeliveryRate.fee).where(DeliveryRate.supplier_id == Product.supplier_id,
                                           DeliveryRate.city == OTHER_CITIES).scalar_subquery()
    return func.coalesce(exact, other)


def _delivered_unit_sql(city: str):
    """Prix livré par unité pour la quantité minimale (prix promo si en cours ; paliers ignorés pour le tri)."""
    now = datetime.now(timezone.utc)
    price = case((and_(Product.promo_price.is_not(None), Product.promo_starts_at <= now, Product.promo_ends_at > now),
                  Product.promo_price), else_=Product.price)
    moq = func.greatest(Product.min_order_quantity, 1)
    return (price * moq + _fee_for(city)) / moq


def _filters(category_id=None, supplier_id=None, search=None, min_price=None, max_price=None,
             is_available=None, public=True, promo_only=False, deliver_city=None, norm=None,
             spec_key=None, spec_value=None) -> list:
    conds = []
    # B1.3 filtres techniques : norme, valeur d'une caractéristique (ex. Épaisseur = 2 mm)
    if norm:
        conds.append(Product.norms.ilike(f"%{_like_escape(norm.strip()[:60])}%", escape="\\"))
    if spec_key and spec_value:
        conds.append(Product.specifications[spec_key.strip()[:60]].astext.ilike(
            f"%{_like_escape(spec_value.strip()[:60])}%", escape="\\"))
    if deliver_city:   # seulement les fournisseurs qui livrent cette ville (ou toutes les villes)
        conds.append(_fee_for(deliver_city).is_not(None))
    for col, raw in ((Product.category_id, category_id), (Product.supplier_id, supplier_id)):
        if raw:
            val = parse_uuid(raw)
            conds.append(col == val if val else false())  # id mal formé → aucun résultat
    if search:
        pattern = f"%{_like_escape(search.strip()[:100])}%"
        conds.append(or_(Product.name.ilike(pattern, escape="\\"),
                         Product.description.ilike(pattern, escape="\\"),
                         Product.norms.ilike(pattern, escape="\\")))
    if min_price is not None: conds.append(Product.price >= Decimal(str(min_price)))
    if max_price is not None: conds.append(Product.price <= Decimal(str(max_price)))
    if is_available is not None: conds.append(Product.is_available.is_(is_available))
    # Listes publiques : uniquement les produits approuvés par un admin
    if public: conds.append(Product.is_approved.is_(True))
    if promo_only:   # promotions en cours (gratuites, datées)
        now = datetime.now(timezone.utc)
        conds += [Product.promo_price.is_not(None), Product.promo_starts_at <= now, Product.promo_ends_at > now]
    return conds

_PUBLIC = (Product.is_available.is_(True), Product.is_approved.is_(True))

async def _enrich(session: AsyncSession, products: list[Product], lang: str = "fr") -> list[dict]:
    if not products: return []
    cat_ids = sorted({p.category_id for p in products if p.category_id}, key=str)
    sup_ids = list({p.supplier_id for p in products})
    # Catégories quasi statiques : cache 1h
    cats_ck = f"cats_bulk2:{':'.join(map(str, cat_ids))}"
    cached = await cache_get(cats_ck)
    if cached:
        cats = {c["id"]: (c["name"], c.get("name_en")) for c in cached}
    else:
        rows = (await session.execute(select(Category.id, Category.name, Category.name_en)
                                      .where(Category.id.in_(cat_ids)))).all() if cat_ids else []
        cats = {str(i): (n, ne) for i, n, ne in rows}
        await cache_set(cats_ck, [{"id": k, "name": v[0], "name_en": v[1]} for k, v in cats.items()], 3600)
    sup_rows = (await session.execute(
        select(User.id, User.anonymous_id, User.vat_registered).where(User.id.in_(sup_ids)))).all()
    anon_ids = {i: a for i, a, _ in sup_rows}
    vat = {i: bool(v) for i, _, v in sup_rows}
    out = []
    for p in products:
        d = row_to_dict(p, exclude=("rating_sum",))
        cat = cats.get(d["category_id"]) if d["category_id"] else None
        d["category_name"] = cat[0] if cat else None
        d["category_name_en"] = cat[1] if cat else None   # site bilingue : nom anglais de la famille
        # STRICT : jamais l'identité réelle du fournisseur — identifiant anonyme localisé
        anon = localize_anonymous_id(anon_ids.get(p.supplier_id) or generate_anonymous_id(str(p.supplier_id)), lang)
        d["supplier_name"] = anon
        d["supplier_company"] = anon
        d["description"] = d.get("description") or ""
        d["supplier_vat_registered"] = vat.get(p.supplier_id, False)   # B2.2 affichage HT / TVA
        d["on_promo"] = promo_active(p)
        d["effective_price"] = float(unit_price(p, 1))
        if not d["on_promo"]:  # promotion passée ou à venir : pas affichée au public
            d["promo_price"] = None
        out.append(d)
    return out


def _price_at(d: dict, qty: int) -> Decimal:
    """unit_price() sur un produit déjà sérialisé (les listes en cache ne gardent que le dict)."""
    if d.get("on_promo") and d.get("promo_price") is not None:
        return Decimal(str(d["promo_price"]))
    best = Decimal(str(d["price"]))
    for t in d.get("price_tiers") or []:
        try:
            if qty >= int(t["min_qty"]) and Decimal(str(t["price"])) < best:
                best = Decimal(str(t["price"]))
        except (KeyError, ValueError, TypeError):
            continue
    return best


async def _with_delivery(session: AsyncSession, items: list[dict], city: Optional[str]) -> list[dict]:
    """Ajoute le prix livré vers `city` : marchandise à la quantité minimale + frais du fournisseur.
    Les frais sont par commande : le prix unitaire livré baisse quand la quantité augmente."""
    if not city or not items: return items
    canon = canonical_city(city)
    rates = await rates_for(session, list({uuid.UUID(d["supplier_id"]) for d in items}))
    out = []
    for d in items:
        d = dict(d)
        r = pick_rate(rates.get(uuid.UUID(d["supplier_id"])), canon)
        moq = max(1, int(d.get("min_order_quantity") or 1))
        d["delivery_city"], d["delivers_to_city"] = canon, r is not None
        if r is not None:
            goods = _price_at(d, moq) * moq
            d["delivery_fee"], d["delivery_lead_days"] = float(r.fee), r.lead_days
            d["delivered_total_moq"] = float(goods + r.fee)
            d["delivered_unit_price"] = float(((goods + r.fee) / moq).quantize(Decimal("1")))
        out.append(d)
    return out

@router.get("/count")
@limiter.limit("100/minute")
async def count_products(request: Request, category_id: Optional[str]=None, supplier_id: Optional[str]=None,
    search: Optional[str]=None, min_price: Optional[float]=None, max_price: Optional[float]=None,
    is_available: Optional[bool]=None, promo_only: bool = False, city: Optional[str] = None,
    deliverable_only: bool = False, norm: Optional[str] = None, spec_key: Optional[str] = None,
    spec_value: Optional[str] = None, session: AsyncSession = Depends(get_session)):
    conds = _filters(category_id, supplier_id, search, min_price, max_price, is_available, promo_only=promo_only,
                     deliver_city=city.strip()[:80] if city and deliverable_only else None,
                     norm=norm, spec_key=spec_key, spec_value=spec_value)
    n = (await session.execute(select(func.count()).select_from(Product).where(*conds))).scalar_one()
    return {"count": n}

@router.get("/popular", response_model=List[ProductResponse])
@limiter.limit("100/minute")
async def get_popular(request: Request, limit: int=8, session: AsyncSession = Depends(get_session)):
    lang = _get_lang(request)
    limit = max(1, min(limit, 50))
    cached = await cache_get(f"popular:{limit}:{lang}")
    if cached: return cached
    rows = (await session.execute(select(Product).where(*_PUBLIC)
            .order_by(Product.rating.desc(), Product.review_count.desc()).limit(limit))).scalars().all()
    result = await _enrich(session, rows, lang)
    await cache_set(f"popular:{limit}:{lang}", result, CACHE_TTL["popular_products"])
    return result

@router.get("/recommendations", response_model=List[ProductResponse])
@limiter.limit("100/minute")
async def get_recommendations(request: Request, u: dict = Depends(get_current_user),
                              session: AsyncSession = Depends(get_session)):
    lang = _get_lang(request)
    uid = parse_uuid(u["id"])
    viewed = select(ProductView.product_id).where(ProductView.user_id == uid) \
        .order_by(ProductView.viewed_at.desc()).limit(10)
    favs = select(Favorite.product_id).where(Favorite.user_id == uid)
    cat_ids = (await session.execute(
        select(Product.category_id).distinct()
        .where(Product.id.in_(viewed.union(favs)), Product.category_id.is_not(None)).limit(5))).scalars().all()
    q = select(Product).where(*_PUBLIC)
    q = q.where(Product.category_id.in_(cat_ids)).limit(8) if cat_ids else \
        q.order_by(Product.rating.desc()).limit(8)
    return await _enrich(session, (await session.execute(q)).scalars().all(), lang)

@router.get("", response_model=List[ProductResponse])
@limiter.limit("100/minute")
async def get_products(
    request: Request,
    category_id: Optional[str] = None, supplier_id: Optional[str] = None,
    search: Optional[str] = None, min_price: Optional[float] = None, max_price: Optional[float] = None,
    is_available: Optional[bool] = None, sort_by: str = "created_at", sort_order: str = "desc",
    skip: int = 0, limit: int = 20,
    # Pagination par curseur : `after_cursor` = created_at ISO du dernier produit reçu
    # (uniquement avec sort_by=created_at). Évite les OFFSET profonds.
    after_cursor: Optional[str] = None, promo_only: bool = False,
    # Prix livré (B1.1) : ville de livraison de l'acheteur, filtre « livrable », tri sur le prix livré
    city: Optional[str] = None, deliverable_only: bool = False,
    norm: Optional[str] = None, spec_key: Optional[str] = None, spec_value: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    lang = _get_lang(request)
    limit = max(1, min(limit, 100))
    skip = max(0, skip)
    city = city.strip()[:80] if city and city.strip() else None
    if sort_by == "delivered_price":
        if not city: raise HTTPException(400, "Choisissez une ville pour trier par prix livré")
        col = _delivered_unit_sql(city)
    elif sort_by not in _SORTABLE:
        raise HTTPException(400, f"Tri non supporté. Valeurs : {', '.join(_SORTABLE)}, delivered_price")
    else:
        col = _SORTABLE[sort_by]
    desc = sort_order != "asc"
    order = (col.desc().nulls_last(), Product.id.desc()) if desc else (col.asc().nulls_last(), Product.id.asc())
    q = select(Product).where(*_filters(category_id, supplier_id, search, min_price, max_price, is_available,
                                        promo_only=promo_only, deliver_city=city if deliverable_only else None,
                                        norm=norm, spec_key=spec_key, spec_value=spec_value))

    if after_cursor and sort_by == "created_at" and not search:
        try:
            cursor = datetime.fromisoformat(after_cursor)
        except ValueError:
            raise HTTPException(400, "Curseur invalide")
        q = q.where(Product.created_at < cursor if desc else Product.created_at > cursor)
        rows = (await session.execute(q.order_by(*order).limit(limit))).scalars().all()
        return await _with_delivery(session, await _enrich(session, rows, lang), city)

    use_cache = not search and skip == 0 and limit <= 20 and not after_cursor and not (norm or spec_value)
    if use_cache:
        ck = (f"products:{category_id}:{supplier_id}:{min_price}:{max_price}:{is_available}:{promo_only}:"
              f"{sort_by}:{sort_order}:{limit}:{lang}:{canonical_city(city) if city else ''}:{deliverable_only}")
        cached = await cache_get(ck)
        if cached: return await _with_delivery(session, cached, city)
    rows = (await session.execute(q.order_by(*order).offset(skip).limit(limit))).scalars().all()
    result = await _enrich(session, rows, lang)
    if use_cache:
        await cache_set(ck, result, CACHE_TTL["product_list"])
    return await _with_delivery(session, result, city)

async def _get_product_or_404(session: AsyncSession, product_id: str) -> Product:
    pid = parse_uuid(product_id)
    product = await session.get(Product, pid) if pid else None
    if not product: raise HTTPException(404, "Produit non trouvé")
    return product

def _visible_to(product: Product, u: Optional[dict]) -> bool:
    """Un produit non approuvé n'est visible que de son fournisseur et des admins."""
    if product.is_approved:
        return True
    return bool(u) and (u.get("id") == str(product.supplier_id) or u.get("user_type") == "admin")

@router.get("/{product_id}", response_model=ProductResponse)
@limiter.limit("100/minute")
async def get_product(request: Request, product_id: str, city: Optional[str] = None,
                      u: dict = Depends(get_current_user_optional), session: AsyncSession = Depends(get_session)):
    lang = _get_lang(request)
    ck = f"product:{product_id}:{lang}"
    cached = await cache_get(ck)
    if not cached:
        product = await _get_product_or_404(session, product_id)
        if not _visible_to(product, u):
            raise HTTPException(404, "Produit non trouvé")
        cached = (await _enrich(session, [product], lang))[0]
        if product.is_approved:  # ne jamais mettre en cache public un produit non approuvé
            await cache_set(ck, cached, CACHE_TTL["product"])
    if u:
        await session.execute(
            pg_insert(ProductView).values(user_id=parse_uuid(u["id"]), product_id=parse_uuid(cached["id"]))
            .on_conflict_do_update(index_elements=["user_id", "product_id"], set_={"viewed_at": func.now()}))
        await session.commit()
    return (await _with_delivery(session, [cached], city.strip()[:80] if city and city.strip() else None))[0]

@router.get("/{product_id}/sheet")
@limiter.limit("20/minute")
async def get_product_sheet(request: Request, product_id: str, u: dict = Depends(get_current_user_optional),
                            session: AsyncSession = Depends(get_session)):
    product_row = await _get_product_or_404(session, product_id)
    if not _visible_to(product_row, u):
        raise HTTPException(404, "Produit non trouvé")
    product = row_to_dict(product_row)
    cat = await session.get(Category, product_row.category_id) if product_row.category_id else None
    product["category_name"] = cat.name if cat else None
    product["category_name_en"] = cat.name_en if cat else None
    sup_row = await session.get(User, product_row.supplier_id)
    supplier = row_to_dict(sup_row, exclude=("password_hash", "email_verification_token",
                                             "password_reset_token", "email_change_token")) if sup_row else {}
    # Identité réelle du fournisseur jamais révélée, même après commande : identifiant anonyme seulement
    pdf_bytes = await generate_product_pdf(product, supplier, False)
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", product.get("name",""))[:40]
    fname = f"AfriSupply_{safe}_{product['id'][:8].upper()}.pdf"
    return Response(content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'})

MAX_PRODUCT_IMAGES = 10


_store_standard = store_standard_image


def _with_variants(urls: list[str]) -> list[str]:
    return [y for x in urls for y in ({x, thumb_of(x)})]

async def _upload_images(images: List[UploadFile], owner_id: str, strict: bool) -> list[str]:
    if len(images) > MAX_PRODUCT_IMAGES:
        raise HTTPException(400, f"Maximum {MAX_PRODUCT_IMAGES} images")
    urls = []
    for img in images:
        if not (img.content_type and img.content_type.startswith("image/")):
            continue
        content = await img.read()
        try:
            # Toutes les photos au même format : carré 1200 px, fond blanc, WebP (services/media_standard.py)
            urls.append(await _store_standard(content, owner_id))
        except ValueError as e:
            if strict: raise HTTPException(400, str(e))
            # en édition : on ignore une image invalide
        except StorageError as e:
            await delete_public(urls)
            raise HTTPException(502, str(e))
    return urls

class VideoUploadIn(BaseModel):
    filename: str = Field(..., max_length=200)
    size: int = Field(..., gt=0)
    duration: float = Field(..., gt=0)


async def _attach_videos(raw: str, posters: List[UploadFile], owner_id: str) -> list[dict]:
    """Vidéos envoyées par le navigateur (URL signée) → [{url, poster, duration}].
    `raw` : JSON [{url, duration}] ; `posters` : une image de couverture par vidéo, dans le même ordre."""
    try: items = json.loads(raw or "[]")
    except (json.JSONDecodeError, ValueError): raise HTTPException(400, "Liste de vidéos illisible")
    if not isinstance(items, list): raise HTTPException(400, "Liste de vidéos illisible")
    if len(items) > VIDEO_MAX_PER_PRODUCT: raise HTTPException(400, f"Maximum {VIDEO_MAX_PER_PRODUCT} vidéos")
    if len(posters) != len(items): raise HTTPException(400, "Chaque vidéo doit avoir son image de couverture")
    out: list[dict] = []
    for item, poster in zip(items, posters):
        url, duration = (item or {}).get("url"), (item or {}).get("duration")
        try:
            duration = float(duration)
        except (TypeError, ValueError):
            raise HTTPException(400, "Durée de vidéo manquante")
        if not 0 < duration <= VIDEO_MAX_SECONDS + 0.5:
            raise HTTPException(400, f"Vidéo de {VIDEO_MAX_SECONDS} secondes maximum")
        try:
            await check_product_video(url, owner_id, VIDEO_MAX_BYTES)
            poster_url = await _store_standard(await poster.read(), owner_id)
        except ValueError as e:
            raise HTTPException(400, str(e))
        except StorageError as e:
            raise HTTPException(502, str(e))
        out.append({"url": url, "poster": poster_url, "duration": round(duration, 1)})
    return out


def _video_files(videos: list[dict]) -> list[str]:
    return [x for v in videos or [] for x in (v.get("url"), v.get("poster")) if x]


@router.post("/videos/upload-url")
@limiter.limit("20/minute")
async def video_upload_url(request: Request, body: VideoUploadIn, u: dict = Depends(require_onboarding_supplier)):
    """Prépare l'envoi direct d'une vidéo produit au stockage (règles : services/media_standard.py)."""
    ext = Path(body.filename).suffix.lower()
    if ext not in VIDEO_TYPES: raise HTTPException(400, "Format accepté : MP4, WebM ou MOV")
    if body.size > VIDEO_MAX_BYTES: raise HTTPException(400, f"Vidéo trop volumineuse (max {VIDEO_MAX_BYTES // (1024 * 1024)} Mo)")
    if body.duration > VIDEO_MAX_SECONDS + 0.5: raise HTTPException(400, f"Vidéo de {VIDEO_MAX_SECONDS} secondes maximum")
    try:
        return await signed_video_upload(u["id"], f"{uuid.uuid4()}{ext}")
    except StorageError as e:
        raise HTTPException(503, str(e))


async def _delete_unused_images(session: AsyncSession, urls: list[str]) -> None:
    """Supprime du stockage les images qui ne sont plus référencées. Une ligne de commande
    garde l'image en vignette (historique d'achat) : celles-là restent."""
    if not urls: return
    used = set((await session.execute(select(OrderItem.product_image).where(
        OrderItem.product_image.in_(urls)))).scalars())
    await delete_public(_with_variants([x for x in urls if x not in used]))

async def _check_category(session: AsyncSession, category_id: str) -> uuid.UUID:
    cid = parse_uuid(category_id)
    if not cid or not await session.get(Category, cid):
        raise HTTPException(400, "Catégorie inconnue")
    return cid

MAX_PRODUCT_DOCS = 5

def _parse_dt(raw: Optional[str], label: str) -> Optional[datetime]:
    if not raw: return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, f"Date invalide : {label}")
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def promo_reference(product: Product) -> Decimal:
    """Prix de référence d'une promotion (F3.2) : après une hausse de moins de 30 jours, l'ancien prix,
    pour qu'on ne puisse pas gonfler un prix puis afficher une fausse remise."""
    raised = product.price_raised_at
    if raised and product.reference_price is not None and raised > datetime.now(timezone.utc) - timedelta(days=30):
        return min(Decimal(product.reference_price), Decimal(product.price))
    return Decimal(product.price)


def _track_price_raise(product: Product, old: Decimal, new: Decimal) -> None:
    if new <= old:
        return
    recent = product.price_raised_at and product.price_raised_at > datetime.now(timezone.utc) - timedelta(days=30)
    if not recent:
        product.reference_price, product.price_raised_at = old, datetime.now(timezone.utc)


def _apply_extras(product: Product, *, lead_time_days, price_tiers, norms, promo_price, promo_starts_at,
                  promo_ends_at, clear_promo: bool = False) -> None:
    """Champs de la fiche B2B : délai, paliers de prix, normes, promotion datée (gratuite)."""
    if lead_time_days is not None: product.lead_time_days = lead_time_days
    if norms is not None: product.norms = sanitize(norms, 500) or None
    if price_tiers is not None:
        try:
            raw = json.loads(price_tiers or "[]")
            product.price_tiers = clean_tiers(raw, Decimal(product.price), product.min_order_quantity or 1)
        except (json.JSONDecodeError, ValueError) as e:
            raise HTTPException(400, str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError)
                                else "Paliers de prix illisibles")
    if clear_promo:
        product.promo_price = product.promo_starts_at = product.promo_ends_at = None
    elif promo_price is not None:
        start, end = _parse_dt(promo_starts_at, "début de promotion"), _parse_dt(promo_ends_at, "fin de promotion")
        if not start or not end or end <= start:
            raise HTTPException(400, "Une promotion a une date de début et une date de fin")
        if (end - start).days > 60: raise HTTPException(400, "Promotion de 60 jours maximum")
        ref = promo_reference(product)
        if Decimal(str(promo_price)) >= ref:
            raise HTTPException(400, "Le prix promotionnel doit être inférieur au prix normal" if ref == Decimal(product.price)
                                else f"Prix relevé il y a moins de 30 jours : la promotion doit être sous l'ancien prix ({ref:.0f} FCFA)")
        product.promo_price, product.promo_starts_at, product.promo_ends_at = Decimal(str(promo_price)), start, end

async def _upload_docs(docs: List[UploadFile], owner_id: str) -> list[str]:
    if len(docs) > MAX_PRODUCT_DOCS: raise HTTPException(400, f"Maximum {MAX_PRODUCT_DOCS} documents")
    refs = []
    for d in docs:
        try:
            refs.append(await upload_document(await d.read(), d.filename or "document.pdf", owner_id))
        except ValueError as e:
            raise HTTPException(400, str(e))
        except StorageError as e:
            raise HTTPException(502, str(e))
    return refs

@router.post("", response_model=ProductResponse)
@limiter.limit("20/minute")
async def create_product(request: Request,
    name: str=Form(...), description: str=Form(""), price: float=Form(..., ge=0),
    unit: str=Form("unité"), min_order_quantity: int=Form(1, ge=1), stock_quantity: int=Form(0, ge=0),
    category_id: str=Form(...), specifications: str=Form("{}"), is_available: bool=Form(True),
    lead_time_days: int=Form(3, ge=0, le=90), price_tiers: str=Form("[]"), norms: str=Form(""),
    promo_price: Optional[float]=Form(None, ge=0), promo_starts_at: Optional[str]=Form(None),
    promo_ends_at: Optional[str]=Form(None), documents: List[UploadFile]=File([]),
    images: List[UploadFile]=File([]), videos: str=Form("[]"), video_posters: List[UploadFile]=File([]),
    u: dict=Depends(require_onboarding_supplier),
    session: AsyncSession = Depends(get_session)):
    cid = await _check_category(session, category_id)
    image_urls = await _upload_images(images, u["id"], strict=True)
    video_items = await _attach_videos(videos, video_posters, u["id"])
    try: specs = json.loads(specifications)
    except (json.JSONDecodeError, ValueError): specs = {}
    product = Product(
        name=sanitize(name, 200), description=sanitize(description, 5000),
        price=Decimal(str(price)), unit=unit, min_order_quantity=min_order_quantity,
        stock_quantity=stock_quantity, category_id=cid, specifications=specs if isinstance(specs, dict) else {},
        images=image_urls, videos=video_items, is_available=is_available, is_approved=False,
        supplier_id=parse_uuid(u["id"]))
    _apply_extras(product, lead_time_days=lead_time_days, price_tiers=price_tiers, norms=norms,
                  promo_price=promo_price, promo_starts_at=promo_starts_at, promo_ends_at=promo_ends_at)
    product.documents = await _upload_docs(documents, u["id"])
    session.add(product)
    await session.commit()
    await session.refresh(product)
    await cache_del_pattern("popular:*")
    return (await _enrich(session, [product], _get_lang(request)))[0]

@router.put("/{product_id}", response_model=ProductResponse)
@limiter.limit("20/minute")
async def update_product(request: Request, product_id: str,
    name: Optional[str]=Form(None), description: Optional[str]=Form(None),
    price: Optional[float]=Form(None, ge=0), unit: Optional[str]=Form(None),
    min_order_quantity: Optional[int]=Form(None, ge=1), stock_quantity: Optional[int]=Form(None, ge=0),
    category_id: Optional[str]=Form(None), specifications: Optional[str]=Form(None),
    is_available: Optional[bool]=Form(None), existing_images: str=Form("[]"),
    lead_time_days: Optional[int]=Form(None, ge=0, le=90), price_tiers: Optional[str]=Form(None),
    norms: Optional[str]=Form(None), promo_price: Optional[float]=Form(None, ge=0),
    promo_starts_at: Optional[str]=Form(None), promo_ends_at: Optional[str]=Form(None),
    clear_promo: bool=Form(False), existing_documents: Optional[str]=Form(None),
    documents: List[UploadFile]=File([]), existing_videos: Optional[str]=Form(None),
    videos: str=Form("[]"), video_posters: List[UploadFile]=File([]),
    images: List[UploadFile]=File([]), u: dict=Depends(get_current_user),
    session: AsyncSession = Depends(get_session)):
    product = await _get_product_or_404(session, product_id)
    if str(product.supplier_id) != u["id"]: raise HTTPException(403, "Accès refusé")
    try: existing = json.loads(existing_images)
    except (json.JSONDecodeError, ValueError): existing = []
    # seules les images déjà attachées à ce produit peuvent être conservées
    existing = [x for x in existing if isinstance(x, str) and x in (product.images or [])]
    new_urls = await _upload_images(images, u["id"], strict=False)
    new_videos = await _attach_videos(videos, video_posters, u["id"])
    # F2.8 : stock, prix, disponibilité et promotion se modifient sans nouvelle revue ;
    # le contenu de la fiche (nom, description, famille, caractéristiques, photos) repasse en revue.
    before = (product.name, product.description, product.category_id, product.specifications, product.norms,
              list(product.images or []), list(product.documents or []), list(product.videos or []))
    old_price = Decimal(product.price)
    if name: product.name = sanitize(name, 200)
    if description is not None: product.description = sanitize(description, 5000)
    if price is not None:
        product.price = Decimal(str(price))
        _track_price_raise(product, old_price, Decimal(product.price))
    if unit: product.unit = unit
    if min_order_quantity is not None: product.min_order_quantity = min_order_quantity
    if stock_quantity is not None: product.stock_quantity = stock_quantity
    if category_id: product.category_id = await _check_category(session, category_id)
    if specifications:
        try:
            specs = json.loads(specifications)
            if isinstance(specs, dict): product.specifications = specs
        except (json.JSONDecodeError, ValueError): pass
    if is_available is not None:
        if is_available and product.is_hidden:
            raise HTTPException(403, "Produit masqué par l'administration : contactez le support")
        product.is_available = is_available
    _apply_extras(product, lead_time_days=lead_time_days, price_tiers=price_tiers, norms=norms,
                  promo_price=promo_price, promo_starts_at=promo_starts_at, promo_ends_at=promo_ends_at,
                  clear_promo=clear_promo)
    if existing_documents is not None or documents:
        try: keep = json.loads(existing_documents or "[]")
        except (json.JSONDecodeError, ValueError): keep = []
        keep = [x for x in keep if isinstance(x, str) and x in (product.documents or [])]
        product.documents = (keep + await _upload_docs(documents, u["id"]))[:MAX_PRODUCT_DOCS]
    if product.is_approved and price is not None and product.price_tiers:
        # Prix de base modifié : les paliers doivent rester sous le nouveau prix
        try: product.price_tiers = clean_tiers(product.price_tiers, Decimal(product.price), product.min_order_quantity)
        except ValueError: product.price_tiers = []
    removed: list[str] = []
    if existing or new_urls:
        removed = [x for x in (product.images or []) if x not in existing]
        product.images = existing + new_urls
    if existing_videos is not None or new_videos:
        try: keep_urls = json.loads(existing_videos or "[]")
        except (json.JSONDecodeError, ValueError): keep_urls = []
        kept = [v for v in (product.videos or []) if v.get("url") in keep_urls]
        if len(kept) + len(new_videos) > VIDEO_MAX_PER_PRODUCT:
            await delete_public(_video_files(new_videos))
            raise HTTPException(400, f"Maximum {VIDEO_MAX_PER_PRODUCT} vidéos")
        removed += _video_files([v for v in (product.videos or []) if v not in kept])
        product.videos = kept + new_videos
    after = (product.name, product.description, product.category_id, product.specifications, product.norms,
             list(product.images or []), list(product.documents or []), list(product.videos or []))
    if product.is_approved and after != before:
        product.is_approved, product.reject_reason = False, None
    await session.commit()
    await session.refresh(product)
    await _delete_unused_images(session, removed)  # après le commit
    await cache_del_pattern(f"product:{product_id}:*")
    await cache_del_pattern("popular:*")
    return (await _enrich(session, [product], _get_lang(request)))[0]

@router.delete("/{product_id}")
async def delete_product(product_id: str, u: dict=Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    product = await _get_product_or_404(session, product_id)
    if str(product.supplier_id) != u["id"]: raise HTTPException(403, "Accès refusé")
    # Les lignes de commande gardent leur instantané (product_id → NULL), panier/favoris suivent.
    images = list(product.images or []) + _video_files(product.videos)
    await session.delete(product)
    await session.commit()
    await _delete_unused_images(session, images)
    await cache_del_pattern(f"product:{product_id}:*")
    await cache_del_pattern("popular:*")
    return {"message": "Produit supprimé"}

@router.get("/{product_id}/reviews")
async def get_product_reviews(product_id: str, skip: int=0, limit: int=10,
                              session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    if not pid: return []
    rows = (await session.execute(select(Review).where(Review.product_id == pid)
            .order_by(Review.created_at.desc()).offset(max(0, skip)).limit(max(1, min(limit, 50))))).scalars().all()
    return [row_to_dict(r) for r in rows]


class _ReportIn(BaseModel):
    reason: str = Field(..., pattern="^(counterfeit|misleading|prohibited|price|other)$")
    details: str = Field("", max_length=1000)

@router.post("/{product_id}/report")
@limiter.limit("10/hour")
async def report_product(request: Request, product_id: str, data: _ReportIn, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    """Signalement d'un produit (contrefaçon, annonce trompeuse, produit interdit…) : un par personne."""
    product = await _get_product_or_404(session, product_id)
    if str(product.supplier_id) == u["id"]: raise HTTPException(400, "Vous ne pouvez pas signaler votre produit")
    stmt = pg_insert(ProductReport).values(product_id=product.id, reporter_id=parse_uuid(u["id"]),
        reason=data.reason, details=sanitize(data.details, 1000)).on_conflict_do_nothing(
        index_elements=["product_id", "reporter_id"])
    if (await session.execute(stmt)).rowcount == 0:
        raise HTTPException(400, "Vous avez déjà signalé ce produit")
    await session.commit()
    return {"message": "Signalement envoyé, merci. L'équipe AfriSupply va l'examiner."}
