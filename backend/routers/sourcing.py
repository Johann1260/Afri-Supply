"""Demandes de devis par lots, envoi express aux fournisseurs qualifiés, sourcing accompagné.

Parcours acheteur : demande en lots → questions des fournisseurs → devis par lot → comparatif
pondéré (prix, délai, note) → attribution lot par lot → une commande par fournisseur retenu,
payée sur AfriSupply comme une commande du panier (séquestre, commission, code de réception).

Les fournisseurs restent anonymes pour l'acheteur jusqu'au paiement (comme partout ailleurs).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (Order, OrderItem, Product, Quotation, QuotationLine, RFQ, RFQInvitation, RFQLot,
                       RFQQuestion, Review, User)
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, require_perm
from services.admin_log_service import log_action
from services.bypass_service import detect_bypass, generate_anonymous_id, localize_anonymous_id
from services.notification_service import add_notification

router = APIRouter(tags=["sourcing"])

EXPRESS_MIN, EXPRESS_MAX = 5, 8


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _lang(request: Request) -> str:
    return (request.headers.get("accept-language") or "fr")[:2].lower()


def _anon(uid, lang: str) -> str:
    return localize_anonymous_id(generate_anonymous_id(str(uid)), lang)


def _no_contacts(*texts: str) -> None:
    from routers.rfq import _check_text_bypass
    _check_text_bypass(*texts)


# ── Schémas ──────────────────────────────────────────────────────────────────
class LotIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    quantity: int = Field(..., gt=0, le=10_000_000)
    unit: str = Field("unité", max_length=40)
    grade: Optional[str] = Field(None, max_length=120)                       # B5.3 nuance / qualité
    certificates: list[str] = Field(default_factory=list, max_length=10)     # B5.3 certificats exigés
    specifications: Optional[str] = Field(None, max_length=5000)
    target_price: Optional[float] = Field(None, ge=0)
    group: Optional[str] = Field(None, max_length=120)                        # nom du lot (plusieurs produits)


class LotRFQCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field("", max_length=5000)
    category_id: Optional[str] = None
    delivery_location: str = Field(..., min_length=2, max_length=200)
    delivery_deadline: Optional[date] = None
    closes_in_days: int = Field(7, ge=1, le=60)
    mode: str = Field("standard", pattern="^(standard|express|accompanied)$")
    lots: list[LotIn] = Field(..., min_length=1, max_length=200)
    attachments: list[str] = Field(default_factory=list, max_length=10)


class QuoteLineIn(BaseModel):
    lot_id: str
    unit_price: float = Field(..., ge=0)
    compliant: bool = True
    note: Optional[str] = Field(None, max_length=1000)


class LotQuoteCreate(BaseModel):
    lines: list[QuoteLineIn] = Field(..., min_length=1, max_length=50)
    delivery_time_days: int = Field(..., ge=0, le=365)
    validity_days: int = Field(15, ge=1, le=120)
    delivery_fee: float = Field(0, ge=0, le=500_000)
    conditions: Optional[str] = Field(None, max_length=2000)


class AwardIn(BaseModel):
    awards: list[dict] = Field(..., min_length=1, max_length=50)  # [{lot_id, quotation_id}]


class TextIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=2000)


def _clean_certs(raw: list[str]) -> list[str]:
    return list(dict.fromkeys(c.strip()[:80] for c in raw if c and c.strip()))[:10]


# ── Accès ────────────────────────────────────────────────────────────────────
async def _rfq(session: AsyncSession, rfq_id: str, lock: bool = False) -> RFQ:
    rid = parse_uuid(rfq_id)
    q = select(RFQ).where(RFQ.id == rid)
    if lock:
        q = q.with_for_update()
    rfq = (await session.execute(q)).scalar_one_or_none() if rid else None
    if not rfq:
        raise HTTPException(404, "Demande non trouvée")
    return rfq


async def _can_quote(session: AsyncSession, rfq: RFQ, u: dict) -> bool:
    if u.get("user_type") != "supplier" or u.get("account_status") != "active":
        return False
    if rfq.rfq_type == "public":
        return True
    if rfq.rfq_type == "private":
        return str(rfq.supplier_id) == u["id"]
    inv = await session.get(RFQInvitation, (rfq.id, parse_uuid(u["id"])))
    return inv is not None and inv.declined_at is None


def _is_buyer(rfq: RFQ, u: dict) -> bool:
    return str(rfq.buyer_id) == u["id"]


# ── Qualification des fournisseurs (express et accompagné) ───────────────────
async def qualified_suppliers(session: AsyncSession, category_id, exclude: set | None = None,
                              limit: int = EXPRESS_MAX) -> list[dict]:
    """Fournisseurs actifs de la famille : déclarée dans leur profil ou présente dans leur catalogue
    approuvé. Classés par note moyenne puis par commandes menées à bien."""
    has_product = select(Product.id).where(Product.supplier_id == User.id, Product.category_id == category_id,
                                           Product.is_approved.is_(True)).exists()
    family = or_(User.product_families.any(category_id), has_product) if category_id else True
    rating = select(func.coalesce(func.avg(Review.rating), 0)).where(Review.supplier_id == User.id) \
        .correlate(User).scalar_subquery()
    done = select(func.count(Order.id)).where(Order.supplier_id == User.id, Order.status == "completed") \
        .correlate(User).scalar_subquery()
    q = select(User.id, User.company_name, User.city, rating, done).where(
        User.user_type == "supplier", User.account_status == "active", family)
    if exclude:
        q = q.where(User.id.notin_(list(exclude)))
    rows = (await session.execute(q.order_by(rating.desc(), done.desc()).limit(limit))).all()
    return [{"id": str(i), "company_name": c, "city": city, "rating": float(r or 0), "completed_orders": d}
            for i, c, city, r, d in rows]


async def _invite(session: AsyncSession, rfq: RFQ, supplier_ids: list) -> int:
    n = 0
    for sid in supplier_ids:
        sid = parse_uuid(sid)
        if not sid or await session.get(RFQInvitation, (rfq.id, sid)):
            continue
        session.add(RFQInvitation(rfq_id=rfq.id, supplier_id=sid))
        add_notification(session, sid, "rfq", "Vous êtes sollicité pour un devis",
                         f"{rfq.title} — réponse attendue avant le {rfq.closes_at:%d/%m/%Y}.", rfq.id)
        n += 1
    return n


# ── Acheteur : création ──────────────────────────────────────────────────────
@router.post("/rfq/lots", status_code=201)
async def create_lot_rfq(data: LotRFQCreate, request: Request, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    if u.get("user_type") != "buyer":
        raise HTTPException(403, "Acheteur uniquement")
    _no_contacts(data.title, data.description, *[(l.specifications or "") + " " + (l.grade or "") + " " + (l.group or "") for l in data.lots])
    cid = parse_uuid(data.category_id) if data.category_id else None
    if data.mode == "express" and not cid:
        raise HTTPException(400, "Choisissez une famille de produits pour l'envoi express")
    from routers.rfq import _make_rfq_number
    rfq = RFQ(rfq_number=_make_rfq_number(), rfq_type="public" if data.mode == "standard" else "invited",
              mode=data.mode, title=data.title, description=data.description, category_id=cid,
              buyer_id=parse_uuid(u["id"]), quantity=sum(l.quantity for l in data.lots), unit="lot",
              delivery_location=data.delivery_location, delivery_deadline=data.delivery_deadline,
              attachments=data.attachments, closes_at=_now() + timedelta(days=data.closes_in_days),
              sourcing_status="new" if data.mode == "accompanied" else None)
    session.add(rfq)
    await session.flush()
    for i, lot in enumerate(data.lots, 1):
        session.add(RFQLot(rfq_id=rfq.id, position=i, title=lot.title, quantity=lot.quantity, unit=lot.unit,
                           specifications=lot.specifications, grade=lot.grade,
                           certificates=_clean_certs(lot.certificates), lot_group=(lot.group or "").strip() or None,
                           target_price=Decimal(str(lot.target_price)) if lot.target_price is not None else None))
    invited = 0
    if data.mode == "express":
        sup = await qualified_suppliers(session, cid, exclude={parse_uuid(u["id"])})
        if len(sup) < EXPRESS_MIN:
            # Pas assez de fournisseurs qualifiés : la demande reste ouverte à tous en plus des invités
            rfq.rfq_type = "public"
        invited = await _invite(session, rfq, [s["id"] for s in sup])
    elif data.mode == "accompanied":
        admins = (await session.execute(select(User.id).where(User.user_type == "admin",
                                                              User.account_status == "active"))).scalars().all()
        for a in admins:
            add_notification(session, a, "admin", "Nouvelle demande de sourcing accompagné",
                             f"{rfq.rfq_number} — {rfq.title}", rfq.id)
    else:
        sids = (await session.execute(select(User.id).where(
            User.user_type == "supplier", User.account_status == "active",
            User.product_families.any(cid) if cid else True).limit(300))).scalars().all()
        for sid in sids:
            add_notification(session, sid, "rfq", "Nouvelle demande de devis",
                             f"{rfq.title} — {len(data.lots)} lot(s)", rfq.id)
    await session.commit()
    return {"id": str(rfq.id), "rfq_number": rfq.rfq_number, "mode": rfq.mode, "invited": invited,
            "rfq_type": rfq.rfq_type}


@router.get("/rfq/{rfq_id}/details")
async def rfq_details(rfq_id: str, request: Request, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    """Lots, questions/réponses, invitation du lecteur et son devis éventuel."""
    rfq = await _rfq(session, rfq_id)
    is_admin = u.get("user_type") == "admin"
    can_quote = await _can_quote(session, rfq, u)
    if not (_is_buyer(rfq, u) or is_admin or can_quote or (
            u.get("user_type") == "supplier" and await session.get(RFQInvitation, (rfq.id, parse_uuid(u["id"]))))):
        raise HTTPException(403, "Accès refusé")
    lang = _lang(request)
    lots = (await session.execute(select(RFQLot).where(RFQLot.rfq_id == rfq.id).order_by(RFQLot.position))).scalars()
    qs = (await session.execute(select(RFQQuestion).where(RFQQuestion.rfq_id == rfq.id)
                                .order_by(RFQQuestion.created_at))).scalars().all()
    out = row_to_dict(rfq)
    out.pop("buyer_id", None) if not (_is_buyer(rfq, u) or is_admin) else None
    # Appel et recommandation : réservés à l'acheteur (la recommandation, une fois publiée) et aux admins
    if not (_is_buyer(rfq, u) or is_admin):
        out.pop("sourcing_call_at", None)
        out.pop("sourcing_recommendation", None)
    elif not is_admin and not rfq.recommendation_published_at:
        out["sourcing_recommendation"] = None
    out["lots"] = [row_to_dict(l) for l in lots]
    # Pièces jointes (B5.5) : un plan peut porter des coordonnées ; les fournisseurs ne les voient
    # qu'après relecture par l'équipe AfriSupply.
    if not (_is_buyer(rfq, u) or is_admin) and not rfq.attachments_approved:
        out["attachments"] = []
        out["attachments_pending"] = bool(rfq.attachments)
    out["questions"] = [{"id": str(q.id), "question": q.question, "answer": q.answer,
                         "asked_by": _anon(q.supplier_id, lang) if str(q.supplier_id) != u["id"] else "vous",
                         "created_at": q.created_at.isoformat(),
                         "answered_at": q.answered_at.isoformat() if q.answered_at else None} for q in qs]
    out["can_quote"] = can_quote and rfq.status in ("open", "comparing") and (not rfq.closes_at or rfq.closes_at > _now())
    if u.get("user_type") == "supplier":
        inv = await session.get(RFQInvitation, (rfq.id, parse_uuid(u["id"])))
        out["invitation"] = row_to_dict(inv) if inv else None
        mine = (await session.execute(select(Quotation.id).where(Quotation.rfq_id == rfq.id,
                Quotation.supplier_id == parse_uuid(u["id"])).limit(1))).scalar_one_or_none()
        out["my_quotation_id"] = str(mine) if mine else None   # pour y joindre certificats (F4.5)
    if _is_buyer(rfq, u) or is_admin:
        out["invited_count"] = (await session.execute(select(func.count()).select_from(RFQInvitation)
                                .where(RFQInvitation.rfq_id == rfq.id))).scalar()
        out["declined"] = [{"supplier": _anon(i.supplier_id, lang), "reason": i.decline_reason}
                           for i in (await session.execute(select(RFQInvitation).where(
                               RFQInvitation.rfq_id == rfq.id, RFQInvitation.declined_at.isnot(None)))).scalars()]
    return out


# ── Fournisseur : invitations, déclin, questions, devis par lot ───────────────
@router.get("/rfq/invited/mine")
async def my_invitations(request: Request, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    if u.get("user_type") != "supplier":
        raise HTTPException(403, "Fournisseur uniquement")
    rows = (await session.execute(select(RFQ, RFQInvitation).join(RFQInvitation, RFQInvitation.rfq_id == RFQ.id)
            .where(RFQInvitation.supplier_id == parse_uuid(u["id"])).order_by(RFQInvitation.created_at.desc())
            .limit(100))).all()
    return [{**{k: v for k, v in row_to_dict(r).items() if k != "buyer_id"},
             "invited_at": i.created_at.isoformat(), "declined_at": i.declined_at.isoformat() if i.declined_at else None}
            for r, i in rows]


@router.post("/rfq/{rfq_id}/decline")
async def decline_rfq(rfq_id: str, data: TextIn, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id)
    inv = await session.get(RFQInvitation, (rfq.id, parse_uuid(u["id"])))
    if not inv: raise HTTPException(404, "Pas d'invitation")
    if inv.declined_at: raise HTTPException(400, "Déjà décliné")
    inv.declined_at, inv.decline_reason = _now(), data.text.strip()
    add_notification(session, rfq.buyer_id, "rfq", "Un fournisseur décline votre demande",
                     f"{rfq.title} : {data.text.strip()[:200]}", rfq.id)
    await session.commit()
    return {"message": "Demande déclinée"}


class ExtendIn(BaseModel):
    closes_at: datetime


@router.post("/rfq/{rfq_id}/extend")
async def extend_rfq(rfq_id: str, data: ExtendIn, u: dict = Depends(get_current_user),
                     session: AsyncSession = Depends(get_session)):
    """L'acheteur prolonge la date limite de réponse (B6.8) ; les fournisseurs consultés sont prévenus."""
    rfq = await _rfq(session, rfq_id)
    if str(rfq.buyer_id) != u["id"]: raise HTTPException(403, "Réservé à l'acheteur")
    if rfq.status not in ("open", "comparing"): raise HTTPException(400, "Demande close")
    new = data.closes_at if data.closes_at.tzinfo else data.closes_at.replace(tzinfo=timezone.utc)
    floor = max(_now(), rfq.closes_at or _now())
    if new <= floor: raise HTTPException(400, "La nouvelle date doit être postérieure à la date limite actuelle")
    if new > _now() + timedelta(days=60): raise HTTPException(400, "60 jours maximum")
    rfq.closes_at = new
    invited = (await session.execute(select(RFQInvitation.supplier_id).where(
        RFQInvitation.rfq_id == rfq.id, RFQInvitation.declined_at.is_(None)))).scalars().all()
    for sid in invited:
        add_notification(session, sid, "rfq", "Date limite prolongée",
                         f"« {rfq.title} » : réponses acceptées jusqu'au {new:%d/%m/%Y}.", rfq.id)
    await session.commit()
    return {"closes_at": new.isoformat()}


