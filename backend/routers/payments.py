from fastapi import APIRouter, Depends, HTTPException, Request
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import stripe, uuid, logging

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from db.models import CartItem, Dispute, Order, OrderItem, PaymentTransaction, Product, TradeAssurance, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, require_perm
from models.payment import CheckoutRequest, MobileMoneyRequest
from models.trade_assurance import TradeAssuranceCreate, DisputeCreate
from services.admin_log_service import log_action as _log
from services.email_service import send_email
from services.notification_service import add_notification
from services import delivery_service as delivery

from slowapi import Limiter
from slowapi.util import get_remote_address

router = APIRouter(tags=["payments"])
settings = get_settings()
stripe.api_key = settings.stripe_api_key
_limiter = Limiter(key_func=get_remote_address)
logger = logging.getLogger(__name__)

MOMO_NETWORKS = {"MTN", "Orange", "Airtel"}
_ORDER_EXTRA = ("shipping_address", "shipping_city", "shipping_country", "notes")

def _now() -> datetime:
    return datetime.now(timezone.utc)

async def _build_cart_snapshot(session: AsyncSession, user_id: str) -> list[dict]:
    """Fige le panier au moment où le paiement est initié : produits, quantités et prix.
    Seuls les produits approuvés et disponibles sont retenus. C'est ce snapshot — et lui seul —
    qui sert ensuite à créer les commandes, quel que soit l'état du panier à la confirmation."""
    rows = (await session.execute(
        select(CartItem.product_id, CartItem.quantity, Product.price, Product.name, Product.supplier_id,
               Product.stock_quantity)
        .join(Product, Product.id == CartItem.product_id)
        .where(CartItem.user_id == parse_uuid(user_id), CartItem.quantity > 0,
               Product.supplier_id != parse_uuid(user_id),  # jamais acheteur et vendeur à la fois
               Product.is_approved.is_(True), Product.is_available.is_(True)))).all()
    # Stock vérifié AVANT d'encaisser : on ne fait pas payer ce qu'on sait ne pas pouvoir livrer.
    short = [f"{name} ({stock} disponibles)" for _, qty, _, name, _, stock in rows if qty > stock]
    if short:
        raise HTTPException(409, "Stock insuffisant pour : " + ", ".join(short) + ". Ajustez votre panier.")
    # Montants en chaîne décimale : aucune perte d'arrondi entre paiement et commande
    return [{"product_id": str(pid), "quantity": int(qty), "locked_price": str(price), "locked_name": name,
             "supplier_id": str(sid)}
            for pid, qty, price, name, sid, _ in rows]

async def _priced_cart(session: AsyncSession, user_id: str, city: str | None) -> tuple[list[dict], dict]:
    """Panier figé + livraison chiffrée pour la ville. Refuse le paiement si un fournisseur ne
    livre pas cette ville : la livraison se paie avec la marchandise, jamais après."""
    if not (city or "").strip():
        raise HTTPException(400, "Choisissez la ville de livraison")
    snapshot = await _build_cart_snapshot(session, user_id)
    if not snapshot: raise HTTPException(400, "Panier vide")
    q = await delivery.quote(session, snapshot, city)
    if q["undeliverable"]:
        raise HTTPException(409, f"Livraison non disponible vers {city.strip()} pour : "
                                 f"{', '.join(q['undeliverable'])}. Retirez ces articles ou demandez un tarif au fournisseur.")
    return snapshot, q

def _quote_map(q: dict) -> dict:
    return {g["supplier_id"]: str(g["delivery_fee"]) for g in q["groups"]}

