from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from typing import Optional, List
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Order, OrderTracking, Product, TradeAssurance
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user
from models.order import OrderCreate, OrderOut
from pydantic import BaseModel as _BM2, Field as _Field
from models.common import TrackingEvent
from services.bypass_service import generate_anonymous_id, localize_anonymous_id
from services.notification_service import add_notification
from services import delivery_service as delivery
from config import get_settings

settings = get_settings()

router = APIRouter(prefix="/orders", tags=["orders"])

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

def _order_dict(order: Order, viewer_id: str, lang: str = "fr") -> dict:
    """Commande → format API historique. Les noms des parties sont des identifiants
    anonymes calculés (jamais stockés) ; celui du lecteur reste le sien."""
    o = row_to_dict(order)
    o["items"] = [row_to_dict(i, exclude=("id", "order_id")) for i in order.items]
    for role in ("buyer", "supplier"):
        anon = generate_anonymous_id(o[f"{role}_id"])
        o[f"{role}_name"] = anon if o[f"{role}_id"] == viewer_id else localize_anonymous_id(anon, lang)
    return o

async def _get_order_as_party(session: AsyncSession, order_id: str, u: dict, for_update: bool = False) -> Order:
    oid = parse_uuid(order_id)
    q = select(Order).where(Order.id == oid)
    if for_update:
        q = q.with_for_update()  # transitions de statut concurrentes : une seule gagne
    order = (await session.execute(q)).scalar_one_or_none() if oid else None
    if not order: raise HTTPException(404, "Commande non trouvée")
    if u["id"] not in (str(order.buyer_id), str(order.supplier_id)):
        raise HTTPException(403, "Accès refusé")
    return order

@router.post("", response_model=List[OrderOut])
async def create_orders(data: OrderCreate, u: dict = Depends(get_current_user)):
    """Obsolète : les commandes sont créées après confirmation du paiement
    (webhook Stripe ou confirmation Mobile Money par un admin)."""
    raise HTTPException(
        410,
        "Cet endpoint est obsolète. Les commandes sont créées automatiquement après confirmation du paiement."
    )

@router.get("", response_model=List[OrderOut])
async def get_orders(
    request: Request,
    u: dict = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
    after_cursor: Optional[str] = None,  # created_at ISO de la dernière commande reçue
    session: AsyncSession = Depends(get_session),
):
    lang = _get_lang(request)
    uid = parse_uuid(u["id"])
    q = select(Order).where(or_(Order.buyer_id == uid, Order.supplier_id == uid))
    if after_cursor:
        try:
            q = q.where(Order.created_at < datetime.fromisoformat(after_cursor))
        except ValueError:
            raise HTTPException(400, "Curseur invalide")
    orders = (await session.execute(q.order_by(Order.created_at.desc()).limit(limit))).scalars().all()
    return [_order_dict(o, u["id"], lang) for o in orders]

@router.get("/{order_id}", response_model=OrderOut)
async def get_order(order_id: str, request: Request, u: dict = Depends(get_current_user),
                    session: AsyncSession = Depends(get_session)):
    order = await _get_order_as_party(session, order_id, u)
    return _order_dict(order, u["id"], _get_lang(request))

VALID_TRANSITIONS = {
    "pending":       ["confirmed", "cancelled"],
    "confirmed":     ["processing", "cancelled"],
    "processing":    ["quality_check", "shipped", "cancelled"],
    "quality_check": ["shipped", "processing"],
    "shipped":       ["in_transit", "delivered"],
    "in_transit":    ["delivered"],
    "delivered":     ["completed", "disputed"],
    "completed":     [],
    "cancelled":     [],
    "disputed":      ["completed", "refunded"],
}
# Rôle requis pour chaque statut cible — tout statut absent est refusé (fail-closed)
ROLE_FOR_STATUS = {
    "confirmed": "supplier", "processing": "supplier", "quality_check": "supplier",
    "shipped": "supplier", "in_transit": "supplier",
    "delivered": "any",
    "completed": "buyer", "disputed": "buyer",
    "cancelled": "supplier",
}

