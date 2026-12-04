from fastapi import APIRouter, Depends, HTTPException, Query, Request
from typing import Optional
from decimal import Decimal
import re

from sqlalchemy import Numeric, cast, false, func, literal, select, union_all
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from services.kyc_service import NIU_RE, normalize_nui
from routers.auth import sanitize

from datetime import datetime, timedelta, timezone

from db.models import (BypassAttempt, Category, DeliveryRate, Dispute, Order, Product, Quotation, RFQ,
                       ProductView, QuotationLine, RFQInvitation, Review, Storefront, SupplierRating, User)
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, get_current_user_optional, require_supplier, require_active_supplier
from models.common import SupplierRating as SupplierRatingIn
from models.storefront import StorefrontUpdate
from routers.products import _enrich, _like_escape
from services.cache_service import cache_get, cache_set, cache_del, CACHE_TTL
from services.badge_service import calculate_badges, BADGE_META
from services.bypass_service import generate_anonymous_id, localize_anonymous_id

router = APIRouter(tags=["suppliers"])

def _get_lang(request) -> str:
    """Extrait la langue depuis Accept-Language (ex: 'en-US,en;q=0.9' → 'en')."""
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

def _all_ratings():
    """Avis produits + notes fournisseur, sous une forme commune (supplier_id, rating)."""
    return union_all(
        select(Review.supplier_id.label("supplier_id"), cast(Review.rating, Numeric).label("rating")),
        select(SupplierRating.supplier_id, cast(SupplierRating.rating, Numeric)),
    ).subquery()

async def _rating_stats(session: AsyncSession, sids: list) -> dict:
    if not sids: return {}
    r = _all_ratings()
    rows = (await session.execute(select(r.c.supplier_id, func.avg(r.c.rating), func.count())
            .where(r.c.supplier_id.in_(sids)).group_by(r.c.supplier_id))).all()
    return {sid: (round(float(avg), 1), n) for sid, avg, n in rows}

def _counts(*conds):
    return select(func.count()).where(*conds).scalar_subquery()

async def _enrich_supplier(session: AsyncSession, s: User, include_contact: bool = False, lang: str = "fr") -> dict:
    """Enrich supplier — NEVER expose personal info unless include_contact=True."""
    prod_count, order_count = (await session.execute(select(
        _counts(Product.supplier_id == s.id, Product.is_available.is_(True), Product.is_approved.is_(True)),
        _counts(Order.supplier_id == s.id, Order.status.in_(("delivered", "completed")))))).one()
    avg, n = (await _rating_stats(session, [s.id])).get(s.id, (0.0, 0))
    badges = await calculate_badges(str(s.id), session)
    _anon = localize_anonymous_id(s.anonymous_id or generate_anonymous_id(str(s.id)), lang)
    created = s.created_at.isoformat() if s.created_at else None
    result = {
        "id": str(s.id),
        "company_name": _anon,
        "country": s.country, "city": s.city,
        "user_type": "supplier",
        "account_status": s.account_status,
        # Fields matching frontend expectations
        "product_count": prod_count, "products_count": prod_count,
        "review_count": n, "rating_count": n,
        "avg_rating": avg, "rating": avg,
        "orders_completed": order_count,
        "member_since": created,
        "badges": badges,
        "badge_details": [BADGE_META.get(b, {}) for b in badges],
        "created_at": created,
        # NUI + RC sont des identifiants légaux d'entreprise — publics
        "nui": s.nui or None,
        "rc_number": s.rc_number or None,
    }
    # NEVER expose personal info publicly — company_name revealed only after payment unlock
    if not include_contact:
        result["full_name"] = _anon
        result["phone"] = None
        result["email"] = None
    else:
        result["company_name"] = s.company_name or result["company_name"]
        result["full_name"] = s.full_name
    return result

async def _get_supplier(session: AsyncSession, supplier_id: str, active_only: bool = False) -> User | None:
    sid = parse_uuid(supplier_id)
    if not sid: return None
    q = select(User).where(User.id == sid, User.user_type == "supplier")
    if active_only: q = q.where(User.account_status == "active")
    return (await session.execute(q)).scalar_one_or_none()