@router.post("/rfq/{rfq_id}/questions", status_code=201)
async def ask_question(rfq_id: str, data: TextIn, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id)
    if not await _can_quote(session, rfq, u): raise HTTPException(403, "Fournisseur sollicité uniquement")
    _no_contacts(data.text)
    q = RFQQuestion(rfq_id=rfq.id, supplier_id=parse_uuid(u["id"]), question=data.text.strip())
    session.add(q)
    add_notification(session, rfq.buyer_id, "rfq", "Question sur votre demande", data.text.strip()[:200], rfq.id)
    await session.commit()
    return {"id": str(q.id)}


@router.post("/rfq/questions/{question_id}/answer")
async def answer_question(question_id: str, data: TextIn, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    qid = parse_uuid(question_id)
    q = await session.get(RFQQuestion, qid) if qid else None
    if not q: raise HTTPException(404, "Question non trouvée")
    rfq = await _rfq(session, str(q.rfq_id))
    if not _is_buyer(rfq, u) and u.get("user_type") != "admin": raise HTTPException(403, "Acheteur uniquement")
    _no_contacts(data.text)
    q.answer, q.answered_at = data.text.strip(), _now()
    # Réponse visible de tous les fournisseurs sollicités : égalité d'information
    targets = {q.supplier_id} | set((await session.execute(select(RFQInvitation.supplier_id).where(
        RFQInvitation.rfq_id == rfq.id, RFQInvitation.declined_at.is_(None)))).scalars())
    for sid in targets:
        add_notification(session, sid, "rfq", "Réponse de l'acheteur", data.text.strip()[:200], rfq.id)
    await session.commit()
    return {"message": "Réponse publiée"}


@router.post("/rfq/{rfq_id}/lot-quote", status_code=201)
async def submit_lot_quote(rfq_id: str, data: LotQuoteCreate, u: dict = Depends(get_current_user),
                           session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id, lock=True)
    if not await _can_quote(session, rfq, u): raise HTTPException(403, "Vous n'êtes pas sollicité pour cette demande")
    if rfq.status not in ("open", "comparing"): raise HTTPException(400, "Demande close")
    if rfq.closes_at and rfq.closes_at < _now(): raise HTTPException(400, "Date limite de réponse dépassée")
    _no_contacts(data.conditions or "", *[(l.note or "") for l in data.lines])
    lots = {l.id: l for l in (await session.execute(select(RFQLot).where(RFQLot.rfq_id == rfq.id))).scalars()}
    lines = []
    for line in data.lines:
        lot = lots.get(parse_uuid(line.lot_id))
        if not lot: raise HTTPException(400, "Lot inconnu")
        lines.append((lot, line))
    if len({l.id for l, _ in lines}) != len(lines): raise HTTPException(400, "Lot en double")
    total = sum((Decimal(str(l.unit_price)) * lot.quantity for lot, l in lines), Decimal("0"))
    # Quotation agrégée (quantité 1, prix = total des lots) : le détail vit dans quotation_lines
    quote = Quotation(rfq_id=rfq.id, supplier_id=parse_uuid(u["id"]), unit_price=total, quantity=1,
                      delivery_time_days=data.delivery_time_days, validity_days=data.validity_days,
                      delivery_fee=Decimal(str(data.delivery_fee)), conditions=data.conditions)
    session.add(quote)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "Vous avez déjà répondu à cette demande")
    for lot, l in lines:
        session.add(QuotationLine(quotation_id=quote.id, lot_id=lot.id, unit_price=Decimal(str(l.unit_price)),
                                  quantity=lot.quantity, compliant=l.compliant, note=l.note))
    rfq.status = "comparing"
    rfq.quote_count = (rfq.quote_count or 0) + 1
    add_notification(session, rfq.buyer_id, "quotation", "Nouveau devis reçu",
                     f"{generate_anonymous_id(u['id'])} a chiffré {len(lines)} lot(s) sur « {rfq.title} »", rfq.id)
    if rfq.mode == "accompanied" and rfq.sourcing_status in ("new", "qualifying", "sourcing"):
        rfq.sourcing_status = "quotes_ready"
    await session.commit()
    return {"id": str(quote.id), "total": float(total)}


