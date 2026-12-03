from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Order, OrderItem, Product, Review
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user
from models.common import ReviewCreate

router = APIRouter(prefix="/reviews", tags=["reviews"])

# Une commande est évaluable une fois livrée (y compris après clôture)
_REVIEWABLE = ("delivered", "completed")

@router.get("/pending")
async def get_pending_reviews(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Lignes de commandes livrées pas encore évaluées — une seule requête."""
    uid = parse_uuid(u["id"])
    already = select(Review.id).where(Review.order_id == Order.id, Review.product_id == OrderItem.product_id,
                                      Review.user_id == uid).exists()
    rows = (await session.execute(
        select(Order.id, Order.order_number, OrderItem.product_id, OrderItem.product_name, Product.images)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .join(Product, Product.id == OrderItem.product_id)
        .where(Order.buyer_id == uid, Order.status.in_(_REVIEWABLE), ~already)
        .order_by(Order.created_at.desc()).limit(200))).all()
    return [{"order_id": str(oid), "order_number": num or "", "product_id": str(pid),
             "product_name": name, "product_image": (images or [None])[0]}
            for oid, num, pid, name, images in rows]

@router.get("/products/{product_id}")
async def get_product_reviews(product_id: str, skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=50),
                              session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    if not pid: return []
    rows = (await session.execute(select(Review).where(Review.product_id == pid)
            .order_by(Review.created_at.desc()).offset(skip).limit(limit))).scalars().all()
    return [row_to_dict(r) for r in rows]

@router.post("")
async def create_review(data: ReviewCreate, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    if not 1 <= data.rating <= 5: raise HTTPException(400, "Note entre 1 et 5")
    uid, oid, pid = parse_uuid(u["id"]), parse_uuid(data.order_id), parse_uuid(data.product_id)
    order = (await session.execute(select(Order).where(
        Order.id == oid, Order.buyer_id == uid, Order.status.in_(_REVIEWABLE)))).scalar_one_or_none() if oid else None
    if not order: raise HTTPException(403, "Commande non éligible")
    if not pid or not any(i.product_id == pid for i in order.items):
        raise HTTPException(403, "Produit non inclus dans cette commande")
    product = await session.get(Product, pid)
    if not product: raise HTTPException(404, "Produit non trouvé")
    rating = Decimal(str(data.rating)).quantize(Decimal("0.1"))
    review = Review(product_id=pid, order_id=oid, supplier_id=product.supplier_id, user_id=uid,
                    rating=rating, comment=(data.comment or "")[:2000])
    session.add(review)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(400, "Déjà évalué")
    # Note moyenne recalculée dans la même instruction : pas de course entre deux avis simultanés
    await session.execute(update(Product).where(Product.id == pid).values(
        review_count=Product.review_count + 1,
        rating_sum=Product.rating_sum + rating,
        rating=func.round((Product.rating_sum + rating) / (Product.review_count + 1), 2)))
    await session.commit()
    await session.refresh(review)
    return row_to_dict(review)