# ── Self-service supplier endpoints ─────────────────────────────────────────
@router.get("/supplier/products")
async def get_my_products(request: Request, u: dict = Depends(require_supplier), skip: int = Query(0, ge=0),
                          limit: int = Query(50, ge=1, le=200), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Product).where(Product.supplier_id == parse_uuid(u["id"]))
            .order_by(Product.created_at.desc()).offset(skip).limit(limit))).scalars().all()
    return await _enrich(session, list(rows), _get_lang(request))

@router.get("/supplier/stats")
async def get_my_stats(u: dict = Depends(require_supplier), session: AsyncSession = Depends(get_session)):
    sid = parse_uuid(u["id"])
    cache_key = f"supplier_stats:{sid}"
    cached = await cache_get(cache_key)
    if cached: return cached
    o = (await session.execute(select(
        func.count(),
        func.count().filter(Order.status == "pending"),
        func.count().filter(Order.status.in_(("delivered", "completed"))),
        func.coalesce(func.sum(Order.total).filter(Order.payment_status == "paid"), 0),
    ).where(Order.supplier_id == sid))).one()
    r = (await session.execute(select(func.count(), func.count().filter(RFQ.status == "open"))
                               .where(RFQ.supplier_id == sid))).one()
    products = (await session.execute(select(func.count()).select_from(Product)
                                      .where(Product.supplier_id == sid))).scalar_one()
    result = {"products_count": products,
        "total_orders": o[0], "pending_orders": o[1], "completed_orders": o[2], "total_revenue": float(o[3]),
        "total_rfqs": r[0], "pending_rfqs": r[1]}
    await cache_set(cache_key, result, 60)
    return result

# Seuils de la page performance (F6.4) : au-dessus de "good" le fournisseur est bien placé,
# sous "warn" il risque de perdre des badges et de la visibilité.
_PERF_TARGETS = {
    "acceptance_rate":   {"good": 90, "warn": 75, "higher_is_better": True},
    "on_time_rate":      {"good": 95, "warn": 85, "higher_is_better": True},
    "cancel_rate":       {"good": 2,  "warn": 5,  "higher_is_better": False},
    "dispute_rate":      {"good": 1,  "warn": 3,  "higher_is_better": False},
    "rfq_response_rate": {"good": 70, "warn": 40, "higher_is_better": True},
    "quote_win_rate":    {"good": 30, "warn": 15, "higher_is_better": True},
}


def _pct(num, den):
    return round(100 * num / den, 1) if den else None