@router.get("/checkout/quote")
async def checkout_quote(city: str = "", u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    """Montant exact à payer (marchandise + livraison) pour une ville, avant tout paiement."""
    snapshot = await _build_cart_snapshot(session, u["id"])
    if not snapshot:
        return delivery.quote_out({"city": city, "groups": [], "subtotal": Decimal(0),
                                   "delivery_total": Decimal(0), "total": Decimal(0), "undeliverable": []})
    return delivery.quote_out(await delivery.quote(session, snapshot, city or None))

async def _create_orders_from_snapshot(session: AsyncSession, tx: PaymentTransaction, method: str) -> list[Order]:
    """Crée les commandes à partir du snapshot figé lors de l'initiation du paiement, DANS la
    transaction de l'appelant : réservation de stock, commandes, escrow, notifications et retrait
    du panier sont validés ensemble ou pas du tout. Le panier courant n'est jamais relu."""
    snapshot = tx.cart_snapshot or []
    if not snapshot:
        logger.error(f"Création de commandes refusée : transaction {tx.id} sans snapshot")
        return []
    qty_map: dict = {}
    price_lock: dict = {}
    for i in snapshot:
        pid = parse_uuid(i["product_id"])
        if pid is None: continue
        qty_map[pid] = qty_map.get(pid, 0) + int(i["quantity"])
        price_lock[pid] = Decimal(str(i["locked_price"]))

    # Verrou des lignes produits (ordre stable : pas d'interblocage entre deux paiements)
    prods = {p.id: p for p in (await session.execute(
        select(Product).where(Product.id.in_(list(qty_map))).order_by(Product.id).with_for_update())).scalars()}

    supplier_of = {parse_uuid(i["product_id"]): parse_uuid(i.get("supplier_id") or "") for i in snapshot}
    fees = {parse_uuid(k): Decimal(str(v)) for k, v in (tx.delivery_quote or {}).items()}
    supplier_items: dict = {}
    stock_errors: list[str] = []
    shortfall = Decimal("0")
    for pid, quantity in qty_map.items():
        p = prods.get(pid)
        if not p or p.stock_quantity < quantity:
            name = p.name if p else next((i["locked_name"] for i in snapshot if parse_uuid(i["product_id"]) == pid), str(pid))
            stock_errors.append(f"{name} ({quantity})")
            shortfall += price_lock[pid] * quantity
            continue
        p.stock_quantity -= quantity
        # Prix verrouillé au moment du paiement (évite toute divergence montant payé ↔ commande)
        supplier_items.setdefault(p.supplier_id, []).append(OrderItem(
            product_id=p.id, product_name=p.name, product_image=(p.images or [None])[0],
            unit=p.unit or "", quantity=quantity, price=price_lock[pid]))

    buyer_id = tx.user_id
    if stock_errors:
        # Fournisseurs dont plus rien n'est livrable : leur livraison payée est aussi remboursée
        lost = {supplier_of.get(pid) for pid in qty_map} - set(supplier_items) - {None}
        shortfall += sum((fees.get(sid, Decimal("0")) for sid in lost), Decimal("0"))
        delivery.add_refund(session, buyer_id=buyer_id, amount=shortfall, reason="stock_shortfall",
                            details="Rupture au paiement : " + "; ".join(stock_errors),
                            payment_transaction_id=tx.id)
        add_notification(session, buyer_id, "order", "Rupture de stock : remboursement enregistré",
            f"Articles plus disponibles au moment du paiement : {'; '.join(stock_errors)}. "
            f"{shortfall:,.0f} XAF vous seront remboursés sur le moyen de paiement utilisé.")

    orders: list[Order] = []
    for sid, items in supplier_items.items():
        subtotal = sum((i.price * i.quantity for i in items), Decimal("0"))
        fee = fees.get(sid, Decimal("0"))  # livraison payée avec la marchandise
        oid = uuid.uuid4()
        # Commande payée = « pending » : le fournisseur doit l'accepter (ou l'annuler, ce qui rembourse).
        # Tout paiement est séquestré : le fournisseur n'est payé qu'après la livraison.
        order = Order(id=oid, order_number=f"AS-{_now():%Y%m%d}-{str(oid)[:8].upper()}",
            buyer_id=buyer_id, supplier_id=sid, payment_transaction_id=tx.id,
            status="pending", payment_status="paid", payment_method=method,
            subtotal=subtotal, delivery_fee=fee, total=subtotal + fee,
            trade_assurance=True, ta_status="held",
            **{k: getattr(tx, k) or "" for k in _ORDER_EXTRA})
        order.items = items
        session.add(order)
        # hold_until est repoussé à la livraison (orders.update_status) ; d'ici là rien n'est libéré
        session.add(TradeAssurance(order_id=oid, buyer_id=buyer_id, supplier_id=sid, amount=subtotal + fee,
                                   hold_until=_now() + timedelta(days=settings.escrow_hold_days)))
        add_notification(session, sid, "order", f"Nouvelle commande {order.order_number}",
                         f"Commande payée de {subtotal:,.0f} XAF + {fee:,.0f} XAF de livraison : "
                         f"acceptez-la pour lancer la préparation.", oid)
        orders.append(order)

    # Ne retirer du panier que les articles payés : ceux ajoutés après l'initiation y restent.
    await session.execute(delete(CartItem).where(CartItem.user_id == buyer_id,
                                                 CartItem.product_id.in_(list(qty_map))))
    await session.flush()
    return orders

async def _email_suppliers(session: AsyncSession, orders: list[Order]) -> None:
    """Après validation uniquement (après le commit) : un email ne se rattrape pas."""
    if not orders: return
    emails = dict((await session.execute(select(User.id, User.email).where(
        User.id.in_([o.supplier_id for o in orders])))).all())
    for o in orders:
        try:
            if emails.get(o.supplier_id):
                await send_email(emails[o.supplier_id], f"Nouvelle commande {o.order_number} — AfriSupply",
                    f"<p>Vous avez reçu une nouvelle commande <b>{o.order_number}</b> "
                    f"d'un montant de <b>{o.total:,.0f} XAF</b>.</p>"
                    f"<p>Connectez-vous à votre tableau de bord pour la traiter.</p>")
        except Exception:
            pass  # notifications non bloquantes

@router.post("/checkout/session")
@_limiter.limit("10/minute")
async def create_session(data: CheckoutRequest, request: Request, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    if not settings.stripe_api_key:
        raise HTTPException(503, "Paiement par carte non disponible")
    # Snapshot figé AVANT la création de la session : montant Stripe et commandes en dérivent tous deux.
    cart_snapshot, q = await _priced_cart(session, u["id"], data.shipping_city)
    total = q["total"]
    total_usd = round(float(total) / settings.xaf_usd_rate, 2)
    try:
        s = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[{"price_data": {"currency": "usd",
                "product_data": {"name": "AfriSupply Order"},
                "unit_amount": int(total_usd * 100)}, "quantity": 1}],
            mode="payment",
            success_url=f"{data.origin_url}/checkout?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{data.origin_url}/cart",
            metadata={"user_id": u["id"], "cart_total_xaf": str(total)}
        )
    except stripe.error.StripeError as e:
        raise HTTPException(502, f"Erreur paiement: {str(e)[:200]}")
    session.add(PaymentTransaction(
        user_id=parse_uuid(u["id"]), payment_type="stripe", status="initiated", session_id=s.id,
        amount_xaf=total, amount_usd=Decimal(str(total_usd)), amount_cents=int(total_usd * 100),
        trade_assurance=True, cart_snapshot=cart_snapshot,  # prix verrouillés
        delivery_quote=_quote_map(q),  # livraison verrouillée
        shipping_address=data.shipping_address, shipping_city=data.shipping_city,
        shipping_country=data.shipping_country, notes=data.notes))
    await session.commit()
    return {"url": s.url, "session_id": s.id}

@router.get("/checkout/status/{session_id}")
async def checkout_status(session_id: str, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    tx = (await session.execute(select(PaymentTransaction).where(
        PaymentTransaction.session_id == session_id))).scalar_one_or_none()
    # Une session de paiement n'est consultable que par celui qui l'a initiée
    if not tx or str(tx.user_id) != u["id"]:
        raise HTTPException(404, "Session inconnue")
    try:
        s = stripe.checkout.Session.retrieve(session_id)
    except stripe.error.StripeError as e:
        raise HTTPException(502, f"Erreur vérification: {str(e)[:200]}")
    order_ids = (await session.execute(select(Order.id).where(Order.payment_transaction_id == tx.id))).scalars()
    return {"status": s.status, "payment_status": s.payment_status, "order_ids": [str(i) for i in order_ids]}

@router.post("/webhook/stripe")
async def stripe_webhook(request: Request, session: AsyncSession = Depends(get_session)):
    payload = await request.body()
    sig = request.headers.get("stripe-signature")
    if not settings.stripe_webhook_secret:
        raise HTTPException(500, "Webhook secret non configuré")
    try:
        event = stripe.Webhook.construct_event(payload, sig, settings.stripe_webhook_secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(400, "Signature invalide")
    if event["type"] != "checkout.session.completed":
        return {"status": "ok"}
    s = event["data"]["object"]
    user_id = s.get("metadata", {}).get("user_id")
    # Idempotent : seule la transition initiated → paid crée les commandes (verrou de ligne)
    tx = (await session.execute(select(PaymentTransaction).where(
        PaymentTransaction.session_id == s.get("id", ""), PaymentTransaction.status == "initiated")
        .with_for_update())).scalar_one_or_none()
    if not tx:
        return {"status": "ok"}
    expected = tx.amount_cents
    if str(tx.user_id) != user_id or (expected is not None and s.get("amount_total") is not None
                                      and int(s["amount_total"]) != int(expected)):
        logger.error(f"Webhook Stripe incohérent pour la session {s.get('id')} : commandes non créées")
        tx.status = "needs_review"
        await session.commit()
        return {"status": "ok"}
    tx.status, tx.paid_at = "paid", _now()
    orders = await _create_orders_from_snapshot(session, tx, "stripe")
    await session.commit()  # paiement + commandes : tout ou rien (Stripe rejoue le webhook en cas d'échec)
    await _email_suppliers(session, orders)
    return {"status": "ok"}

def _momo_out(tx: PaymentTransaction) -> dict:
    amount = float(tx.amount_xaf)
    instructions = {
        "MTN": f"Composez *126# et validez {amount:,.0f} XAF",
        "Orange": f"Composez #150*1# et validez {amount:,.0f} XAF",
        "Airtel": f"Composez *500# et validez {amount:,.0f} XAF",
    }
    return {"transaction_id": str(tx.id), "id": str(tx.id), "status": tx.status, "amount": amount,
        "currency": tx.currency, "phone_number": tx.phone_number, "network": tx.network,
        "payment_instruction": instructions.get(tx.network, f"Validez {amount:,.0f} XAF"),
        "created_at": tx.created_at.isoformat() if tx.created_at else None}

@router.post("/checkout/mobile-money")
@_limiter.limit("5/minute")
async def mobile_money(data: MobileMoneyRequest, request: Request, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    if data.network not in MOMO_NETWORKS:
        raise HTTPException(400, f"Réseau non supporté. Autorisés : {sorted(MOMO_NETWORKS)}")
    uid = parse_uuid(u["id"])
    pending = select(PaymentTransaction).where(PaymentTransaction.user_id == uid,
        PaymentTransaction.payment_type == "mobile_money", PaymentTransaction.status == "pending")
    # Idempotence : éviter les doubles transactions sur réseau instable (Afrique)
    existing = (await session.execute(pending)).scalar_one_or_none()
    if existing:
        return _momo_out(existing)
    # Snapshot figé : l'admin confirmera exactement ce montant, et ces articles seront commandés.
    cart_snapshot, q = await _priced_cart(session, u["id"], data.shipping_city)
    total = q["total"]
    tx = PaymentTransaction(user_id=uid, payment_type="mobile_money", status="pending", amount_xaf=total,
        phone_number=data.phone_number, network=data.network, cart_snapshot=cart_snapshot,
        delivery_quote=_quote_map(q),
        shipping_address=data.shipping_address, shipping_city=data.shipping_city,
        shipping_country=data.shipping_country, notes=data.notes)
    session.add(tx)
    try:
        await session.commit()
    except IntegrityError:  # requête simultanée : l'index unique garantit une seule transaction en attente
        await session.rollback()
        return _momo_out((await session.execute(pending)).scalar_one())
    await session.refresh(tx)
    return _momo_out(tx)

@router.post("/checkout/mobile-money/{transaction_id}/confirm")
async def confirm_mobile_money(transaction_id: str, admin: dict = Depends(require_perm("manage_momo")),
                               session: AsyncSession = Depends(get_session)):
    """Admin-only: validates a Mobile Money payment after manual operator check.
    Idempotent: only first transition pending -> completed triggers order creation + email."""
    from services.email_service import tpl_momo_confirmed
    tid = parse_uuid(transaction_id)
    tx = (await session.execute(select(PaymentTransaction).where(PaymentTransaction.id == tid)
                                .with_for_update())).scalar_one_or_none() if tid else None
    if not tx: raise HTTPException(404, "Transaction non trouvée")
    if tx.payment_type != "mobile_money": raise HTTPException(400, "Type de transaction invalide")
    if not tx.cart_snapshot:
        # Transaction antérieure au snapshot : impossible de savoir ce qui a été payé.
        raise HTTPException(409, "Transaction sans panier figé — à traiter manuellement")
    orders = []
    created = tx.status == "pending"
    if created:
        tx.status, tx.completed_at, tx.confirmed_by = "completed", _now(), parse_uuid(admin["id"])
        orders = await _create_orders_from_snapshot(session, tx, "mobile_money")
    await _log(admin["id"], admin.get("full_name", "Admin"), "confirm_momo",
               f"Confirmation MoMo transaction {transaction_id}", "payment", transaction_id, session=session)
    await session.commit()
    if created:
        await _email_suppliers(session, orders)
        try:  # Notify buyer (best-effort, never block payment confirmation)
            buyer = await session.get(User, tx.user_id)
            if buyer and buyer.email:
                await send_email(buyer.email, "Paiement confirmé — AfriSupply",
                    tpl_momo_confirmed(buyer.full_name or "", float(tx.amount_xaf),
                                       tx.network or "Mobile Money", transaction_id))
        except Exception:
            pass
    return {"message": "Paiement confirmé", "status": "completed",
            "order_ids": [str(o.id) for o in orders]}

# ── Trade Assurance (Escrow) ─────────────────────────────────────────────────
async def _get_ta(session: AsyncSession, ta_id: str, lock: bool = False) -> TradeAssurance:
    tid = parse_uuid(ta_id)
    q = select(TradeAssurance).where(TradeAssurance.id == tid)
    if lock: q = q.with_for_update()
    ta = (await session.execute(q)).scalar_one_or_none() if tid else None
    if not ta:
        raise HTTPException(404, "Trade Assurance non trouvée")
    return ta

@router.post("/trade-assurance")
async def create_trade_assurance(data: TradeAssuranceCreate, u: dict = Depends(get_current_user),
                                 session: AsyncSession = Depends(get_session)):
    """Hold payment in escrow until buyer confirms delivery."""
    oid = parse_uuid(data.order_id)
    order = (await session.execute(select(Order).where(Order.id == oid, Order.buyer_id == parse_uuid(u["id"]))
             .with_for_update())).scalar_one_or_none() if oid else None
    if not order:
        raise HTTPException(404, "Commande non trouvée")
    if order.payment_status != "paid":
        raise HTTPException(400, "Commande non payée")
    if order.status in ("completed", "cancelled", "refunded"):
        raise HTTPException(400, "Commande déjà clôturée")
    ta = TradeAssurance(order_id=oid, buyer_id=order.buyer_id, supplier_id=order.supplier_id,
                        amount=order.total, hold_until=_now() + timedelta(days=settings.escrow_hold_days))
    session.add(ta)
    order.trade_assurance, order.ta_status = True, "held"
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(400, "Trade Assurance déjà activée")
    await session.refresh(ta)
    return row_to_dict(ta)

@router.post("/trade-assurance/{ta_id}/confirm")
async def confirm_delivery(ta_id: str, u: dict = Depends(get_current_user),
                           session: AsyncSession = Depends(get_session)):
    """Buyer confirms delivery → release funds to supplier."""
    ta = await _get_ta(session, ta_id, lock=True)
    if str(ta.buyer_id) != u["id"]:
        raise HTTPException(403, "Acheteur uniquement")
    if ta.status != "held":
        raise HTTPException(400, f"Statut actuel: {ta.status}")
    now = _now()
    ta.status, ta.buyer_confirmed, ta.released_at = "released", True, now
    # commande complétée quand les fonds sont libérés
    await session.execute(update(Order).where(Order.id == ta.order_id).values(
        ta_status="released", status="completed", completed_at=now))
    add_notification(session, ta.supplier_id, "order", "Fonds libérés — paiement reçu",
                     "L'acheteur a confirmé la livraison. Vos fonds ont été libérés.", ta.order_id)
    await session.commit()
    return {"message": "Fonds libérés au fournisseur", "released_at": now.isoformat()}

@router.post("/trade-assurance/{ta_id}/dispute")
async def open_dispute(ta_id: str, data: DisputeCreate, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    """Buyer opens a dispute before release."""
    ta = await _get_ta(session, ta_id, lock=True)
    if str(ta.buyer_id) != u["id"]:
        raise HTTPException(403, "Acheteur uniquement")
    if ta.status != "held":
        raise HTTPException(400, "Litige impossible après libération")
    ta.status = "disputed"
    session.add(Dispute(ta_id=ta.id, order_id=ta.order_id, buyer_id=ta.buyer_id, supplier_id=ta.supplier_id,
                        reason=data.reason[:200], description=data.description[:5000]))
    await session.execute(update(Order).where(Order.id == ta.order_id).values(ta_status="disputed"))
    add_notification(session, ta.supplier_id, "order", "Litige ouvert",
                     "L'acheteur a ouvert un litige sur une commande protégée.", ta.order_id)
    await session.commit()
    return {"message": "Litige ouvert — un administrateur va traiter votre demande"}

@router.get("/trade-assurance/{order_id}")
async def get_trade_assurance(order_id: str, u: dict = Depends(get_current_user),
                              session: AsyncSession = Depends(get_session)):
    oid = parse_uuid(order_id)
    ta = (await session.execute(select(TradeAssurance).where(TradeAssurance.order_id == oid))
          ).scalar_one_or_none() if oid else None
    if not ta:
        raise HTTPException(404, "Pas de Trade Assurance")
    if u["id"] not in (str(ta.buyer_id), str(ta.supplier_id)):
        raise HTTPException(403, "Accès refusé")
    return row_to_dict(ta)

async def release_expired(session: AsyncSession) -> list[str]:
    """Libère les escrows dont hold_until est dépassé. Partagé par l'endpoint admin et le cron."""
    now = _now()
    # Uniquement les commandes LIVRÉES : hold_until est fixé à la livraison (+ escrow_hold_days).
    # Une commande jamais expédiée n'est jamais payée au fournisseur.
    expired = (await session.execute(select(TradeAssurance).join(Order, Order.id == TradeAssurance.order_id).where(
        TradeAssurance.status == "held", TradeAssurance.hold_until < now, Order.status == "delivered")
        .order_by(TradeAssurance.hold_until).limit(500).with_for_update(of=TradeAssurance, skip_locked=True))).scalars().all()
    for ta in expired:
        ta.status, ta.released_at, ta.auto_released = "released", now, True
        await session.execute(update(Order).where(Order.id == ta.order_id).values(
            ta_status="released", status="completed", completed_at=now))
        add_notification(session, ta.buyer_id, "order", "Protection acheteur expirée",
            "Les fonds ont été libérés automatiquement au fournisseur (délai dépassé).", ta.order_id)
        add_notification(session, ta.supplier_id, "order", "Fonds libérés",
            "Le délai de protection acheteur est expiré — vos fonds ont été libérés.", ta.order_id)
    await session.commit()
    return [str(ta.id) for ta in expired]

@router.post("/trade-assurance/release-expired")
async def release_expired_escrows(_: dict = Depends(require_perm("manage_escrow")),
                                  session: AsyncSession = Depends(get_session)):
    """Libère automatiquement les escrows dont hold_until est dépassé.
    Appelé par un cron toutes les 6h ou manuellement par un admin."""
    released_ids = await release_expired(session)
    return {"released": released_ids, "count": len(released_ids)}
