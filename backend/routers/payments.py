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
from models.payment import BankTransferRequest, CheckoutRequest, MobileMoneyRequest, NotchPayRequest
from models.trade_assurance import TradeAssuranceCreate, DisputeCreate
from services.admin_log_service import log_action as _log
from services.email_service import send_email
from services.notification_service import add_notification
from services.pricing import cart_price
from services import delivery_service as delivery
from services import order_service as order_svc
from services import notchpay_service as notchpay

from slowapi import Limiter
from services.rate_limit import make_limiter
from slowapi.util import get_remote_address

router = APIRouter(tags=["payments"])
settings = get_settings()
stripe.api_key = settings.stripe_api_key
_limiter = make_limiter()
logger = logging.getLogger(__name__)

MOMO_NETWORKS = {"MTN", "Orange", "Airtel"}
_ORDER_EXTRA = ("shipping_address", "shipping_city", "shipping_country", "notes")

def _now() -> datetime:
    return datetime.now(timezone.utc)

def _slot(data) -> dict:
    """Créneau de livraison souhaité (B3.3) : demain au plus tôt, 60 jours au plus."""
    d = getattr(data, "delivery_date", None)
    if d is not None:
        today = _now().date()
        if not (today + timedelta(days=1) <= d <= today + timedelta(days=60)):
            raise HTTPException(400, "Date de livraison : entre demain et 60 jours")
    return {"delivery_date": d, "delivery_window": getattr(data, "delivery_window", None)}

async def _build_cart_snapshot(session: AsyncSession, user_id: str) -> list[dict]:
    """Fige le panier au moment où le paiement est initié : produits, quantités et prix.
    Seuls les produits approuvés et disponibles sont retenus. C'est ce snapshot — et lui seul —
    qui sert ensuite à créer les commandes, quel que soit l'état du panier à la confirmation."""
    rows = (await session.execute(
        select(CartItem.quantity, Product, CartItem.reserved_price, CartItem.added_at)
        .join(Product, Product.id == CartItem.product_id)
        .where(CartItem.user_id == parse_uuid(user_id), CartItem.quantity > 0,
               Product.supplier_id != parse_uuid(user_id),  # jamais acheteur et vendeur à la fois
               Product.is_approved.is_(True), Product.is_available.is_(True)))).all()
    # Stock vérifié AVANT d'encaisser : on ne fait pas payer ce qu'on sait ne pas pouvoir livrer.
    short = [f"{p.name} ({p.stock_quantity} disponibles)" for qty, p, *_ in rows if qty > p.stock_quantity]
    if short:
        raise HTTPException(409, "Stock insuffisant pour : " + ", ".join(short) + ". Ajustez votre panier.")
    # Montants en chaîne décimale : aucune perte d'arrondi entre paiement et commande.
    # Prix effectif (promotion en cours ou palier de quantité) figé ici.
    return [{"product_id": str(p.id), "quantity": int(qty), "locked_price": str(cart_price(p, qty, res, added)),
             "locked_name": p.name, "supplier_id": str(p.supplier_id)}
            for qty, p, res, added in rows]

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

async def _priced_order(session: AsyncSession, user_id: str, order_id: str) -> tuple[list[dict], dict]:
    """Commande issue d'un devis, pas encore payée : elle se paie comme un panier (séquestre,
    commission, code de réception), au prix et à la livraison du devis."""
    oid = parse_uuid(order_id)
    order = (await session.execute(select(Order).where(Order.id == oid))).scalar_one_or_none() if oid else None
    if not order or str(order.buyer_id) != user_id:
        raise HTTPException(404, "Commande non trouvée")
    if order.payment_status != "pending" or order.status != "pending":
        raise HTTPException(400, "Commande déjà payée ou close")
    snapshot = [{"order_id": str(order.id), "supplier_id": str(order.supplier_id),
                 "locked_name": order.order_number, "locked_total": str(order.total)}]
    return snapshot, {"total": order.total, "groups": [{"supplier_id": str(order.supplier_id),
                                                        "delivery_fee": order.delivery_fee}]}