@router.get("/supplier/performance")
async def get_my_performance(days: int = Query(90, ge=7, le=365), u: dict = Depends(require_supplier),
                             session: AsyncSession = Depends(get_session)):
    """Indicateurs de service du fournisseur sur la période, avec seuils et conseil par indicateur."""
    sid = parse_uuid(u["id"])
    since = datetime.now(timezone.utc) - timedelta(days=days)
    o = (await session.execute(select(
        func.count(),
        func.count().filter(Order.accepted_at.is_not(None)),
        func.count().filter(Order.cancelled_by == "supplier"),
        func.count().filter(Order.shipped_at.is_not(None)),
        func.count().filter(Order.shipped_at.is_not(None), Order.ship_by.is_not(None),
                            Order.shipped_at <= Order.ship_by),
        func.count().filter(Order.shipped_at.is_not(None), Order.ship_by.is_not(None)),
        func.percentile_cont(0.5).within_group(
            func.extract("epoch", Order.accepted_at - Order.created_at) / 3600).filter(Order.accepted_at.is_not(None)),
        func.count(func.distinct(Order.buyer_id)),
    ).where(Order.supplier_id == sid, Order.created_at >= since))).one()
    total, accepted, cancelled, shipped, on_time, with_deadline, accept_hours, buyers = o
    repeat = (await session.execute(select(func.count()).select_from(
        select(Order.buyer_id).where(Order.supplier_id == sid, Order.created_at >= since)
        .group_by(Order.buyer_id).having(func.count() > 1).subquery()))).scalar_one()
    disputes = (await session.execute(select(func.count()).select_from(Dispute)
                                      .where(Dispute.supplier_id == sid, Dispute.created_at >= since))).scalar_one()
    answered = select(Quotation.id).where(Quotation.rfq_id == RFQInvitation.rfq_id,
                                          Quotation.supplier_id == RFQInvitation.supplier_id).exists()
    inv = (await session.execute(select(func.count(), func.count().filter(answered | RFQInvitation.declined_at.is_not(None)))
                                 .where(RFQInvitation.supplier_id == sid, RFQInvitation.created_at >= since))).one()
    rating, reviews = (await session.execute(select(func.avg(Review.rating), func.count())
                                             .where(Review.supplier_id == sid, Review.created_at >= since))).one()
    # Devis gagnés : devis accepté, ou au moins un lot attribué (appel d'offres par lots)
    won = (Quotation.status == "accepted") | select(QuotationLine.id).where(
        QuotationLine.quotation_id == Quotation.id, QuotationLine.awarded.is_(True)).exists()
    quotes = (await session.execute(select(func.count(), func.count().filter(won),
                                           func.count().filter(Quotation.status != "pending"))
                                    .where(Quotation.supplier_id == sid, Quotation.created_at >= since))).one()
    viewers, viewed_products = (await session.execute(
        select(func.count(), func.count(func.distinct(ProductView.product_id)))
        .select_from(ProductView).join(Product, Product.id == ProductView.product_id)
        .where(Product.supplier_id == sid, ProductView.viewed_at >= since))).one()
    values = {
        "acceptance_rate": _pct(accepted, total),
        "on_time_rate": _pct(on_time, with_deadline),
        "cancel_rate": _pct(cancelled, total),
        "dispute_rate": _pct(disputes, total),
        "rfq_response_rate": _pct(inv[1], inv[0]),
        "quote_win_rate": _pct(quotes[1], quotes[2]),
    }
    indicators = []
    for key, v in values.items():
        t = _PERF_TARGETS[key]
        if v is None: level = "none"
        elif t["higher_is_better"]: level = "good" if v >= t["good"] else "warn" if v >= t["warn"] else "bad"
        else: level = "good" if v <= t["good"] else "warn" if v <= t["warn"] else "bad"
        indicators.append({"key": key, "value": v, "target": t["good"], "higher_is_better": t["higher_is_better"],
                           "level": level})
    return {"days": days, "orders": total, "shipped": shipped, "buyers": buyers,
            "repeat_buyer_rate": _pct(repeat, buyers),
            "median_accept_hours": round(float(accept_hours), 1) if accept_hours is not None else None,
            "rating": round(float(rating), 2) if rating is not None else None, "reviews": reviews,
            "rfq_invitations": inv[0], "quotes_sent": quotes[0], "quotes_won": quotes[1],
            "product_views": viewers, "viewed_products": viewed_products,
            "views_to_orders": _pct(total, viewers), "indicators": indicators}