# ── Acheteur : comparatif et attribution ─────────────────────────────────────
async def _comparison(session: AsyncSession, rfq: RFQ, lang: str, w_price: float, w_delay: float,
                      w_rating: float) -> dict:
    lots = (await session.execute(select(RFQLot).where(RFQLot.rfq_id == rfq.id).order_by(RFQLot.position))).scalars().all()
    rows = (await session.execute(select(QuotationLine, Quotation).join(Quotation, Quotation.id == QuotationLine.quotation_id)
            .where(Quotation.rfq_id == rfq.id, Quotation.status != "rejected"))).all()
    sup_ids = {q.supplier_id for _, q in rows}
    ratings = dict((await session.execute(select(Review.supplier_id, func.avg(Review.rating))
                    .where(Review.supplier_id.in_(sup_ids)).group_by(Review.supplier_id))).all()) if sup_ids else {}
    total_w = (w_price + w_delay + w_rating) or 1
    out = []
    for lot in lots:
        offers = [(l, q) for l, q in rows if l.lot_id == lot.id]
        if offers:
            pmin = min(l.unit_price for l, _ in offers) or Decimal("1")
            dmin = min(q.delivery_time_days for _, q in offers)
        items = []
        for l, q in offers:
            rating = float(ratings.get(q.supplier_id) or 0)
            price_score = float(pmin / l.unit_price) if l.unit_price else 1.0
            delay_score = (dmin + 1) / (q.delivery_time_days + 1)
            score = (w_price * price_score + w_delay * delay_score + w_rating * rating / 5) / total_w
            if not l.compliant:
                score *= 0.5  # non-conformité déclarée : pénalité nette
            items.append({"quotation_id": str(q.id), "line_id": str(l.id), "supplier": _anon(q.supplier_id, lang),
                          "unit_price": float(l.unit_price), "total": float(l.unit_price * l.quantity),
                          "compliant": l.compliant, "note": l.note, "delivery_time_days": q.delivery_time_days,
                          "delivery_fee": float(q.delivery_fee), "validity_days": q.validity_days,
                          "conditions": q.conditions, "rating": round(rating, 1), "score": round(score * 100),
                          "admin_note": q.admin_note,
                          "awarded": l.awarded})
        items.sort(key=lambda x: -x["score"])
        out.append({**row_to_dict(lot), "offers": items, "best": items[0]["quotation_id"] if items else None})
    return {"rfq_id": str(rfq.id), "title": rfq.title, "weights": {"price": w_price, "delay": w_delay, "rating": w_rating},
            "lots": out}


