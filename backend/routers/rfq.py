from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from typing import Optional
from datetime import date, datetime, timezone
from decimal import Decimal
import uuid, re

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Product, Quotation, RFQ, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user
from models.rfq import RFQCreate, PublicRFQCreate, RFQOut
from routers.notifications import create_notification
from services.bypass_service import generate_anonymous_id, localize_anonymous_id, detect_bypass
from services.notification_service import add_notification

router = APIRouter(prefix="/rfq", tags=["rfq"])

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

def _make_rfq_number() -> str:
    return f"RFQ-{datetime.now(timezone.utc):%Y%m%d}-{str(uuid.uuid4())[:8].upper()}"

def _parse_deadline(raw: Optional[str]) -> Optional[date]:
    if not raw: return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        raise HTTPException(400, "Date de livraison invalide (AAAA-MM-JJ)")

_CONTACT_PATTERN = re.compile(
    r"(\+?\d[\d\s\-]{7,}\d|[\w.+-]+@[\w-]+\.[a-z]{2,}"
    r"|whatsapp|telegram|signal|email|appel|call|contact direct)",
    re.IGNORECASE,
)

def _check_text_bypass(*fields: str):
    text = " ".join(f for f in fields if f)
    if _CONTACT_PATTERN.search(text) or detect_bypass(text):
        raise HTTPException(400, "Coordonnees directes interdites avant paiement")

# Devis actifs : nombre et meilleur prix unitaire, calculés à la lecture (jamais désynchronisés)
_active_quotes = (Quotation.rfq_id == RFQ.id, Quotation.status != "rejected")
_QUOTE_COUNT = select(func.count()).where(*_active_quotes).correlate(RFQ).scalar_subquery()
_BEST_PRICE = select(func.min(Quotation.unit_price)).where(*_active_quotes).correlate(RFQ).scalar_subquery()

def _rfq_query():
    return select(RFQ, _QUOTE_COUNT, _BEST_PRICE)

def _rfq_dict(row, viewer_id: str, lang: str = "fr") -> dict:
    """RFQ → format API. Les noms des parties sont anonymes ; le lecteur garde le sien."""
    rfq, count, best = row
    r = row_to_dict(rfq)
    r["quote_count"] = count or 0
    r["best_price"] = float(best) if best is not None else None
    for role in ("buyer", "supplier"):
        pid = r.get(f"{role}_id")
        if not pid:
            r[f"{role}_name"] = None
            continue
        anon = generate_anonymous_id(pid)
        r[f"{role}_name"] = anon if pid == viewer_id else localize_anonymous_id(anon, lang)
    r["buyer_company"] = None
    return r

async def _get_rfq_row(session: AsyncSession, rfq_id: str):
    rid = parse_uuid(rfq_id)
    row = (await session.execute(_rfq_query().where(RFQ.id == rid))).first() if rid else None
    if not row:
        raise HTTPException(404, "RFQ non trouvee")
    return row

@router.post("", response_model=RFQOut, status_code=201)
async def create_rfq(data: RFQCreate, request: Request, u: dict = Depends(get_current_user),
                     session: AsyncSession = Depends(get_session)):
    if u.get("user_type") not in ("buyer", "admin"):
        raise HTTPException(403, "Acheteur uniquement")
    pid = parse_uuid(data.product_id)
    product = await session.get(Product, pid) if pid else None
    if not product:
        raise HTTPException(404, "Produit non trouve")
    supplier = (await session.execute(select(User.id).where(
        User.id == product.supplier_id, User.user_type == "supplier", User.account_status == "active"))).first()
    if not supplier:
        raise HTTPException(404, "Fournisseur non disponible")
    _check_text_bypass(data.specifications or "", data.notes or "")
    rfq = RFQ(rfq_number=_make_rfq_number(), rfq_type="private", product_id=pid, product_name=product.name,
              supplier_id=product.supplier_id, buyer_id=parse_uuid(u["id"]), quantity=data.quantity,
              unit=product.unit or "unité",
              target_price=Decimal(str(data.target_price)) if data.target_price is not None else None,
              delivery_location=data.delivery_location, delivery_deadline=_parse_deadline(data.delivery_deadline),
              specifications=data.specifications, notes=data.notes)
    session.add(rfq)
    await session.flush()
    add_notification(session, product.supplier_id, "rfq", "Nouvelle demande de devis",
                     f"{generate_anonymous_id(u['id'])} a soumis une demande pour {product.name}", rfq.id)
    await session.commit()
    return _rfq_dict(await _get_rfq_row(session, str(rfq.id)), u["id"], _get_lang(request))

async def _notify_suppliers_bg(rfq_id: str, buyer_id: str, title: str, sids: list):
    """Notification background — évite le timeout 30s sur 200 fournisseurs (latence africaine)."""
    for sid in sids:
        try:
            await create_notification(sid, "rfq", "Nouvelle demande publique",
                f"{generate_anonymous_id(buyer_id)} cherche : {title}", rfq_id)
        except Exception:
            pass