# ── Contact unlock status ────────────────────────────────────────────────────
@router.get("/contacts/{partner_id}/unlock-status")
async def get_unlock_status(partner_id: str, u: dict = Depends(get_current_user),
                            session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(partner_id)
    partner = await session.get(User, pid) if pid else None
    if not partner: raise HTTPException(404, "Partenaire introuvable")
    has_transaction = (await session.execute(select(Order.id).where(
        Order.buyer_id == parse_uuid(u["id"]), Order.supplier_id == pid,
        Order.payment_status == "paid").limit(1))).first() is not None
    # STRICT: NEVER expose personal info — only confirm transaction exists
    return {"has_transaction": has_transaction, "partner_id": partner_id,
        "partner_name": generate_anonymous_id(partner_id),
        "partner_country": partner.country,
        "message": "Utilisez la messagerie AfriSupply pour communiquer." if has_transaction else "Finalisez une commande pour accéder à la messagerie."}

# ── Bypass self-history (admin only) ────────────────────────────────────────
@router.get("/bypass-attempts/mine")
async def get_bypass_mine(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    if u.get("user_type") != "admin": raise HTTPException(403, "Admins uniquement")
    rows = (await session.execute(select(BypassAttempt).order_by(BypassAttempt.created_at.desc())
                                  .limit(50))).scalars().all()
    return [row_to_dict(b) for b in rows]

# ── Public supplier endpoints ────────────────────────────────────────────────
@router.get("/suppliers")
async def get_suppliers(request: Request, category: Optional[str] = None, country: Optional[str] = None,
    search: Optional[str] = None, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session)):
    """Une requête pour la liste + une pour les notes : pas de N+1."""
    lang = _get_lang(request)
    ck = f"suppliers_list:{category or ''}:{country or ''}:{search or ''}:{skip}:{limit}:{lang}"
    if not search:  # don't cache search results — too varied
        cached = await cache_get(ck)
        if cached: return cached
    conds = [User.user_type == "supplier", User.account_status == "active"]
    if category:
        # Fournisseurs ayant au moins un produit publié dans la catégorie
        cid = parse_uuid(category)
        conds.append(select(Product.id).where(
            Product.supplier_id == User.id, Product.category_id == cid if cid else false(),
            Product.is_approved.is_(True), Product.is_available.is_(True)).exists())
    if country: conds.append(User.country == country)
    if search:
        conds.append(User.company_name.ilike(f"%{_like_escape(search.strip()[:100])}%", escape="\\"))
    q = select(
        User.id, User.anonymous_id, User.country, User.city, User.created_at,
        _counts(Product.supplier_id == User.id, Product.is_available.is_(True), Product.is_approved.is_(True)),
        _counts(Order.supplier_id == User.id, Order.status.in_(("delivered", "completed"))),
    ).where(*conds).order_by(User.created_at.desc()).offset(skip).limit(limit)
    rows = (await session.execute(q)).all()
    stats = await _rating_stats(session, [r[0] for r in rows])
    out = []
    for sid, anon_id, ctry, city, created, n_prod, n_orders in rows:
        anon = localize_anonymous_id(anon_id or generate_anonymous_id(str(sid)), lang)
        avg, n = stats.get(sid, (0.0, 0))
        out.append({"id": str(sid), "company_name": anon, "full_name": anon, "country": ctry, "city": city,
                    "created_at": created.isoformat() if created else None,
                    "products_count": n_prod, "product_count": n_prod, "orders_completed": n_orders,
                    "rating": avg, "rating_count": n})
    if not search:
        await cache_set(ck, out, CACHE_TTL["supplier_list"])
    return out

@router.get("/suppliers/{supplier_id}/profile")
@router.get("/suppliers/{supplier_id}")
async def get_supplier(supplier_id: str, request: Request, u: dict = Depends(get_current_user_optional),
                       session: AsyncSession = Depends(get_session)):
    lang = _get_lang(request)
    cache_key = f"supplier:{supplier_id}:{lang}"
    cached = await cache_get(cache_key)
    if cached: return cached
    s = await _get_supplier(session, supplier_id)
    if not s: raise HTTPException(404, "Fournisseur non trouvé")
    enriched = await _enrich_supplier(session, s, lang=lang)
    await cache_set(cache_key, enriched, 60)
    return enriched

@router.get("/suppliers/{supplier_id}/products")
async def get_supplier_products(supplier_id: str, request: Request, skip: int = Query(0, ge=0),
                                limit: int = Query(20, ge=1, le=100), session: AsyncSession = Depends(get_session)):
    sid = parse_uuid(supplier_id)
    if not sid: return []
    rows = (await session.execute(select(Product).where(
        Product.supplier_id == sid, Product.is_available.is_(True), Product.is_approved.is_(True))
        .order_by(Product.created_at.desc()).offset(skip).limit(limit))).scalars().all()
    return await _enrich(session, list(rows), _get_lang(request))

@router.get("/suppliers/{supplier_id}/ratings")
@router.get("/suppliers/{supplier_id}/reviews")
async def get_reviews(supplier_id: str, request: Request, skip: int = Query(0, ge=0),
                      limit: int = Query(10, ge=1, le=50), session: AsyncSession = Depends(get_session)):
    """Avis produits et notes fournisseur, du plus récent au plus ancien. Auteurs anonymisés."""
    sid = parse_uuid(supplier_id)
    if not sid: return []
    lang = _get_lang(request)
    u = union_all(
        select(Review.user_id.label("buyer_id"), cast(Review.rating, Numeric).label("rating"),
               Review.comment.label("comment"), Review.created_at.label("created_at"),
               literal("product").label("kind"), Review.product_id.label("product_id"))
        .where(Review.supplier_id == sid),
        select(SupplierRating.buyer_id, cast(SupplierRating.rating, Numeric), SupplierRating.comment,
               SupplierRating.created_at, literal("supplier"), literal(None).label("product_id"))
        .where(SupplierRating.supplier_id == sid),
    ).subquery()
    rows = (await session.execute(select(u, User.anonymous_id).join(User, User.id == u.c.buyer_id)
            .order_by(u.c.created_at.desc()).offset(skip).limit(limit))).all()
    return [{"supplier_id": supplier_id, "rating": float(r.rating), "comment": r.comment,
             "created_at": r.created_at.isoformat(), "type": r.kind,
             "product_id": str(r.product_id) if r.product_id else None,
             "buyer_name": localize_anonymous_id(r.anonymous_id or generate_anonymous_id(str(r.buyer_id)), lang)}
            for r in rows]

@router.post("/suppliers/{supplier_id}/rate")
async def rate_supplier(supplier_id: str, data: SupplierRatingIn, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    sid, uid = parse_uuid(supplier_id), parse_uuid(u["id"])
    if not 1 <= data.rating <= 5: raise HTTPException(400, "Note entre 1 et 5")
    paid = (await session.execute(select(Order.id).where(Order.buyer_id == uid, Order.supplier_id == sid,
            Order.payment_status == "paid").limit(1))).first() if sid else None
    if not paid:
        raise HTTPException(403, "Commande payée requise")
    rating = Decimal(str(data.rating)).quantize(Decimal("0.1"))
    comment = (data.comment or "")[:500]
    stmt = pg_insert(SupplierRating).values(supplier_id=sid, buyer_id=uid, rating=rating, comment=comment)
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[SupplierRating.supplier_id, SupplierRating.buyer_id],
        set_={"rating": rating, "comment": comment}))
    await session.commit()
    for lang in ("fr", "en"):
        await cache_del(f"supplier:{supplier_id}:{lang}")
    return {"message": "Avis soumis"}