async def _priced(session: AsyncSession, user_id: str, data) -> tuple[list[dict], dict]:
    if getattr(data, "order_id", None):
        return await _priced_order(session, user_id, data.order_id)
    return await _priced_cart(session, user_id, data.shipping_city)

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
    if snapshot[0].get("order_id"):
        return await _settle_existing_order(session, tx, method)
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
    reserved = bool(tx.stock_reserved)  # virement : stock déjà retiré à l'initiation
    for pid, quantity in qty_map.items():
        p = prods.get(pid)
        if not p or (not reserved and p.stock_quantity < quantity):
            name = p.name if p else next((i["locked_name"] for i in snapshot if parse_uuid(i["product_id"]) == pid), str(pid))
            stock_errors.append(f"{name} ({quantity})")
            shortfall += price_lock[pid] * quantity
            continue
        if not reserved:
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
            trade_assurance=True, ta_status="held", delivery_code=order_svc.new_delivery_code(),
            delivery_date=tx.delivery_date, delivery_window=tx.delivery_window,
            **{k: getattr(tx, k) or "" for k in _ORDER_EXTRA})
        order.items = items
        await order_svc.apply_commission(session, order)  # figée à la commande, visible du fournisseur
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

async def _settle_existing_order(session: AsyncSession, tx: PaymentTransaction, method: str) -> list[Order]:
    """Paiement d'une commande issue d'un devis : elle passe « payée », séquestrée, en attente
    d'acceptation du fournisseur, comme une commande du panier."""
    order = (await session.execute(select(Order).where(Order.id == parse_uuid(tx.cart_snapshot[0]["order_id"]))
                                   .with_for_update())).scalar_one_or_none()
    if not order or order.payment_status != "pending" or order.total != tx.amount_xaf:
        # Commande annulée ou modifiée entre-temps : l'argent est dû à l'acheteur
        delivery.add_refund(session, buyer_id=tx.user_id, amount=tx.amount_xaf, reason="order_cancelled",
                            details="Paiement reçu pour une commande devenue indisponible",
                            payment_transaction_id=tx.id)
        add_notification(session, tx.user_id, "order", "Paiement remboursé",
                         "La commande n'était plus disponible : le montant vous sera remboursé.")
        return []
    order.payment_status, order.payment_method, order.payment_transaction_id = "paid", method, tx.id
    if tx.delivery_date: order.delivery_date, order.delivery_window = tx.delivery_date, tx.delivery_window
    order.trade_assurance, order.ta_status = True, "held"
    order.delivery_code = order_svc.new_delivery_code()
    order.created_at = _now()  # le délai d'acceptation de 72 h part du paiement
    await order_svc.apply_commission(session, order)
    session.add(TradeAssurance(order_id=order.id, buyer_id=order.buyer_id, supplier_id=order.supplier_id,
                               amount=order.total, hold_until=_now() + timedelta(days=settings.escrow_hold_days)))
    add_notification(session, order.supplier_id, "order", f"Commande payée {order.order_number}",
                     f"L'acheteur a payé {order.total:,.0f} XAF (séquestrés) : acceptez la commande pour lancer "
                     "la préparation.", order.id)
    await session.flush()
    return [order]

async def _email_suppliers(session: AsyncSession, orders: list[Order]) -> None:
    """Après validation uniquement (après le commit) : un email ne se rattrape pas."""
    if not orders: return
    from services.notification_prefs import dispatch  # email/SMS selon les préférences (U.21)
    for o in orders:
        await dispatch(session, o.supplier_id, "order", f"Nouvelle commande {o.order_number} — AfriSupply",
                       f"AfriSupply : nouvelle commande {o.order_number} de {o.total:,.0f} XAF. "
                       "Acceptez-la depuis votre tableau de bord.",
                       f"<p>Vous avez reçu une nouvelle commande <b>{o.order_number}</b> "
                       f"d'un montant de <b>{o.total:,.0f} XAF</b>.</p>"
                       f"<p>Connectez-vous à votre tableau de bord pour la traiter.</p>")

def _return_base(origin: str) -> str:
    """Adresse de retour après Stripe : seulement une origine autorisée (pas de redirection ouverte)."""
    origin = (origin or "").rstrip("/")
    allowed = {o.rstrip("/") for o in settings.cors_origins} | {settings.frontend_url.rstrip("/")}
    return origin if origin in allowed else settings.frontend_url.rstrip("/")


