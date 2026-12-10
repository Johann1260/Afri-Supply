from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import CartItem, Product, User
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from models.payment import CartItemAdd
from services.bypass_service import generate_anonymous_id
from services.delivery_service import pick_rate, rates_for
from services.invoice_service import split_vat
from services.pricing import RESERVATION, cart_price, promo_active, reserved_until, unit_price

router = APIRouter(prefix="/cart", tags=["cart"])

async def _get_enriched_cart(session: AsyncSession, user_id: str, city: str | None = None) -> dict:
    uid = parse_uuid(user_id)
    rows = (await session.execute(
        select(CartItem.quantity, CartItem.reserved_price, CartItem.added_at, Product)
        .join(Product, Product.id == CartItem.product_id)
        .where(CartItem.user_id == uid).order_by(CartItem.added_at))).all()
    enriched, total = [], 0.0
    for qty, reserved, added, p in rows:
        price = float(cart_price(p, qty, reserved, added))
        until = reserved_until(reserved, added)
        sub = price * qty
        total += sub
        enriched.append({"product_id": str(p.id), "product_name": p.name, "product_name_en": p.name_en,
            "product_image": (p.images or [None])[0],
            "supplier_id": str(p.supplier_id), "supplier_name": generate_anonymous_id(str(p.supplier_id)),
            "price": price, "base_price": float(p.price), "on_promo": promo_active(p), "quantity": qty, "unit": p.unit,
            "subtotal": sub, "reserved_until": until.isoformat() if until else None,
            "min_order_quantity": p.min_order_quantity, "stock_quantity": p.stock_quantity})
    # Regroupement par fournisseur (B3.1) : HT / TVA selon l'assujettissement du vendeur, frais de livraison
    groups: dict[str, dict] = {}
    for it in enriched:
        g = groups.setdefault(it["supplier_id"], {"supplier_id": it["supplier_id"], "supplier_name": it["supplier_name"],
                                                  "items": [], "subtotal": 0.0})
        g["items"].append(it["product_id"])
        g["subtotal"] += it["subtotal"]
    if groups:
        sids = [parse_uuid(s) for s in groups]
        vat = dict((await session.execute(select(User.id, User.vat_registered).where(User.id.in_(sids)))).all())
        rates = await rates_for(session, sids)
        for sid, g in groups.items():
            ht, tva = split_vat(Decimal(str(g["subtotal"]))) if vat.get(parse_uuid(sid)) else (Decimal(str(g["subtotal"])), Decimal(0))
            g["total_ht"], g["total_vat"], g["vat_registered"] = float(ht), float(tva), bool(vat.get(parse_uuid(sid)))
            r = pick_rate(rates.get(parse_uuid(sid)), city) if city else None
            g["delivery_fee"] = float(r.fee) if r else None
            g["lead_days"] = r.lead_days if r else None
            g["delivers"] = (r is not None) if city else None
    gl = list(groups.values())
    # Le panier n'est plus un document : son id est celui de l'utilisateur (compatibilité API)
    return {"id": user_id, "user_id": user_id, "items": enriched, "total": total, "item_count": len(enriched),
            "groups": gl, "city": city,
            "total_ht": sum(g["total_ht"] for g in gl), "total_vat": sum(g["total_vat"] for g in gl),
            "delivery_total": sum(g["delivery_fee"] or 0 for g in gl) if city else None}

@router.get("")
async def get_cart(city: Optional[str] = Query(None, max_length=80), u: dict = Depends(get_current_user),
                   session: AsyncSession = Depends(get_session)):
    return await _get_enriched_cart(session, u["id"], city)

@router.post("/items")
async def add_item(item: CartItemAdd, u: dict = Depends(get_current_user),
                   session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(item.product_id)
    product = (await session.execute(select(Product).where(
        Product.id == pid, Product.is_available.is_(True), Product.is_approved.is_(True)))
        ).scalar_one_or_none() if pid else None
    if not product:
        raise HTTPException(404, "Produit non trouvé ou indisponible")
    if str(product.supplier_id) == u["id"]:
        raise HTTPException(400, "Vous ne pouvez pas commander vos propres produits")
    if item.quantity < product.min_order_quantity:
        raise HTTPException(400, f"Quantité minimum requise : {product.min_order_quantity} {product.unit}")
    in_cart = await session.scalar(select(CartItem.quantity).where(
        CartItem.user_id == parse_uuid(u["id"]), CartItem.product_id == pid)) or 0
    if in_cart + item.quantity > product.stock_quantity:
        raise HTTPException(400, f"Stock disponible : {product.stock_quantity} {product.unit}")
    # Atomique : insertion ou cumul de la quantité si la ligne existe déjà
    # Prix réservé 24 h (B2.5) : figé au premier ajout, renouvelé si la réservation a expiré
    stmt = pg_insert(CartItem).values(user_id=parse_uuid(u["id"]), product_id=pid, quantity=item.quantity,
                                      reserved_price=unit_price(product, in_cart + item.quantity))
    expired = CartItem.added_at < func.now() - RESERVATION
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[CartItem.user_id, CartItem.product_id],
        set_={"quantity": CartItem.quantity + stmt.excluded.quantity,
              "reserved_price": case((expired, stmt.excluded.reserved_price), else_=CartItem.reserved_price),
              "added_at": case((expired, func.now()), else_=CartItem.added_at)}))
    await session.commit()
    return await _get_enriched_cart(session, u["id"])

@router.put("/items/{product_id}")
async def update_item(product_id: str, quantity: int, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    if quantity <= 0:
        return await remove_item(product_id, u, session)
    pid = parse_uuid(product_id)
    product = await session.get(Product, pid) if pid else None
    if product is not None:
        if quantity < product.min_order_quantity:
            raise HTTPException(400, f"Quantité minimum requise : {product.min_order_quantity} {product.unit}")
        if quantity > product.stock_quantity:
            raise HTTPException(400, f"Stock disponible : {product.stock_quantity} {product.unit}")
    if pid:
        await session.execute(update(CartItem).where(CartItem.user_id == parse_uuid(u["id"]),
                                                     CartItem.product_id == pid).values(quantity=quantity))
        await session.commit()
    return await _get_enriched_cart(session, u["id"])

@router.delete("/items/{product_id}")
async def remove_item(product_id: str, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    if pid:
        await session.execute(delete(CartItem).where(CartItem.user_id == parse_uuid(u["id"]),
                                                     CartItem.product_id == pid))
        await session.commit()
    return await _get_enriched_cart(session, u["id"])

@router.delete("")
async def clear_cart(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    await session.execute(delete(CartItem).where(CartItem.user_id == parse_uuid(u["id"])))
    await session.commit()
    return {"message": "Panier vidé"}
