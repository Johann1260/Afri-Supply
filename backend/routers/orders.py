from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from typing import Optional, List
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

import hmac

from db.models import CartItem, Dispute, Order, OrderTracking, Product, TradeAssurance, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user
from models.order import OrderCancel, OrderCreate, OrderDeliver, OrderOut, OrderReceive, OrderShip, OrderStockout
from pydantic import BaseModel as _BM2, Field as _Field
from models.common import TrackingEvent
from services.bypass_service import generate_anonymous_id, localize_anonymous_id
from services.notification_service import add_notification
from services import delivery_service as delivery
from services import invoice_service as invoice
from services import order_service as svc
from config import get_settings

settings = get_settings()

router = APIRouter(prefix="/orders", tags=["orders"])

def _get_lang(request) -> str:
    accept = getattr(request, "headers", {}).get("accept-language", "fr") if request else "fr"
    return accept[:2].lower() if accept else "fr"

async def _with_names_en(session: AsyncSession, dicts: list[dict]) -> list[dict]:
    """Site bilingue : ajoute à chaque ligne le nom anglais actuel du produit (product_name_en)."""
    pids = {it["product_id"] for d in dicts for it in d.get("items", []) if it.get("product_id")}
    if not pids:
        return dicts
    names = dict((await session.execute(
        select(Product.id, Product.name_en).where(Product.id.in_([parse_uuid(str(p)) for p in pids])))).all())
    names = {str(k): v for k, v in names.items()}
    for d in dicts:
        for it in d.get("items", []):
            it["product_name_en"] = names.get(str(it.get("product_id"))) if it.get("product_id") else None
    return dicts

def _order_dict(order: Order, viewer_id: str, lang: str = "fr") -> dict:
    """Commande → format API historique. Les noms des parties sont des identifiants
    anonymes calculés (jamais stockés) ; celui du lecteur reste le sien."""
    o = row_to_dict(order)
    o["items"] = [row_to_dict(i, exclude=("id", "order_id")) for i in order.items]
    for role in ("buyer", "supplier"):
        anon = generate_anonymous_id(o[f"{role}_id"])
        o[f"{role}_name"] = anon if o[f"{role}_id"] == viewer_id else localize_anonymous_id(anon, lang)
    is_buyer = o["buyer_id"] == viewer_id
    if not is_buyer:
        o.pop("delivery_code", None)              # le code ne sert que si l'acheteur le donne
    if o["supplier_id"] == viewer_id:
        o["supplier_net"] = float(order.total - order.commission_amount)
    else:
        o.pop("commission_rate", None); o.pop("commission_amount", None)
    if is_buyer and order.status not in IN_DELIVERY:
        o.pop("delivery_code", None)              # affiché seulement pendant la livraison
    o["is_late"] = bool(order.ship_by and order.ship_by < svc.now() and order.status in PRE_SHIPMENT)
    o["actions"] = _actions(order, viewer_id)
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
    return await _with_names_en(session, [_order_dict(o, u["id"], lang) for o in orders])

_INVOICE_COLS = ("Facture", "Date", "Sens", "Vendeur", "NIU vendeur", "RCCM vendeur", "Acheteur", "NIU acheteur",
                  "Statut", "Marchandise TTC", "Livraison TTC", "Total HT", "TVA", "Total TTC", "Remboursé")