# ── Supplier profile update (NUI + RC) ──────────────────────────────────────
@router.put("/supplier/profile")
async def update_supplier_profile(data: dict, u: dict = Depends(require_supplier),
                                  session: AsyncSession = Depends(get_session)):
    """Supplier updates their NUI and RC number for identity_verified badge."""
    allowed = {}
    if "nui" in data:
        nui = normalize_nui(str(data["nui"])[:50])
        if not nui or not NIU_RE.match(nui):
            raise HTTPException(400, "NIU invalide : une lettre, 12 chiffres puis une lettre (ex. M012345678901A)")
        if await session.scalar(select(User.id).where(func.upper(User.nui) == nui, User.id != parse_uuid(u["id"]),
                                                      User.deleted_at.is_(None))):
            raise HTTPException(409, "Ce NIU est déjà utilisé par un autre compte : contactez le support")
        allowed["nui"] = nui
    if "capacity" in data:
        allowed["capacity"] = sanitize(str(data["capacity"] or ""), 300) or None
    if "rc_number" in data:
        rc = str(data["rc_number"]).strip()[:100]
        if not re.match(r'^[A-Z0-9\-\/\s]+$', rc, re.IGNORECASE):
            raise HTTPException(400, "Numéro RC invalide")
        allowed["rc_number"] = rc
    if "vat_registered" in data:
        allowed["vat_registered"] = bool(data["vat_registered"])
    if "product_families" in data:
        ids = [parse_uuid(x) for x in (data["product_families"] or [])][:20]
        if any(i is None for i in ids): raise HTTPException(400, "Famille inconnue")
        known = set((await session.execute(select(Category.id).where(Category.id.in_(ids)))).scalars())
        if len(known) != len(set(ids)): raise HTTPException(400, "Famille inconnue")
        allowed["product_families"] = list(dict.fromkeys(ids))
    if not allowed:
        raise HTTPException(400, "Aucune donnée valide")
    user = await session.get(User, parse_uuid(u["id"]))
    for k, v in allowed.items():
        setattr(user, k, v)
    await session.commit()
    for lang in ("fr", "en"):
        await cache_del(f"supplier:{u['id']}:{lang}")
    await cache_del(f"badges:{u['id']}")
    return {"ok": True}