@router.post("/public", response_model=RFQOut, status_code=201)
async def create_public_rfq(data: PublicRFQCreate, request: Request, background_tasks: BackgroundTasks,
                            u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    if u.get("user_type") not in ("buyer", "admin"):
        raise HTTPException(403, "Acheteur uniquement")
    _check_text_bypass(data.title, data.description, data.specifications or "")
    cid = parse_uuid(data.category_id) if data.category_id else None
    if data.category_id and not cid:
        raise HTTPException(400, "Catégorie invalide")
    rfq = RFQ(rfq_number=_make_rfq_number(), rfq_type="public", title=data.title, description=data.description,
              category_id=cid, buyer_id=parse_uuid(u["id"]), quantity=data.quantity, unit=data.unit,
              target_price=Decimal(str(data.target_price)) if data.target_price is not None else None,
              delivery_location=data.delivery_location, delivery_deadline=_parse_deadline(data.delivery_deadline),
              specifications=data.specifications, attachments=data.attachments or [])
    session.add(rfq)
    await session.commit()
    sids = [str(i) for i in (await session.execute(select(User.id).where(
        User.user_type == "supplier", User.account_status == "active").limit(200))).scalars()]
    background_tasks.add_task(_notify_suppliers_bg, str(rfq.id), u["id"], data.title, sids)
    return _rfq_dict(await _get_rfq_row(session, str(rfq.id)), u["id"], _get_lang(request))

async def _page(session: AsyncSession, conds: list, page: int, limit: int, viewer: str, lang: str) -> dict:
    rows = (await session.execute(_rfq_query().where(*conds).order_by(RFQ.created_at.desc())
            .offset((page - 1) * limit).limit(limit))).all()
    total = (await session.execute(select(func.count()).select_from(RFQ).where(*conds))).scalar_one()
    return {"items": [_rfq_dict(r, viewer, lang) for r in rows], "total": total, "page": page, "limit": limit}

@router.get("/mine")
async def get_my_rfqs(
    request: Request,
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    u: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conds = [RFQ.buyer_id == parse_uuid(u["id"])]
    if status:
        conds.append(RFQ.status == status)
    return await _page(session, conds, page, limit, u["id"], _get_lang(request))

@router.get("/public")
async def get_public_rfqs(
    request: Request,
    category_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    u: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if u.get("user_type") not in ("supplier", "admin"):
        raise HTTPException(403, "Fournisseur uniquement")
    if u.get("user_type") == "supplier" and not u.get("account_status") == "active":
        raise HTTPException(403, "Compte fournisseur non approuve")
    # « comparing » = au moins un devis reçu : une RFQ publique reste ouverte aux autres fournisseurs
    conds = [RFQ.rfq_type == "public", RFQ.status.in_(("open", "comparing"))]
    if category_id:
        conds.append(RFQ.category_id == parse_uuid(category_id))
    return await _page(session, conds, page, limit, u["id"], _get_lang(request))

@router.get("")
async def get_rfqs_compat(request: Request, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    uid = parse_uuid(u["id"])
    rows = (await session.execute(_rfq_query().where(or_(RFQ.buyer_id == uid, RFQ.supplier_id == uid))
            .order_by(RFQ.created_at.desc()).limit(100))).all()
    lang = _get_lang(request)
    return [_rfq_dict(r, u["id"], lang) for r in rows]

@router.get("/{rfq_id}", response_model=RFQOut)
async def get_rfq(rfq_id: str, request: Request, u: dict = Depends(get_current_user),
                  session: AsyncSession = Depends(get_session)):
    row = await _get_rfq_row(session, rfq_id)
    rfq = row[0]
    is_buyer = str(rfq.buyer_id) == u["id"]
    is_supplier = rfq.supplier_id is not None and str(rfq.supplier_id) == u["id"]
    is_admin = u.get("user_type") == "admin"
    is_public_supplier = (
        rfq.rfq_type == "public" and u.get("user_type") == "supplier" and u.get("account_status") == "active"
    )
    if not (is_buyer or is_supplier or is_admin or is_public_supplier):
        raise HTTPException(403, "Acces refuse")
    return _rfq_dict(row, u["id"], _get_lang(request))

@router.post("/{rfq_id}/cancel")
async def cancel_rfq(rfq_id: str, u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    rid = parse_uuid(rfq_id)
    rfq = (await session.execute(select(RFQ).where(RFQ.id == rid).with_for_update())).scalar_one_or_none() if rid else None
    if not rfq:
        raise HTTPException(404, "RFQ non trouvee")
    if str(rfq.buyer_id) != u["id"] and u.get("user_type") != "admin":
        raise HTTPException(403, "Acheteur uniquement")
    if rfq.status in ("accepted", "ordered", "closed", "cancelled"):
        raise HTTPException(400, "RFQ deja finalisee")
    rfq.status = "cancelled"
    await session.execute(update(Quotation).where(Quotation.rfq_id == rid, Quotation.status == "pending")
                          .values(status="rejected"))
    if rfq.supplier_id:
        add_notification(session, rfq.supplier_id, "rfq", "Demande annulee",
                         f"La demande {rfq.rfq_number} a ete annulee par l'acheteur", rid)
    await session.commit()
    return {"message": "RFQ annulee"}

@router.post("/{rfq_id}/quote")
async def legacy_quote(rfq_id: str, u: dict = Depends(get_current_user)):
    raise HTTPException(308, detail="Utilisez POST /quotations/{rfq_id}",
        headers={"Location": f"/quotations/{rfq_id}"})

@router.put("/{rfq_id}/accept")
@router.post("/{rfq_id}/accept")
async def legacy_accept(rfq_id: str, u: dict = Depends(get_current_user)):
    raise HTTPException(308, detail="Utilisez POST /quotations/{quotation_id}/accept",
        headers={"Location": f"/quotations/{rfq_id}/accept"})

@router.put("/{rfq_id}/reject")
@router.post("/{rfq_id}/reject")
async def legacy_reject(rfq_id: str, u: dict = Depends(get_current_user)):
    raise HTTPException(308, detail="Utilisez POST /quotations/{quotation_id}/reject",
        headers={"Location": f"/quotations/{rfq_id}/reject"})