@router.get("/invoices")
async def list_invoices(
    request: Request,
    u: dict = Depends(get_current_user),
    date_from: Optional[str] = Query(None, description="AAAA-MM-JJ"),
    date_to: Optional[str] = Query(None, description="AAAA-MM-JJ, inclus"),
    role: Optional[str] = Query(None, pattern="^(buyer|supplier)$"),
    format: str = Query("json", pattern="^(json|csv)$"),
    session: AsyncSession = Depends(get_session),
):
    """Factures (commandes payées) de l'utilisateur, filtrables par période et par sens,
    avec l'identité fiscale des deux parties (NIU, RCCM) et le détail HT / TVA.
    format=csv : export comptable (séparateur « ; », UTF-8 avec BOM pour Excel)."""
    uid = parse_uuid(u["id"])
    if role == "buyer": who = Order.buyer_id == uid
    elif role == "supplier": who = Order.supplier_id == uid
    else: who = or_(Order.buyer_id == uid, Order.supplier_id == uid)
    q = select(Order).where(who, Order.payment_status.in_(("paid", "refunded", "partially_refunded")))
    try:
        if date_from: q = q.where(Order.created_at >= datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc))
        if date_to: q = q.where(Order.created_at < datetime.fromisoformat(date_to).replace(tzinfo=timezone.utc) + timedelta(days=1))
    except ValueError:
        raise HTTPException(400, "Date invalide (AAAA-MM-JJ)")
    orders = (await session.execute(q.order_by(Order.created_at.desc()).limit(2000))).scalars().all()
    ids = {o.buyer_id for o in orders} | {o.supplier_id for o in orders}
    people = {p.id: p for p in (await session.execute(select(User).where(User.id.in_(ids)))).scalars()} if ids else {}
    lang = _get_lang(request)
    rows = []
    for o in orders:
        seller, buyer = people.get(o.supplier_id), people.get(o.buyer_id)
        ttc = Decimal(str(o.total))
        ht, tva = invoice.split_vat(ttc) if seller is not None and seller.vat_registered else (ttc, Decimal(0))
        d = _order_dict(o, u["id"], lang)
        d.update({
            "direction": "purchase" if str(o.buyer_id) == u["id"] else "sale",
            "seller_legal_name": (seller.company_name or seller.full_name) if seller else None,
            "seller_nui": seller.nui if seller else None, "seller_rccm": seller.rc_number if seller else None,
            "buyer_legal_name": (buyer.company_name or buyer.full_name) if buyer else None,
            "buyer_nui": buyer.nui if buyer else None,
            "total_ht": float(ht), "total_vat": float(tva),
        })
        rows.append(d)
    if format == "json":
        return rows
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(_INVOICE_COLS)
    num = lambda v: f"{Decimal(str(v or 0)):.0f}"
    for d in rows:
        w.writerow([d["order_number"], str(d["created_at"])[:10], "Achat" if d["direction"] == "purchase" else "Vente",
                    d["seller_legal_name"] or "", d["seller_nui"] or "", d["seller_rccm"] or "",
                    d["buyer_legal_name"] or "", d["buyer_nui"] or "", d["status"],
                    num(d["subtotal"]), num(d["delivery_fee"]), num(d["total_ht"]), num(d["total_vat"]),
                    num(d["total"]), num(d.get("refunded_amount"))])
    name = f"factures_{date_from or 'debut'}_{date_to or 'aujourdhui'}.csv"
    return Response(content="﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})

@router.get("/{order_id}", response_model=OrderOut)
async def get_order(order_id: str, request: Request, u: dict = Depends(get_current_user),
                    session: AsyncSession = Depends(get_session)):
    order = await _get_order_as_party(session, order_id, u)
    return (await _with_names_en(session, [_order_dict(order, u["id"], _get_lang(request))]))[0]

# Étapes de préparation que le fournisseur déclare librement (sans effet sur l'argent).
# Tout ce qui touche à l'argent passe par un endpoint dédié : accept, cancel, ship, deliver,
# receive, stockout. Ainsi aucun statut « livré » ou « terminé » ne s'obtient d'un simple PUT.
VALID_TRANSITIONS = {
    "confirmed":     ["processing"],
    "processing":    ["quality_check"],
    "quality_check": ["processing"],
    "shipped":       ["in_transit"],
}
PRE_SHIPMENT = ("pending", "confirmed", "processing", "quality_check")
IN_DELIVERY = ("shipped", "in_transit")
MAX_CODE_ATTEMPTS = 5


def _actions(order: Order, viewer_id: str) -> list[str]:
    """Actions possibles pour le lecteur : l'interface n'affiche que ces boutons."""
    is_buyer, is_supplier = str(order.buyer_id) == viewer_id, str(order.supplier_id) == viewer_id
    late = bool(order.ship_by and order.ship_by < svc.now())
    a: list[str] = []
    paid = order.payment_status == "paid"
    if is_supplier:
        if order.status == "pending" and paid: a += ["accept", "cancel"]
        if order.status in ("confirmed", "processing", "quality_check"): a += ["ship", "stockout", "cancel"]
        if order.status in ("confirmed", "processing", "quality_check"): a += ["status"]
        if order.status in ("processing", "quality_check") and not order.prepared_at: a += ["prepared"]
        if order.status in IN_DELIVERY:
            a += ["status"] if order.status == "shipped" else []
            if order.delivery_code_attempts < MAX_CODE_ATTEMPTS: a.append("deliver")
    if is_buyer:
        if order.status == "pending" and order.payment_status == "pending": a.append("pay")
        if order.status == "pending" or (order.status in PRE_SHIPMENT and late): a.append("cancel")
        if order.status in IN_DELIVERY + ("delivered",) and order.ta_status == "held": a.append("receive")
        if order.status in ("delivered", "completed"): a += ["review", "reorder"]
        elif order.status == "cancelled": a.append("reorder")
    return a


@router.put("/{order_id}/status")
async def update_status(order_id: str, status: str, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    """Étapes de préparation du fournisseur : confirmed → processing ↔ quality_check, shipped → in_transit."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]:
        raise HTTPException(403, "Fournisseur uniquement")
    current = order.status
    allowed = VALID_TRANSITIONS.get(current, [])
    if status not in allowed:
        raise HTTPException(400, f"Transition {current} → {status} non autorisée ici. Autorisés : {allowed}. "
                                 "Accepter, expédier, livrer, annuler et réceptionner ont leurs propres actions.")
    order.status = status
    session.add(OrderTracking(order_id=order.id, status=status, description=f"Statut : {current} → {status}",
                              actor_id=parse_uuid(u["id"])))
    add_notification(session, order.buyer_id, "order", f"Commande {order.order_number}",
                     {"processing": "Commande en préparation.", "quality_check": "Contrôle qualité en cours.",
                      "in_transit": "Votre commande est en route."}.get(status, f"Statut : {status}"), order.id)
    await session.commit()
    return {"message": f"Statut → {status}", "transitions": VALID_TRANSITIONS.get(status, [])}


@router.post("/{order_id}/prepared")
async def mark_prepared(order_id: str, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    """Le fournisseur signale la commande prête à partir (F5.4) ; les certificats se joignent à part."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]:
        raise HTTPException(403, "Fournisseur uniquement")
    if order.status not in ("processing", "quality_check"):
        raise HTTPException(400, "La commande doit être en préparation")
    if order.prepared_at:
        raise HTTPException(400, "Commande déjà signalée prête")
    order.prepared_at = datetime.now(timezone.utc)
    session.add(OrderTracking(order_id=order.id, status=order.status, description="Commande préparée, prête à l'expédition",
                              actor_id=parse_uuid(u["id"])))
    add_notification(session, order.buyer_id, "order", f"Commande {order.order_number}",
                     "Votre commande est préparée et sera bientôt expédiée.", order.id)
    await session.commit()
    from services.notification_prefs import dispatch
    await dispatch(session, order.buyer_id, "order", f"Commande {order.order_number} préparée — AfriSupply",
                   f"AfriSupply : votre commande {order.order_number} est préparée et sera bientôt expédiée.")
    return {"message": "Commande signalée prête", "prepared_at": order.prepared_at.isoformat()}


@router.post("/{order_id}/accept")
async def accept_order(order_id: str, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    """Le fournisseur accepte : il s'engage à expédier avant la date limite (délai le plus long des produits)."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]: raise HTTPException(403, "Fournisseur uniquement")
    if order.status != "pending": raise HTTPException(400, "Seule une commande en attente peut être acceptée")
    if order.payment_status != "paid": raise HTTPException(400, "Commande non payée")
    pids = [i.product_id for i in order.items if i.product_id]
    lead = max((await session.execute(select(Product.lead_time_days).where(Product.id.in_(pids)))).scalars().all()
               or [3])
    t = svc.now()
    order.status, order.accepted_at, order.ship_by = "confirmed", t, t + timedelta(days=int(lead))
    session.add(OrderTracking(order_id=order.id, status="confirmed", actor_id=parse_uuid(u["id"]),
                              description=f"Acceptée — expédition promise avant le {order.ship_by:%d/%m/%Y}"))
    add_notification(session, order.buyer_id, "order", f"Commande acceptée — {order.order_number}",
                     f"Le fournisseur prépare votre commande et s'engage à l'expédier avant le "
                     f"{order.ship_by:%d/%m/%Y}.", order.id)
    await session.commit()
    return {"message": "Commande acceptée", "ship_by": order.ship_by.isoformat()}


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: str, data: OrderCancel, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    """Acheteur : tant que le fournisseur n'a pas accepté, ou si l'expédition est en retard.
    Fournisseur : tant que la commande n'est pas expédiée, avec un motif. Toujours remboursée si payée."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if "cancel" not in _actions(order, u["id"]):
        if str(order.buyer_id) == u["id"] and order.status in PRE_SHIPMENT:
            raise HTTPException(400, "Le fournisseur a accepté la commande : annulation possible seulement si "
                                     "l'expédition dépasse la date promise. Sinon, contactez le fournisseur.")
        raise HTTPException(400, "Cette commande ne peut plus être annulée")
    by = "buyer" if str(order.buyer_id) == u["id"] else "supplier"
    await svc.cancel_order(session, order, by=by, reason=data.reason.strip(), actor_id=parse_uuid(u["id"]))
    await session.commit()
    return {"message": "Commande annulée", "refunded": float(order.total) if order.payment_status == "refunded" else 0}


@router.post("/{order_id}/stockout")
async def declare_stockout(order_id: str, data: OrderStockout, u: dict = Depends(get_current_user),
                           session: AsyncSession = Depends(get_session)):
    """Rupture partielle avant expédition : quantités livrables déclarées, différence remboursée."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]: raise HTTPException(403, "Fournisseur uniquement")
    if order.status not in ("confirmed", "processing", "quality_check"):
        raise HTTPException(400, "Rupture déclarable après acceptation et avant expédition")
    available = {}
    for line in data.lines:
        pid = parse_uuid(line.product_id)
        if not pid or not any(i.product_id == pid for i in order.items):
            raise HTTPException(400, "Produit absent de la commande")
        available[pid] = line.available_quantity
    try:
        refund = await svc.apply_stockout(session, order, available)
    except ValueError as e:
        raise HTTPException(400, str(e))
    await session.commit()
    return {"message": "Rupture enregistrée", "refunded": float(refund), "total": float(order.total)}


@router.post("/{order_id}/ship")
async def ship_order(order_id: str, data: OrderShip, u: dict = Depends(get_current_user),
                     session: AsyncSession = Depends(get_session)):
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]: raise HTTPException(403, "Fournisseur uniquement")
    if order.status not in ("confirmed", "processing", "quality_check"):
        raise HTTPException(400, "Expédition possible après acceptation uniquement")
    order.status, order.shipped_at = "shipped", svc.now()
    order.carrier, order.tracking_number = data.carrier.strip(), (data.tracking_number or "").strip() or None
    session.add(OrderTracking(order_id=order.id, status="shipped", actor_id=parse_uuid(u["id"]),
                              description=f"Expédiée via {order.carrier}"
                                          + (f" — suivi {order.tracking_number}" if order.tracking_number else "")))
    add_notification(session, order.buyer_id, "order", f"Commande expédiée — {order.order_number}",
                     f"Transporteur : {order.carrier}"
                     + (f", suivi {order.tracking_number}" if order.tracking_number else "")
                     + ". À la livraison, donnez votre code de réception seulement si la marchandise est là.",
                     order.id)
    await session.commit()
    return {"message": "Commande expédiée"}


async def _mark_delivered(session: AsyncSession, order: Order, note: str, actor_id=None) -> None:
    t = svc.now()
    order.status, order.delivered_at = "delivered", t
    # Le délai de protection acheteur démarre à la livraison
    await session.execute(update(TradeAssurance).where(
        TradeAssurance.order_id == order.id, TradeAssurance.status == "held").values(
        hold_until=t + timedelta(days=settings.escrow_hold_days)))
    session.add(OrderTracking(order_id=order.id, status="delivered", description=note, actor_id=actor_id))


@router.post("/{order_id}/deliver")
async def deliver_order(order_id: str, data: OrderDeliver, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    """Le fournisseur (ou son livreur) saisit le code que l'acheteur lui donne à la remise.
    Sans le bon code, la commande ne peut pas être déclarée livrée."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.supplier_id) != u["id"]: raise HTTPException(403, "Fournisseur uniquement")
    if order.status not in IN_DELIVERY: raise HTTPException(400, "Commande non expédiée")
    if order.delivery_code_attempts >= MAX_CODE_ATTEMPTS:
        raise HTTPException(429, "Trop d'essais : l'acheteur doit confirmer lui-même la réception")
    if not order.delivery_code or not hmac.compare_digest(order.delivery_code, data.code):
        order.delivery_code_attempts += 1
        left = MAX_CODE_ATTEMPTS - order.delivery_code_attempts
        await session.commit()
        raise HTTPException(400, f"Code incorrect ({left} essai(s) restant(s))")
    order.delivery_proof = data.proof_url
    await _mark_delivered(session, order, "Livrée — code de réception vérifié", parse_uuid(u["id"]))
    add_notification(session, order.buyer_id, "order", f"Livraison confirmée — {order.order_number}",
        f"Vérifiez la marchandise et indiquez si elle est conforme. Sans réponse sous "
        f"{settings.escrow_hold_days} jours, le fournisseur sera payé.", order.id)
    await session.commit()
    return {"message": "Livraison enregistrée"}


@router.post("/{order_id}/receive")
async def receive_order(order_id: str, data: OrderReceive, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    """L'acheteur réceptionne : conforme → le fournisseur est payé ; partielle ou non conforme → litige."""
    order = await _get_order_as_party(session, order_id, u, for_update=True)
    if str(order.buyer_id) != u["id"]: raise HTTPException(403, "Acheteur uniquement")
    if order.status not in IN_DELIVERY + ("delivered",): raise HTTPException(400, "Commande pas encore expédiée")
    if data.status != "conforming" and not (data.note or "").strip():
        raise HTTPException(400, "Décrivez ce qui manque ou ce qui ne va pas")
    ta = await svc.lock_order_ta(session, order.id)
    if ta is None or ta.status != "held": raise HTTPException(400, "Réception déjà traitée")
    t = svc.now()
    order.reception_status, order.reception_note, order.received_at = data.status, (data.note or "")[:2000], t
    if order.status != "delivered":
        await _mark_delivered(session, order, "Réception confirmée par l'acheteur", parse_uuid(u["id"]))
    if data.status == "conforming":
        ta.buyer_confirmed = True
        await svc.release_escrow(session, order, ta, note="Réception conforme confirmée par l'acheteur")
        msg = "Merci ! Le fournisseur va être payé. Vous pouvez maintenant noter la commande."
    else:
        ta.status, order.ta_status, order.status = "disputed", "disputed", "disputed"
        label = "Livraison partielle" if data.status == "partial" else "Marchandise non conforme"
        session.add(Dispute(ta_id=ta.id, order_id=order.id, buyer_id=order.buyer_id, supplier_id=order.supplier_id,
                            reason=label, description=data.note.strip()[:5000]))
        session.add(OrderTracking(order_id=order.id, status="disputed", actor_id=parse_uuid(u["id"]),
                                  description=f"{label} signalée — fonds bloqués jusqu'à la décision"))
        add_notification(session, order.supplier_id, "order", f"Réception contestée — {order.order_number}",
                         f"{label} : {data.note.strip()[:300]}. Les fonds restent bloqués ; AfriSupply vous "
                         "contactera.", order.id)
        msg = "Signalement enregistré : les fonds restent bloqués et AfriSupply arbitre sous 72 h ouvrées."
    await session.commit()
    return {"message": msg, "status": order.status}

@router.post("/{order_id}/reorder")
async def reorder(order_id: str, u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Recommander : remet au panier les articles encore disponibles, aux prix actuels."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    oid = parse_uuid(order_id)
    order = await session.get(Order, oid) if oid else None
    if not order or str(order.buyer_id) != u["id"]: raise HTTPException(404, "Commande non trouvée")
    added, missing = [], []
    for it in order.items:
        p = await session.get(Product, it.product_id) if it.product_id else None
        if not p or not (p.is_approved and p.is_available) or p.stock_quantity < 1:
            missing.append(it.product_name); continue
        qty = max(min(it.quantity, p.stock_quantity), p.min_order_quantity or 1)
        await session.execute(pg_insert(CartItem).values(user_id=order.buyer_id, product_id=p.id, quantity=qty)
            .on_conflict_do_update(index_elements=["user_id", "product_id"], set_={"quantity": qty}))
        added.append(p.name)
    await session.commit()
    return {"added": added, "unavailable": missing}

@router.get("/{order_id}/invoice")
async def get_invoice(order_id: str, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    row = await _get_order_as_party(session, order_id, u)
    if row.payment_status == "pending": raise HTTPException(400, "Facture disponible uniquement après paiement")
    order = row_to_dict(row)
    order["items"] = [row_to_dict(i) for i in row.items]
    cols = ("company_name", "full_name", "city", "country", "nui", "rc_number", "vat_registered")
    def party(user: User) -> dict:
        return {c: getattr(user, c) for c in cols}
    seller, buyer = await session.get(User, row.supplier_id), await session.get(User, row.buyer_id)
    pdf = invoice.build_invoice(order, party(seller), party(buyer))
    return Response(content=pdf, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Facture_{row.order_number}.pdf"'})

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