@router.get("/supplier/onboarding")
async def supplier_onboarding(u: dict = Depends(require_supplier), session: AsyncSession = Depends(get_session)):
    """Où en est le fournisseur : les six étapes avant de vendre, et le statut honnête du dossier."""
    sid = parse_uuid(u["id"])
    user = await session.get(User, sid)
    zones = (await session.execute(select(func.count()).select_from(DeliveryRate)
                                   .where(DeliveryRate.supplier_id == sid))).scalar()
    products = (await session.execute(select(func.count(Product.id)).where(Product.supplier_id == sid))).scalar()
    steps = [
        {"key": "profile", "done": bool(user.company_name and user.city and user.nui and user.rc_number)},
        {"key": "documents", "done": bool(user.company_documents)},
        {"key": "families", "done": bool(user.product_families)},
        {"key": "delivery_zones", "done": zones > 0},
        {"key": "payout", "done": bool(user.payout_details)},
        {"key": "first_product", "done": products > 0},
    ]
    return {"steps": steps, "completed": sum(s["done"] for s in steps), "total": len(steps),
            "account_status": user.account_status, "kyc_note": user.kyc_note,
            "documents_submitted_at": user.documents_submitted_at.isoformat() if user.documents_submitted_at else None,
            "phone_verified": user.phone_verified, "vat_registered": user.vat_registered,
            "nui": user.nui, "rc_number": user.rc_number, "capacity": user.capacity,
            "product_families": [str(x) for x in user.product_families or []]}

# ── Badges ───────────────────────────────────────────────────────────────────
@router.get("/suppliers/{supplier_id}/badges")
async def get_badges(supplier_id: str, session: AsyncSession = Depends(get_session)):
    badges = await calculate_badges(supplier_id, session)
    return {"badges": badges, "details": [BADGE_META.get(b, {}) for b in badges]}

@router.get("/badges/meta")
async def get_badge_meta():
    return BADGE_META

# ── Storefront CRUD ──────────────────────────────────────────────────────────
def _default_slug(user_id: str) -> str:
    # L'identifiant du fournisseur : /store/{slug} sait le résoudre même sans boutique enregistrée
    return str(user_id)

@router.get("/storefront/mine")
async def get_my_storefront(u: dict = Depends(require_active_supplier), session: AsyncSession = Depends(get_session)):
    sf = await session.get(Storefront, parse_uuid(u["id"]))
    badges = await calculate_badges(u["id"], session)
    if not sf:
        return {"supplier_id": u["id"], "slug": _default_slug(u["id"]), "badges": badges}
    return {**row_to_dict(sf), "badges": badges}

@router.put("/storefront/mine")
async def update_my_storefront(data: StorefrontUpdate, u: dict = Depends(require_active_supplier),
                               session: AsyncSession = Depends(get_session)):
    sid = parse_uuid(u["id"])
    update = data.model_dump(exclude_none=True)
    sf = await session.get(Storefront, sid)
    if "slug" in update or not sf:
        slug = re.sub(r"[^a-z0-9-]", "", (update.get("slug") or "").lower().strip())[:50] or _default_slug(u["id"])
        taken = (await session.execute(select(Storefront.supplier_id).where(
            Storefront.slug == slug, Storefront.supplier_id != sid))).first()
        if taken: raise HTTPException(400, "Ce slug est déjà utilisé")
        update["slug"] = slug
    if not sf:
        sf = Storefront(supplier_id=sid, **update)
        session.add(sf)
    else:
        for k, v in update.items():
            setattr(sf, k, v)
    await session.commit()
    await session.refresh(sf)
    return row_to_dict(sf)

# ── Public Storefront (by slug) ─────────────────────────────────────────────
@router.get("/store/{slug}")
async def get_storefront_by_slug(slug: str, request: Request, session: AsyncSession = Depends(get_session)):
    lang = _get_lang(request)
    sf = (await session.execute(select(Storefront).where(Storefront.slug == slug))).scalar_one_or_none()
    if sf:
        sf_dict, supplier = row_to_dict(sf), await _get_supplier(session, str(sf.supplier_id), active_only=True)
    else:
        # Repli : l'identifiant du fournisseur sert de slug
        supplier = await _get_supplier(session, slug, active_only=True)
        sf_dict = {"supplier_id": slug, "slug": slug}
    if not supplier: raise HTTPException(404, "Boutique non trouvée")
    enriched = await _enrich_supplier(session, supplier, include_contact=False, lang=lang)
    products = (await session.execute(select(Product).where(
        Product.supplier_id == supplier.id, Product.is_available.is_(True), Product.is_approved.is_(True))
        .order_by(Product.created_at.desc()).limit(20))).scalars().all()
    return {"storefront": sf_dict, "supplier": enriched, "products": await _enrich(session, list(products), lang)}