@router.post("/checkout/session")
@_limiter.limit("10/minute")
async def create_session(data: CheckoutRequest, request: Request, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    if not settings.stripe_api_key:
        raise HTTPException(503, "Paiement par carte non disponible")
    # Snapshot figé AVANT la création de la session : montant Stripe et commandes en dérivent tous deux.
    cart_snapshot, q = await _priced(session, u["id"], data)
    total = q["total"]
    total_usd = round(float(total) / settings.xaf_usd_rate, 2)
    try:
        s = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[{"price_data": {"currency": "usd",
                "product_data": {"name": "AfriSupply Order"},
                "unit_amount": int(total_usd * 100)}, "quantity": 1}],
            mode="payment",
            success_url=f"{_return_base(data.origin_url)}/checkout?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{_return_base(data.origin_url)}/cart",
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
        shipping_country=data.shipping_country, notes=data.notes, **_slot(data)))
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
    cart_snapshot, q = await _priced(session, u["id"], data)
    total = q["total"]
    tx = PaymentTransaction(user_id=uid, payment_type="mobile_money", status="pending", amount_xaf=total,
        phone_number=data.phone_number, network=data.network, cart_snapshot=cart_snapshot,
        delivery_quote=_quote_map(q),
        shipping_address=data.shipping_address, shipping_city=data.shipping_city,
        shipping_country=data.shipping_country, notes=data.notes, **_slot(data))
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
            from services.notification_prefs import wants
            if buyer and buyer.email and wants(buyer.notification_prefs, "email", "order"):
                await send_email(buyer.email, "Paiement confirmé — AfriSupply",
                    tpl_momo_confirmed(buyer.full_name or "", float(tx.amount_xaf),
                                       tx.network or "Mobile Money", transaction_id))
        except Exception:
            pass
    return {"message": "Paiement confirmé", "status": "completed",
            "order_ids": [str(o.id) for o in orders]}

# ── Notch Pay : Mobile Money confirmé automatiquement ────────────────────────
@router.get("/checkout/methods")
async def checkout_methods():
    """Moyens de paiement disponibles (l'interface n'affiche que ceux-ci)."""
    return {"notchpay": settings.notchpay_enabled, "mobile_money_manual": True,
            "card": bool(settings.stripe_api_key), "bank_transfer": settings.bank_transfer_enabled,
            "bank_transfer_min_xaf": settings.bank_transfer_min_xaf,
            "bank_transfer_hold_hours": settings.bank_transfer_hold_hours}

async def _finalize_notchpay(session: AsyncSession, tx_id) -> tuple[PaymentTransaction | None, list[Order]]:
    """Relit le paiement chez Notch Pay et, s'il est payé du bon montant, crée les commandes.
    Idempotent : verrou de ligne + seule la transition initiated → paid crée des commandes."""
    tx = (await session.execute(select(PaymentTransaction).where(
        PaymentTransaction.id == tx_id, PaymentTransaction.payment_type == "notchpay").with_for_update())
        ).scalar_one_or_none()
    if not tx or tx.status != "initiated":
        return tx, []
    info = await notchpay.fetch(str(tx.id))
    if info["status"] in ("failed", "canceled", "cancelled", "expired", "rejected"):
        tx.status = "failed"
        await session.commit()
        return tx, []
    if info["status"] != "complete":
        return tx, []
    try:
        amount_ok = Decimal(str(info["amount"])) == tx.amount_xaf and info["currency"] in ("XAF", "")
    except Exception:
        amount_ok = False
    if not amount_ok:
        logger.error(f"Notch Pay : montant incohérent pour {tx.id} ({info})")
        tx.status = "needs_review"
        await session.commit()
        return tx, []
    tx.status, tx.paid_at = "paid", _now()
    orders = await _create_orders_from_snapshot(session, tx, "notchpay")
    await session.commit()
    await _email_suppliers(session, orders)
    return tx, orders

@router.post("/checkout/notchpay")
@_limiter.limit("5/minute")
async def notchpay_checkout(data: NotchPayRequest, request: Request, u: dict = Depends(get_current_user),
                            session: AsyncSession = Depends(get_session)):
    """Paiement MTN / Orange Money : la demande arrive sur le téléphone, l'acheteur valide avec son
    code secret, la commande est créée dès la confirmation de l'opérateur."""
    if not settings.notchpay_enabled:
        raise HTTPException(503, "Paiement Mobile Money automatique indisponible : utilisez le Mobile Money manuel")
    if data.network not in notchpay.CHANNELS:
        raise HTTPException(400, "Réseau : MTN ou Orange")
    cart_snapshot, q = await _priced(session, u["id"], data)
    tx = PaymentTransaction(user_id=parse_uuid(u["id"]), payment_type="notchpay", status="initiated",
        amount_xaf=q["total"], phone_number=data.phone_number, network=data.network,
        cart_snapshot=cart_snapshot, delivery_quote=_quote_map(q), trade_assurance=True,
        shipping_address=data.shipping_address, shipping_city=data.shipping_city,
        shipping_country=data.shipping_country, notes=data.notes, **_slot(data))
    session.add(tx)
    await session.flush()
    try:
        init = await notchpay.initialize(reference=str(tx.id), amount=q["total"], email=u["email"],
            phone=data.phone_number, network=data.network,
            callback=f"{settings.frontend_url}/checkout?notchpay={tx.id}",
            description=f"Commande AfriSupply {str(tx.id)[:8].upper()}")
        tx.provider_reference = init["provider_reference"]
        await notchpay.charge(str(tx.id), data.network, data.phone_number)
    except notchpay.NotchPayError as e:
        await session.rollback()
        raise HTTPException(502, f"Paiement non lancé : {e}")
    await session.commit()
    return {"transaction_id": str(tx.id), "status": "initiated", "amount": float(tx.amount_xaf),
            "authorization_url": init.get("authorization_url"),
            "message": "Validez le paiement sur votre téléphone avec votre code secret Mobile Money."}

