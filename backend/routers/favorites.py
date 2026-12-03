from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Favorite, Product
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from routers.products import _enrich, _get_lang

router = APIRouter(prefix="/favorites", tags=["favorites"])

@router.get("")
async def get_favorites(request: Request, u: dict = Depends(get_current_user),
                        session: AsyncSession = Depends(get_session)):
    prods = (await session.execute(
        select(Product).join(Favorite, Favorite.product_id == Product.id)
        .where(Favorite.user_id == parse_uuid(u["id"]))
        .order_by(Favorite.created_at.desc()).limit(100))).scalars().all()
    return await _enrich(session, list(prods), _get_lang(request))

@router.post("/{product_id}")
async def add_favorite(product_id: str, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    if not pid or not await session.get(Product, pid):
        raise HTTPException(404, "Produit non trouvé")
    await session.execute(pg_insert(Favorite).values(user_id=parse_uuid(u["id"]), product_id=pid)
                          .on_conflict_do_nothing())
    await session.commit()
    return {"message": "Ajouté aux favoris"}

@router.delete("/{product_id}")
async def remove_favorite(product_id: str, u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    if pid:
        await session.execute(delete(Favorite).where(Favorite.user_id == parse_uuid(u["id"]),
                                                     Favorite.product_id == pid))
        await session.commit()
    return {"message": "Retiré des favoris"}
