from fastapi import APIRouter, Depends, HTTPException, Query, Body, Request
from typing import Optional
from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Order, OrderItem, Product, Quotation, RFQ, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user
from models.rfq import QuotationCreate, QuotationOut
from services.bypass_service import generate_anonymous_id, localize_anonymous_id
from services.email_service import send_email
from services.notification_service import add_notification

router = APIRouter(prefix="/quotations", tags=["quotations"])

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

# ── helpers ──────────────────────────────────────────────────────────────────

async def _get_rfq_or_404(session: AsyncSession, rfq_id, lock: bool = False) -> RFQ:
    rid = parse_uuid(rfq_id)
    q = select(RFQ).where(RFQ.id == rid)
    if lock: q = q.with_for_update()
    rfq = (await session.execute(q)).scalar_one_or_none() if rid else None
    if not rfq:
        raise HTTPException(404, "RFQ non trouvée")
    return rfq

def _quote_dict(q: Quotation, viewer_id: str, lang: str = "fr") -> dict:
    """Masque supplier_id sauf pour le fournisseur lui-même ; nom anonyme localisé."""
    d = row_to_dict(q)
    anon = generate_anonymous_id(d["supplier_id"])
    if d["supplier_id"] == viewer_id:
        d["supplier_name"] = anon
    else:
        d["supplier_name"] = localize_anonymous_id(anon, lang)
        d.pop("supplier_id", None)
    return d

# ── GET /quotations/my — fournisseur voit ses propres devis ──────────────────
# (déclaré avant /{rfq_id} pour ne pas être capturé par la route paramétrée)

