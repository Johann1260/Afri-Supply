from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import CartItem, Product
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from models.payment import CartItemAdd
from services.bypass_service import generate_anonymous_id
from services.pricing import promo_active, unit_price

router = APIRouter(prefix="/cart", tags=["cart"])

async def _get_enriched_cart(session: AsyncSession, user_id: str) -> dict:
    uid = parse_uuid(user_id)
    rows = (await session.execute(
        select(CartItem.quantity, Product).join(Product, Product.id == CartItem.product_id)
        .where(CartItem.user_id == uid).order_by(CartItem.added_at))).all()
    enriched, total = [], 0.0
    for qty, p in rows:
        price = float(unit_price(p, qty))
        sub = price * qty
        total += sub
        enriched.append({"product_id": str(p.id), "product_name": p.name,
            "product_image": (p.images or [None])[0],
            "supplier_id": str(p.supplier_id), "supplier_name": generate_anonymous_id(str(p.supplier_id)),
            "price": price, "base_price": float(p.price), "on_promo": promo_active(p), "quantity": qty, "unit": p.unit, "subtotal": sub})
    # Le panier n'est plus un document : son id est celui de l'utilisateur (compatibilité API)
    return {"id": user_id, "user_id": user_id, "items": enriched, "total": total, "item_count": len(enriched)}

@router.get("")
async def get_cart(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    return await _get_enriched_cart(session, u["id"])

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
    stmt = pg_insert(CartItem).values(user_id=parse_uuid(u["id"]), product_id=pid, quantity=item.quantity)
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[CartItem.user_id, CartItem.product_id],
        set_={"quantity": CartItem.quantity + stmt.excluded.quantity}))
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