@router.put("/{order_id}/status")
async def update_status(order_id: str, status: str, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    """pending → confirmed → processing → quality_check → shipped → in_transit → delivered → completed."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    is_buyer = str(order.buyer_id) == u["id"]
    is_supplier = str(order.supplier_id) == u["id"]
    current = order.status
    allowed = VALID_TRANSITIONS.get(current, [])
    if status not in allowed:
        raise HTTPException(400, f"Transition {current} → {status} non autorisée. Autorisés: {allowed}")
    role = ROLE_FOR_STATUS.get(status)
    if role is None:
        # ex. "refunded" : décision d'arbitrage réservée à l'administration
        raise HTTPException(403, "Transition réservée à l'administration")
    if role == "supplier" and not is_supplier:
        raise HTTPException(403, "Fournisseur uniquement")
    if role == "buyer" and not is_buyer:
        raise HTTPException(403, "Acheteur uniquement")
    if status == "completed" and order.ta_status in ("held", "disputed"):
        # Sous Trade Assurance, la clôture passe par la confirmation de livraison (libération des fonds)
        raise HTTPException(400, "Commande sous Trade Assurance : confirmez la livraison via la protection acheteur")
    now = datetime.now(timezone.utc)
    order.status = status
    if status == "shipped": order.shipped_at = now
    if status == "delivered":
        order.delivered_at = now
        # Le délai de protection acheteur démarre à la livraison, pas au paiement
        await session.execute(update(TradeAssurance).where(
            TradeAssurance.order_id == order.id, TradeAssurance.status == "held").values(
            hold_until=now + timedelta(days=settings.escrow_hold_days)))
        add_notification(session, order.buyer_id, "order", f"Livraison déclarée — {order.order_number}",
            f"Vérifiez la marchandise : vous avez {settings.escrow_hold_days} jours pour confirmer la réception "
            f"ou ouvrir un litige. Sans réponse, le fournisseur sera payé.", order.id)
    if status == "completed": order.completed_at = now
    if status == "cancelled" and order.payment_status == "paid":
        # Annulation d'une commande payée : stock remis, séquestre rendu à l'acheteur
        for it in order.items:
            if it.product_id:
                await session.execute(update(Product).where(Product.id == it.product_id).values(
                    stock_quantity=Product.stock_quantity + it.quantity))
        await session.execute(update(TradeAssurance).where(TradeAssurance.order_id == order.id)
                              .values(status="refunded"))
        order.ta_status = "refunded"
        order.payment_status = "refunded"
        delivery.add_refund(session, buyer_id=order.buyer_id, amount=order.total, reason="order_cancelled",
                            details=f"Annulation de {order.order_number}", order_id=order.id,
                            payment_transaction_id=order.payment_transaction_id)
        add_notification(session, order.buyer_id, "order", f"Commande annulée — {order.order_number}",
            f"Le fournisseur a annulé la commande. {order.total:,.0f} XAF vous seront remboursés "
            f"sur le moyen de paiement utilisé.", order.id)
    session.add(OrderTracking(order_id=order.id, status=status,
                              description=f"Statut changé: {current} → {status}",
                              actor_id=parse_uuid(u["id"])))
    other = order.buyer_id if is_supplier else order.supplier_id
    add_notification(session, other, "order", f"Commande {order.order_number}",
                     f"Statut mis à jour: {status}", order.id)
    await session.commit()  # statut + suivi + notification : tout ou rien
    return {"message": f"Statut → {status}", "transitions": VALID_TRANSITIONS.get(status, [])}

@router.get("/{order_id}/invoice")
async def get_invoice(order_id: str, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    row = await _get_order_as_party(session, order_id, u)
    if str(row.buyer_id) != u["id"]: raise HTTPException(403, "Accès refusé")
    if row.payment_status != "paid": raise HTTPException(400, "Facture disponible uniquement après paiement")
    order = _order_dict(row, u["id"])
    # Génération PDF simple
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from io import BytesIO
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20*mm, rightMargin=20*mm, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>FACTURE — AfriSupply</b>", styles["Title"]),
        Spacer(1, 6*mm),
        Paragraph(f"N° : {order['order_number']}", styles["Normal"]),
        Paragraph(f"Date : {order['created_at'][:10]}", styles["Normal"]),
        Paragraph(f"Acheteur : {order['buyer_name']}", styles["Normal"]),
        Paragraph(f"Fournisseur : {order['supplier_name']}", styles["Normal"]),
        Spacer(1, 6*mm),
    ]
    data = [["Produit", "Qté", "Prix unit.", "Sous-total"]]
    for item in order.get("items", []):
        data.append([item["product_name"], str(item["quantity"]), f"{item['price']:,.0f} XAF", f"{item['subtotal']:,.0f} XAF"])
    if order.get("delivery_fee"):
        data.append(["Livraison" + (f" — {order['shipping_city']}" if order.get("shipping_city") else ""), "", "",
                     f"{order['delivery_fee']:,.0f} XAF"])
    data.append(["", "", "TOTAL", f"{order['total']:,.0f} XAF"])
    t = Table(data, colWidths=[90*mm, 20*mm, 30*mm, 30*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0), colors.HexColor("#034168")),
        ("TEXTCOLOR",(0,0),(-1,0), colors.white),
        ("FONTNAME",(0,0),(-1,0), "Helvetica-Bold"),
        ("GRID",(0,0),(-1,-1),0.5, colors.HexColor("#CCC")),
        ("FONTNAME",(0,-1),(-1,-1), "Helvetica-Bold"),
        ("BACKGROUND",(0,-1),(-1,-1), colors.HexColor("#F0F4F8")),
    ]))
    story.append(t)
    doc.build(story)
    return Response(content=buf.getvalue(), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Facture_{order["order_number"]}.pdf"'})

@router.get("/{order_id}/tracking")
async def get_tracking(order_id: str, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    order = await _get_order_as_party(session, order_id, u)
    rows = (await session.execute(select(OrderTracking).where(OrderTracking.order_id == order.id)
            .order_by(OrderTracking.created_at).limit(50))).scalars().all()
    return [row_to_dict(r) for r in rows]

@router.post("/{order_id}/tracking")
async def add_tracking(order_id: str, data: TrackingEvent, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    order = await _get_order_as_party(session, order_id, u)
    if str(order.supplier_id) != u["id"]: raise HTTPException(403, "Accès refusé")
    event = OrderTracking(order_id=order.id, status=data.status, description=data.description,
                          location=data.location, actor_id=parse_uuid(u["id"]))
    session.add(event)
    await session.commit()
    await session.refresh(event)
    return row_to_dict(event)

class _DeliveryFeeUpdate(_BM2):
    delivery_fee: float = _Field(..., ge=0, le=500_000, description="Frais livraison XAF (max 500 000)")

@router.put("/{order_id}/delivery-fee")
async def set_delivery_fee(order_id: str, data: _DeliveryFeeUpdate, u: dict = Depends(get_current_user),
                           session: AsyncSession = Depends(get_session)):
    """Commandes non payées (issues d'un devis) : le fournisseur fixe la livraison. total = subtotal + delivery_fee."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]: raise HTTPException(403, "Fournisseur uniquement")
    if order.payment_status == "paid":
        # La livraison a été chiffrée et payée avec la commande : la changer après coup
        # ferait payer l'acheteur hors plateforme ou fausserait le séquestre.
        raise HTTPException(409, "Livraison déjà payée avec la commande : frais non modifiables")
    if order.status not in ("confirmed", "processing"):
        raise HTTPException(400, "Frais modifiables avant expédition uniquement")
    fee = Decimal(str(data.delivery_fee))
    order.delivery_fee = fee
    order.total = order.subtotal + fee
    add_notification(session, order.buyer_id, "order", f"Frais de livraison — {order.order_number}",
                     f"Le fournisseur a fixé les frais de livraison à {fee:,.0f} XAF", order.id)
    await session.commit()
    return {"message": "Frais mis à jour", "delivery_fee": float(fee), "total": float(order.total)}