@router.get("/my")
async def my_quotations(
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    u: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if u.get("user_type") != "supplier":
        raise HTTPException(403, "Fournisseur uniquement")
    conds = [Quotation.supplier_id == parse_uuid(u["id"])]
    if status:
        conds.append(Quotation.status == status)
    rows = (await session.execute(
        select(Quotation, RFQ.rfq_number, RFQ.title, RFQ.product_name, RFQ.status)
        .join(RFQ, RFQ.id == Quotation.rfq_id).where(*conds)
        .order_by(Quotation.created_at.desc()).offset((page - 1) * limit).limit(limit))).all()
    total = (await session.execute(select(func.count()).select_from(Quotation).where(*conds))).scalar_one()
    items = []
    for q, number, title, pname, rstatus in rows:
        d = _quote_dict(q, u["id"])
        d.update(rfq_number=number, rfq_title=title or pname, rfq_status=rstatus)
        items.append(d)
    return {"items": items, "total": total, "page": page, "limit": limit}

# ── POST /quotations/{rfq_id} — fournisseur soumet un devis ──────────────────

@router.post("/{rfq_id}", response_model=QuotationOut, status_code=201)
async def submit_quotation(
    rfq_id: str,
    data: QuotationCreate,
    u: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if u.get("user_type") != "supplier":
        raise HTTPException(403, "Fournisseur uniquement")
    if u.get("account_status") != "active":
        raise HTTPException(403, "Compte non approuvé")

    rfq = await _get_rfq_or_404(session, rfq_id, lock=True)
    # « comparing » : d'autres devis sont déjà arrivés, la RFQ reste ouverte
    if rfq.status not in ("open", "comparing"):
        raise HTTPException(400, f"RFQ non ouverte (statut: {rfq.status})")
    # RFQ privé → seul le fournisseur désigné peut répondre
    if rfq.rfq_type == "private" and str(rfq.supplier_id) != u["id"]:
        raise HTTPException(403, "Vous n'êtes pas le fournisseur désigné")
    if data.unit_price < 0 or data.quantity <= 0 or data.delivery_time_days < 0 or data.validity_days <= 0:
        raise HTTPException(400, "Valeurs de devis invalides")

    quote = Quotation(rfq_id=rfq.id, supplier_id=parse_uuid(u["id"]),
                      unit_price=Decimal(str(data.unit_price)), quantity=data.quantity,
                      currency=data.currency, delivery_time_days=data.delivery_time_days,
                      validity_days=data.validity_days, moq=data.moq, conditions=data.conditions,
                      notes=data.notes)
    session.add(quote)
    try:
        await session.flush()  # index unique : un seul devis actif par fournisseur et par RFQ
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "Vous avez déjà soumis un devis pour cette RFQ")
    await session.refresh(quote)

    # Compteurs dénormalisés de la RFQ (la lecture les recalcule, ils servent aux tris SQL)
    count, best = (await session.execute(select(func.count(), func.min(Quotation.unit_price)).where(
        Quotation.rfq_id == rfq.id, Quotation.status != "rejected"))).one()
    rfq.quote_count, rfq.best_price, rfq.status = count, best, "comparing"

    total_price = quote.total_price
    add_notification(session, rfq.buyer_id, "quotation", "Nouveau devis reçu",
        f"{generate_anonymous_id(u['id'])} a soumis un devis de {total_price:,.0f} {data.currency}", rfq.id)
    await session.commit()

    # Email acheteur (best-effort, après validation)
    rfq_label = rfq.rfq_number or rfq.title or rfq_id
    from services.notification_prefs import wants
    buyer_email, buyer_prefs = (await session.execute(select(User.email, User.notification_prefs)
                                                      .where(User.id == rfq.buyer_id))).one_or_none() or (None, None)
    if buyer_email and wants(buyer_prefs, "email", "quotation"):
        try:
            await send_email(
                buyer_email,
                f"Nouveau devis pour {rfq_label} — AfriSupply",
                f"<p>Vous avez reçu un nouveau devis de <strong>{generate_anonymous_id(u['id'])}</strong>.</p>"
                f"<p>Prix unitaire : <strong>{data.unit_price:,.0f} {data.currency}</strong> | "
                f"Délai : {data.delivery_time_days} jours</p>"
                f"<p><a href='https://afrisupply.com/rfq/{rfq.id}'>Voir les devis</a></p>",
            )
        except Exception:
            pass
    return _quote_dict(quote, u["id"])

# ── GET /quotations/rfq/{rfq_id} — lister les devis d'une RFQ ────────────────

@router.get("/rfq/{rfq_id}")
async def list_quotations(rfq_id: str, request: Request, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    lang = _get_lang(request)
    rfq = await _get_rfq_or_404(session, rfq_id)
    is_buyer = str(rfq.buyer_id) == u["id"]
    is_supplier = u.get("user_type") == "supplier" and u.get("account_status") == "active"
    is_admin = u.get("user_type") == "admin"

    if not (is_buyer or is_admin):
        if not is_supplier:
            raise HTTPException(403, "Accès refusé")
        # Un fournisseur ne voit que son propre devis
        mine = (await session.execute(select(Quotation).where(
            Quotation.rfq_id == rfq.id, Quotation.supplier_id == parse_uuid(u["id"]))
            .order_by(Quotation.created_at).limit(1))).scalars().all()
        return [_quote_dict(q, u["id"], lang) for q in mine]

    quotes = (await session.execute(select(Quotation).where(Quotation.rfq_id == rfq.id)
              .order_by(Quotation.unit_price).limit(200))).scalars().all()
    return [_quote_dict(q, u["id"], lang) for q in quotes]

# ── POST /quotations/{quotation_id}/accept — acheteur accepte un devis ───────

async def _get_quote(session: AsyncSession, quotation_id: str) -> Quotation:
    qid = parse_uuid(quotation_id)
    quote = await session.get(Quotation, qid) if qid else None
    if not quote:
        raise HTTPException(404, "Devis non trouvé")
    return quote

@router.post("/{quotation_id}/accept")
async def accept_quotation(quotation_id: str, u: dict = Depends(get_current_user),
                           session: AsyncSession = Depends(get_session)):
    if u.get("user_type") not in ("buyer", "admin"):
        raise HTTPException(403, "Acheteur uniquement")
    quote = await _get_quote(session, quotation_id)
    rfq = await _get_rfq_or_404(session, quote.rfq_id, lock=True)  # deux acceptations simultanées : une seule passe
    if str(rfq.buyer_id) != u["id"] and u.get("user_type") != "admin":
        raise HTTPException(403, "Acheteur uniquement")
    if rfq.status not in ("comparing", "open"):
        raise HTTPException(400, f"RFQ non comparable (statut: {rfq.status})")
    await session.refresh(quote)
    if quote.status != "pending":
        raise HTTPException(400, f"Devis non disponible (statut: {quote.status})")

    quote.status = "accepted"
    others = (await session.execute(update(Quotation).where(
        Quotation.rfq_id == rfq.id, Quotation.id != quote.id, Quotation.status == "pending")
        .values(status="rejected").returning(Quotation.supplier_id))).scalars().all()

    product = await session.get(Product, rfq.product_id) if rfq.product_id else None
    name = rfq.product_name or rfq.title or ""
    oid = uuid.uuid4()
    order_number = f"ORD-{datetime.now(timezone.utc):%Y%m%d}-{str(oid)[:8].upper()}"
    # total_price est calculé par Postgres et expiré après le flush : on le recalcule ici
    total = (quote.unit_price * quote.quantity).quantize(Decimal("0.01"))
    # Commande en attente de paiement : les mêmes contrôles de statut que les autres commandes s'appliquent
    order = Order(id=oid, order_number=order_number, buyer_id=rfq.buyer_id, supplier_id=quote.supplier_id,
                  rfq_id=rfq.id, status="pending", payment_status="pending", payment_method="rfq",
                  subtotal=total, delivery_fee=quote.delivery_fee, total=total + quote.delivery_fee,
                  shipping_address=rfq.delivery_location,
                  notes=f"Devis {quote.id}" + (f" — livraison avant {rfq.delivery_deadline}" if rfq.delivery_deadline else ""))
    order.items = [OrderItem(product_id=rfq.product_id, product_name=name,
                             product_image=(product.images or [None])[0] if product else None,
                             unit=rfq.unit or "", quantity=quote.quantity, price=quote.unit_price)]
    session.add(order)
    rfq.status, rfq.accepted_quotation_id = "accepted", quote.id

    add_notification(session, quote.supplier_id, "quotation", "Votre devis a été accepté !",
        f"{generate_anonymous_id(str(rfq.buyer_id))} a accepté votre devis — commande créée", oid)
    for sid in set(others):
        add_notification(session, sid, "quotation", "Devis non retenu",
                         "L'acheteur a choisi un autre fournisseur pour cette demande", rfq.id)
    await session.commit()
    return {"message": "Devis accepté", "order_id": str(oid), "order_number": order_number}

# ── POST /quotations/{quotation_id}/reject — acheteur rejette un devis ────────

@router.post("/{quotation_id}/reject")
async def reject_quotation(quotation_id: str, reason: Optional[str] = Body(None, embed=True),
                           u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    if u.get("user_type") not in ("buyer", "admin"):
        raise HTTPException(403, "Acheteur uniquement")
    quote = await _get_quote(session, quotation_id)
    rfq = await _get_rfq_or_404(session, quote.rfq_id)
    if str(rfq.buyer_id) != u["id"] and u.get("user_type") != "admin":
        raise HTTPException(403, "Acheteur uniquement")
    if quote.status != "pending":
        raise HTTPException(400, f"Devis non modifiable (statut: {quote.status})")
    quote.status, quote.reject_reason = "rejected", (reason or None) and reason[:500]
    add_notification(session, quote.supplier_id, "quotation", "Devis refusé",
        f"L'acheteur n'a pas retenu votre devis{f' : {reason[:500]}' if reason else ''}", rfq.id)
    await session.commit()
    return {"message": "Devis rejeté"}