@router.get("/rfq/{rfq_id}/comparison")
async def comparison(rfq_id: str, request: Request, w_price: float = Query(60, ge=0, le=100),
                     w_delay: float = Query(25, ge=0, le=100), w_rating: float = Query(15, ge=0, le=100),
                     u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id)
    if not _is_buyer(rfq, u) and u.get("user_type") != "admin": raise HTTPException(403, "Acheteur uniquement")
    return await _comparison(session, rfq, _lang(request), w_price, w_delay, w_rating)


@router.get("/rfq/{rfq_id}/comparison.pdf")
async def comparison_pdf(rfq_id: str, request: Request, w_price: float = Query(60, ge=0, le=100),
                         w_delay: float = Query(25, ge=0, le=100), w_rating: float = Query(15, ge=0, le=100),
                         u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id)
    if not _is_buyer(rfq, u) and u.get("user_type") != "admin": raise HTTPException(403, "Acheteur uniquement")
    data = await _comparison(session, rfq, _lang(request), w_price, w_delay, w_rating)
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    st = getSampleStyleSheet()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm)
    story = [Paragraph(f"Comparatif des devis — {rfq.rfq_number}", st["Title"]),
             Paragraph(f"{rfq.title} · pondération prix {w_price:.0f} / délai {w_delay:.0f} / note {w_rating:.0f}",
                       st["Normal"]), Spacer(1, 4 * mm)]
    for lot in data["lots"]:
        story.append(Paragraph(f"<b>{lot.get('lot_group') or 'Lot ' + str(lot['position'])} — {lot['title']}</b> ({lot['quantity']} {lot['unit']})", st["Normal"]))
        rows = [["Fournisseur", "Prix unit.", "Total", "Délai (j)", "Livraison", "Conforme", "Note", "Score"]]
        rows += [[o["supplier"], f"{o['unit_price']:,.0f}", f"{o['total']:,.0f}", o["delivery_time_days"],
                  f"{o['delivery_fee']:,.0f}", "oui" if o["compliant"] else "NON", o["rating"], o["score"]]
                 for o in lot["offers"]] or [["Aucune offre", "", "", "", "", "", "", ""]]
        t = Table(rows, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#034168")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8),
                               ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC"))]))
        story += [t, Spacer(1, 5 * mm)]
    doc.build(story)
    return Response(content=buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="Comparatif_{rfq.rfq_number}.pdf"'})


@router.post("/rfq/{rfq_id}/award")
async def award_lots(rfq_id: str, data: AwardIn, u: dict = Depends(get_current_user),
                     session: AsyncSession = Depends(get_session)):
    """Attribue chaque lot à un devis ; crée une commande à payer par fournisseur retenu."""
    rfq = await _rfq(session, rfq_id, lock=True)
    if not _is_buyer(rfq, u): raise HTTPException(403, "Acheteur uniquement")
    if rfq.status not in ("open", "comparing"): raise HTTPException(400, "Demande déjà attribuée ou close")
    lots = {l.id: l for l in (await session.execute(select(RFQLot).where(RFQLot.rfq_id == rfq.id))).scalars()}
    by_quote: dict = {}
    seen = set()
    for a in data.awards:
        lot_id, qid = parse_uuid(a.get("lot_id")), parse_uuid(a.get("quotation_id"))
        if lot_id not in lots or lot_id in seen: raise HTTPException(400, "Lot invalide ou attribué deux fois")
        seen.add(lot_id)
        line = (await session.execute(select(QuotationLine).join(Quotation, Quotation.id == QuotationLine.quotation_id)
                .where(QuotationLine.lot_id == lot_id, QuotationLine.quotation_id == qid,
                       Quotation.rfq_id == rfq.id, Quotation.status == "pending"))).scalar_one_or_none()
        if not line: raise HTTPException(400, "Ce devis ne chiffre pas ce lot")
        line.awarded = True
        by_quote.setdefault(qid, []).append((lots[lot_id], line))
    orders = []
    for qid, lines in by_quote.items():
        quote = await session.get(Quotation, qid)
        if quote.created_at + timedelta(days=quote.validity_days) < _now():
            raise HTTPException(400, "Un des devis retenus a expiré : demandez une mise à jour au fournisseur")
        quote.status = "accepted"
        oid = uuid.uuid4()
        subtotal = sum((l.unit_price * l.quantity for _, l in lines), Decimal("0"))
        order = Order(id=oid, order_number=f"ORD-{_now():%Y%m%d}-{str(oid)[:8].upper()}", buyer_id=rfq.buyer_id,
                      supplier_id=quote.supplier_id, rfq_id=rfq.id, status="pending", payment_status="pending",
                      payment_method="rfq", subtotal=subtotal, delivery_fee=quote.delivery_fee,
                      total=subtotal + quote.delivery_fee, shipping_address=rfq.delivery_location,
                      notes=f"Demande {rfq.rfq_number}" + (f" — livraison avant {rfq.delivery_deadline}" if rfq.delivery_deadline else ""))
        order.items = [OrderItem(product_name=f"{lot.lot_group or f'Lot {lot.position}'} — {lot.title}", unit=lot.unit,
                                 quantity=l.quantity, price=l.unit_price) for lot, l in lines]
        session.add(order)
        orders.append(order)
        add_notification(session, quote.supplier_id, "quotation", "Votre devis est retenu",
                         f"{len(lines)} lot(s) attribué(s) sur « {rfq.title} ». La commande vous sera transmise "
                         "dès le paiement de l'acheteur.", oid)
    losers = (await session.execute(select(Quotation).where(Quotation.rfq_id == rfq.id, Quotation.status == "pending"))).scalars()
    for q in losers:
        q.status = "rejected"
        add_notification(session, q.supplier_id, "quotation", "Devis non retenu",
                         f"L'acheteur a attribué les lots de « {rfq.title} » à d'autres offres.", rfq.id)
    rfq.status = "accepted"
    rfq.accepted_quotation_id = next(iter(by_quote))
    if rfq.mode == "accompanied":
        rfq.sourcing_status = "closed"
    await session.commit()
    return {"message": "Lots attribués : payez les commandes pour les transmettre aux fournisseurs",
            "orders": [{"id": str(o.id), "order_number": o.order_number, "total": float(o.total)} for o in orders]}


# ── Administration : sourcing accompagné ─────────────────────────────────────
@router.get("/admin/sourcing")
async def list_sourcing(status: Optional[str] = Query(None), u: dict = Depends(require_perm("view_orders")),
                        session: AsyncSession = Depends(get_session)):
    q = select(RFQ, User.company_name, User.full_name).join(User, User.id == RFQ.buyer_id).where(RFQ.mode == "accompanied")
    if status:
        q = q.where(RFQ.sourcing_status == status)
    rows = (await session.execute(q.order_by(RFQ.created_at.desc()).limit(200))).all()
    now = _now()
    return [{**row_to_dict(r), "buyer": c or f, "age_days": round((now - r.created_at).total_seconds() / 86400, 1)}
            for r, c, f in rows]


@router.get("/admin/sourcing/{rfq_id}/candidates")
async def sourcing_candidates(rfq_id: str, u: dict = Depends(require_perm("view_orders")),
                              session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id)
    invited = set((await session.execute(select(RFQInvitation.supplier_id).where(RFQInvitation.rfq_id == rfq.id))).scalars())
    return {"invited": [str(i) for i in invited],
            "candidates": await qualified_suppliers(session, rfq.category_id, exclude=invited | {rfq.buyer_id}, limit=30)}


class SourcingUpdate(BaseModel):
    sourcing_status: Optional[str] = Field(None, pattern="^(new|qualifying|sourcing|quotes_ready|closed)$")
    assign_to_me: bool = False
    invite: list[str] = Field(default_factory=list, max_length=30)
    note_to_buyer: Optional[str] = Field(None, max_length=1000)
    call_at: Optional[datetime] = None                                  # A3.2 appel de qualification
    recommendation: Optional[str] = Field(None, max_length=5000)        # A3.9 brouillon
    publish_recommendation: bool = False                                # A3.10
    # A3.3 compléter la fiche besoin
    title: Optional[str] = Field(None, min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    delivery_location: Optional[str] = Field(None, min_length=2, max_length=200)
    delivery_deadline: Optional[date] = None
    category_id: Optional[str] = None
    # A3.4 découper en lots (remplace les lots tant qu'aucun devis n'est arrivé)
    lots: Optional[list[LotIn]] = Field(None, min_length=1, max_length=200)
    # B5.5 pièces jointes relues
    approve_attachments: Optional[bool] = None
    # A3.8 annoter le comparatif : [{quotation_id, note}]
    annotations: list[dict] = Field(default_factory=list, max_length=50)


@router.put("/admin/sourcing/{rfq_id}")
async def update_sourcing(rfq_id: str, data: SourcingUpdate, u: dict = Depends(require_perm("view_orders")),
                          session: AsyncSession = Depends(get_session)):
    rfq = await _rfq(session, rfq_id, lock=True)
    # La relecture des pièces jointes (B5.5) vaut pour toute demande ; le reste ne concerne que le sourcing accompagné
    only_attachments = data.approve_attachments is not None and not (data.model_dump(exclude_unset=True).keys() - {"approve_attachments"})
    if rfq.mode != "accompanied" and not only_attachments: raise HTTPException(400, "Demande non accompagnée")
    if data.assign_to_me:
        rfq.assigned_admin_id = parse_uuid(u["id"])
    if data.sourcing_status:
        rfq.sourcing_status = data.sourcing_status
    n = await _invite(session, rfq, data.invite) if data.invite else 0
    if n and rfq.sourcing_status in ("new", "qualifying"):
        rfq.sourcing_status = "sourcing"
    if data.call_at is not None:
        call_at = data.call_at if data.call_at.tzinfo else data.call_at.replace(tzinfo=timezone.utc)
        if call_at < _now(): raise HTTPException(400, "L'appel doit être planifié dans le futur")
        rfq.sourcing_call_at = call_at
        if rfq.sourcing_status == "new":
            rfq.sourcing_status = "qualifying"
        add_notification(session, rfq.buyer_id, "rfq", f"Appel planifié — {rfq.rfq_number}",
                         f"Votre chargé de sourcing vous appellera le {call_at:%d/%m/%Y à %H:%M} (UTC) pour préciser "
                         "votre besoin.", rfq.id)
    if data.title: rfq.title = data.title.strip()
    if data.description is not None: rfq.description = data.description.strip()
    if data.delivery_location: rfq.delivery_location = data.delivery_location.strip()
    if data.delivery_deadline is not None: rfq.delivery_deadline = data.delivery_deadline
    if data.category_id is not None:
        rfq.category_id = parse_uuid(data.category_id) if data.category_id else None
    if data.lots is not None:
        has_quotes = await session.scalar(select(func.count()).select_from(Quotation).where(Quotation.rfq_id == rfq.id))
        if has_quotes: raise HTTPException(409, "Des devis sont déjà arrivés : les lots ne peuvent plus être redécoupés")
        old = (await session.execute(select(RFQLot).where(RFQLot.rfq_id == rfq.id))).scalars().all()
        for o in old:
            await session.delete(o)
        await session.flush()
        for i, lot in enumerate(data.lots, 1):
            session.add(RFQLot(rfq_id=rfq.id, position=i, title=lot.title, quantity=lot.quantity, unit=lot.unit,
                               specifications=lot.specifications, grade=lot.grade,
                               certificates=_clean_certs(lot.certificates), lot_group=(lot.group or "").strip() or None,
                               target_price=Decimal(str(lot.target_price)) if lot.target_price is not None else None))
        rfq.quantity = sum(l.quantity for l in data.lots)
    if data.approve_attachments is not None:
        rfq.attachments_approved = data.approve_attachments
    for a in data.annotations:
        qid = parse_uuid(str(a.get("quotation_id", "")))
        q = await session.get(Quotation, qid) if qid else None
        if not q or q.rfq_id != rfq.id: raise HTTPException(400, "Devis inconnu pour cette demande")
        q.admin_note = (str(a.get("note") or "").strip()[:1000]) or None
    if data.recommendation is not None:
        rfq.sourcing_recommendation = data.recommendation.strip() or None
    if data.publish_recommendation:
        if not rfq.sourcing_recommendation: raise HTTPException(400, "Rédigez la recommandation avant de la publier")
        rfq.recommendation_published_at = _now()
        rfq.sourcing_status = "quotes_ready"
        add_notification(session, rfq.buyer_id, "rfq", f"Recommandation disponible — {rfq.rfq_number}",
                         "Votre chargé de sourcing a analysé les devis : sa recommandation est sur la demande.", rfq.id)
    if data.note_to_buyer:
        add_notification(session, rfq.buyer_id, "rfq", f"Votre sourcing — {rfq.rfq_number}", data.note_to_buyer, rfq.id)
    elif n:
        add_notification(session, rfq.buyer_id, "rfq", f"Votre sourcing — {rfq.rfq_number}",
                         f"{n} fournisseur(s) qualifié(s) ont été sollicités pour vous.", rfq.id)
    await log_action(u["id"], u.get("full_name", "Admin"), "sourcing_update",
                     f"{rfq.rfq_number} : statut {rfq.sourcing_status}, {n} invitation(s)", "rfq", rfq_id, session=session)
    await session.commit()
    return {"message": "Sourcing mis à jour", "invited": n, "sourcing_status": rfq.sourcing_status}