@router.get("/checkout/notchpay/{transaction_id}")
async def notchpay_status(transaction_id: str, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    """Sondé par la page de paiement : vérifie chez Notch Pay et crée les commandes si c'est payé."""
    tid = parse_uuid(transaction_id)
    tx = await session.get(PaymentTransaction, tid) if tid else None
    if not tx or str(tx.user_id) != u["id"] or tx.payment_type != "notchpay":
        raise HTTPException(404, "Transaction inconnue")
    if tx.status == "initiated":
        try:
            tx, _ = await _finalize_notchpay(session, tid)
        except notchpay.NotchPayError:
            pass  # réessai au prochain sondage ou au webhook
    order_ids = (await session.execute(select(Order.id).where(Order.payment_transaction_id == tid))).scalars().all()
    return {"status": tx.status, "order_ids": [str(i) for i in order_ids]}

@router.post("/webhook/notchpay")
async def notchpay_webhook(request: Request, session: AsyncSession = Depends(get_session)):
    payload = await request.body()
    if not notchpay.valid_signature(payload, request.headers.get("x-notch-signature")):
        raise HTTPException(400, "Signature invalide")
    try:
        import json
        event = json.loads(payload)
    except ValueError:
        raise HTTPException(400, "Corps invalide")
    data = event.get("data") or {}
    ref = parse_uuid(data.get("merchant_reference") or data.get("reference") or "")
    if ref and str(event.get("type", "")).startswith("payment."):
        try:
            await _finalize_notchpay(session, ref)  # l'état est relu chez Notch Pay, jamais pris du webhook
        except notchpay.NotchPayError:
            raise HTTPException(503, "Vérification impossible, réessayez")  # Notch Pay rejouera
    return {"status": "ok"}

# ── Virement bancaire (gros montants) ───────────────────────────────────────
def _transfer_out(tx: PaymentTransaction) -> dict:
    return {"transaction_id": str(tx.id), "status": tx.status, "amount": float(tx.amount_xaf),
            "reference": f"AFS-{str(tx.id)[:8].upper()}",
            "expires_at": tx.expires_at.isoformat() if tx.expires_at else None,
            "bank": {"name": settings.bank_name, "holder": settings.bank_account_holder,
                     "account_number": settings.bank_account_number, "swift": settings.bank_swift}}

@router.post("/checkout/bank-transfer")
@_limiter.limit("5/minute")
async def bank_transfer_checkout(data: BankTransferRequest, request: Request, u: dict = Depends(get_current_user),
                                 session: AsyncSession = Depends(get_session)):
    """Commandes d'au moins 500 000 XAF : le stock est réservé 72 h en attendant le virement."""
    if not settings.bank_transfer_enabled:
        raise HTTPException(503, "Virement bancaire indisponible pour le moment")
    uid = parse_uuid(u["id"])
    pending = (await session.execute(select(PaymentTransaction).where(
        PaymentTransaction.user_id == uid, PaymentTransaction.payment_type == "bank_transfer",
        PaymentTransaction.status == "pending"))).scalars().first()
    if pending:
        return _transfer_out(pending)
    cart_snapshot, q = await _priced(session, u["id"], data)
    if q["total"] < settings.bank_transfer_min_xaf:
        raise HTTPException(400, f"Virement réservé aux commandes d'au moins {settings.bank_transfer_min_xaf:,} XAF")
    # Réservation du stock (verrou, ordre stable) : retiré maintenant, rendu si le virement n'arrive pas
    qty: dict = {}
    for i in cart_snapshot:
        if i.get("product_id"):
            qty[parse_uuid(i["product_id"])] = qty.get(parse_uuid(i["product_id"]), 0) + int(i["quantity"])
    prods = (await session.execute(select(Product).where(Product.id.in_(list(qty))).order_by(Product.id)
                                   .with_for_update())).scalars().all()
    for p in prods:
        if p.stock_quantity < qty[p.id]:
            raise HTTPException(409, f"Stock insuffisant pour {p.name}")
        p.stock_quantity -= qty[p.id]
    tx = PaymentTransaction(user_id=uid, payment_type="bank_transfer", status="pending", amount_xaf=q["total"],
        cart_snapshot=cart_snapshot, delivery_quote=_quote_map(q), trade_assurance=True, stock_reserved=bool(qty),
        expires_at=_now() + timedelta(hours=settings.bank_transfer_hold_hours),
        shipping_address=data.shipping_address, shipping_city=data.shipping_city,
        shipping_country=data.shipping_country, notes=data.notes, **_slot(data))
    session.add(tx)
    await session.commit()
    await session.refresh(tx)
    return _transfer_out(tx)

@router.post("/checkout/bank-transfer/{transaction_id}/confirm")
async def confirm_bank_transfer(transaction_id: str, data: dict, admin: dict = Depends(require_perm("manage_momo")),
                                session: AsyncSession = Depends(get_session)):
    """Admin : virement reçu sur le compte séquestre (référence bancaire obligatoire)."""
    ref = str(data.get("reference") or "").strip()
    if len(ref) < 3: raise HTTPException(400, "Référence du virement requise")
    tid = parse_uuid(transaction_id)
    tx = (await session.execute(select(PaymentTransaction).where(PaymentTransaction.id == tid,
          PaymentTransaction.payment_type == "bank_transfer").with_for_update())).scalar_one_or_none() if tid else None
    if not tx: raise HTTPException(404, "Virement non trouvé")
    if tx.status != "pending": raise HTTPException(400, f"Virement déjà traité ({tx.status})")
    tx.status, tx.completed_at, tx.confirmed_by = "completed", _now(), parse_uuid(admin["id"])
    tx.provider_reference = ref[:120]
    orders = await _create_orders_from_snapshot(session, tx, "bank_transfer")
    add_notification(session, tx.user_id, "order", "Virement reçu",
                     f"Votre virement de {tx.amount_xaf:,.0f} XAF est reçu : vos commandes sont transmises aux fournisseurs.")
    await _log(admin["id"], admin.get("full_name", "Admin"), "confirm_transfer",
               f"Virement {transaction_id} reçu, réf. {ref}", "payment", transaction_id, session=session)
    await session.commit()
    await _email_suppliers(session, orders)
    return {"message": "Virement confirmé", "order_ids": [str(o.id) for o in orders]}

@router.get("/checkout/bank-transfer/pending")
async def my_pending_transfer(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    tx = (await session.execute(select(PaymentTransaction).where(
        PaymentTransaction.user_id == parse_uuid(u["id"]), PaymentTransaction.payment_type == "bank_transfer",
        PaymentTransaction.status == "pending"))).scalars().first()
    return _transfer_out(tx) if tx else None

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
    """L'acheteur confirme une réception conforme → fonds libérés (équivaut à /orders/{id}/receive conforme)."""
    ta = await _get_ta(session, ta_id, lock=True)
    if str(ta.buyer_id) != u["id"]:
        raise HTTPException(403, "Acheteur uniquement")
    if ta.status != "held":
        raise HTTPException(400, f"Statut actuel: {ta.status}")
    order = (await session.execute(select(Order).where(Order.id == ta.order_id).with_for_update())).scalar_one()
    if order.status not in ("shipped", "in_transit", "delivered"):
        raise HTTPException(400, "Commande pas encore expédiée : rien à réceptionner")
    now = _now()
    if order.status != "delivered":
        order.status, order.delivered_at = "delivered", now
    order.reception_status, order.received_at = "conforming", now
    ta.buyer_confirmed = True
    await order_svc.release_escrow(session, order, ta, note="Réception conforme confirmée par l'acheteur")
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
    await session.execute(update(Order).where(Order.id == ta.order_id).values(ta_status="disputed", status="disputed"))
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
    """Conservé pour les appelants existants : la règle vit dans services.order_service."""
    return await order_svc.release_expired(session)

@router.post("/trade-assurance/release-expired")
async def release_expired_escrows(_: dict = Depends(require_perm("manage_escrow")),
                                  session: AsyncSession = Depends(get_session)):
    """Libère automatiquement les escrows dont hold_until est dépassé.
    Appelé par un cron toutes les 6h ou manuellement par un admin."""
    released_ids = await release_expired(session)
    return {"released": released_ids, "count": len(released_ids)}
