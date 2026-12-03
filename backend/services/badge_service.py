from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import RFQ, Order, Review, TradeAssurance, User
from db.serialize import parse_uuid
from db.session import get_sessionmaker
from services.cache_service import cache_get, cache_set

BADGE_CACHE_TTL = 300  # 5min

async def calculate_badges(supplier_id: str, session: AsyncSession | None = None) -> list[str]:
    """Badges d'un fournisseur. Passer la session de la requête quand il y en a une :
    sinon le calcul ouvre une seconde connexion pendant que la première est tenue."""
    cache_key = f"badges:{supplier_id}"
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    sid = parse_uuid(supplier_id)
    if sid is None:
        return []
    if session is not None:
        badges = await _compute(session, sid)
    else:
        async with get_sessionmaker()() as s:
            badges = await _compute(s, sid)
    if badges is None:
        return []
    await cache_set(cache_key, badges, BADGE_CACHE_TTL)
    return badges


async def _compute(s: AsyncSession, sid) -> list[str] | None:
    user = await s.get(User, sid)
    if not user or user.user_type != "supplier":
        return None

    badges = []

    # 1. Verified Supplier — admin-approved + email verified
    if user.account_status == "active" and user.email_verified:
        badges.append("verified")

    # 2. Documents verified
    if len(user.company_documents or []) >= 2:
        badges.append("docs_verified")

    # 3. Volume — commandes livrées et payées
    orders_completed = (await s.execute(select(func.count()).select_from(Order).where(
        Order.supplier_id == sid, Order.status.in_(("delivered", "completed")),
        Order.payment_status == "paid"))).scalar_one()
    if orders_completed >= 50:
        badges.append("platinum")
    elif orders_completed >= 20:
        badges.append("gold")
    elif orders_completed >= 5:
        badges.append("silver")

    # 4. Top Rated — avg rating >= 4.5 with 10+ reviews
    avg, count = (await s.execute(select(func.avg(Review.rating), func.count())
                                  .where(Review.supplier_id == sid))).one()
    if count >= 10 and avg is not None and avg >= 4.5:
        badges.append("top_rated")

    # 5. Quick Responder — 10+ RFQ ayant reçu un devis
    rfq_total = (await s.execute(select(func.count()).select_from(RFQ).where(
        RFQ.supplier_id == sid, RFQ.status.in_(("quoted", "accepted"))))).scalar_one()
    if rfq_total >= 10:
        badges.append("quick_responder")

    # 6. Trade Assurance
    ta_count = (await s.execute(select(func.count()).select_from(TradeAssurance).where(
        TradeAssurance.supplier_id == sid, TradeAssurance.status == "released"))).scalar_one()
    if ta_count >= 3:
        badges.append("trade_assurance")

    # 7. Identity Verified — NUI + RC renseignés
    if user.nui and user.rc_number:
        badges.append("identity_verified")

    # 8. Certified — badge attribué manuellement par un admin
    if "certified" in (user.admin_badges or []):
        badges.append("certified")
    return badges

BADGE_META = {
    "verified":          {"label": "Fournisseur Vérifié",    "label_en": "Verified Supplier",    "icon": "✓",  "color": "#0ea5e9"},
    "docs_verified":     {"label": "Documents Vérifiés",     "label_en": "Docs Verified",         "icon": "📄", "color": "#6366f1"},
    "identity_verified": {"label": "Identité Vérifiée",      "label_en": "Identity Verified",     "icon": "🪪", "color": "#0d9488"},
    "certified":         {"label": "Certifié AfriSupply",    "label_en": "AfriSupply Certified",  "icon": "🏅", "color": "#dc2626"},
    "gold":              {"label": "Gold Supplier",           "label_en": "Gold Supplier",          "icon": "🥇", "color": "#f59e0b"},
    "silver":            {"label": "Silver Supplier",         "label_en": "Silver Supplier",        "icon": "🥈", "color": "#94a3b8"},
    "platinum":          {"label": "Platinum Supplier",       "label_en": "Platinum Supplier",      "icon": "💎", "color": "#8b5cf6"},
    "top_rated":         {"label": "Top Évalué",              "label_en": "Top Rated",              "icon": "⭐", "color": "#f97316"},
    "quick_responder":   {"label": "Réponse Rapide",          "label_en": "Quick Responder",        "icon": "⚡", "color": "#10b981"},
    "trade_assurance":   {"label": "Trade Assurance",         "label_en": "Trade Assurance",        "icon": "🛡️", "color": "#034168"},
}

# Badges pouvant être attribués manuellement par un admin
ADMIN_ASSIGNABLE_BADGES = ["certified", "docs_verified", "identity_verified"]