"""Tarifs de livraison des fournisseurs (par ville), publiés avant tout paiement."""
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import DeliveryRate, User
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import require_supplier
from services.delivery_service import CITIES, OTHER_CITIES, canonical_city, city_key

router = APIRouter(prefix="/delivery", tags=["delivery"])


class RateIn(BaseModel):
    city: str = Field(..., min_length=1, max_length=80, description="Ville, ou '*' pour les autres villes")
    fee: float = Field(..., ge=0, le=500_000, description="Frais de livraison XAF par commande")
    lead_days: Optional[int] = Field(None, ge=0, le=60, description="Délai de livraison en jours")


class RatesIn(BaseModel):
    rates: List[RateIn] = Field(..., max_length=60)


def _out(rows) -> list[dict]:
    rows = sorted(rows, key=lambda r: (r.city == OTHER_CITIES, city_key(r.city)))
    return [{"city": r.city, "fee": float(r.fee), "lead_days": r.lead_days} for r in rows]


@router.get("/cities")
async def cities():
    return {"cities": CITIES, "other": OTHER_CITIES}


@router.get("/rates/me")
async def my_rates(u: dict = Depends(require_supplier), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(DeliveryRate).where(DeliveryRate.supplier_id == parse_uuid(u["id"])))).scalars()
    return _out(rows)


@router.put("/rates/me")
async def set_my_rates(data: RatesIn, u: dict = Depends(require_supplier), session: AsyncSession = Depends(get_session)):
    """Remplace la grille complète du fournisseur. Les commandes déjà payées gardent leurs frais."""
    sid = parse_uuid(u["id"])
    seen: dict[str, DeliveryRate] = {}
    for r in data.rates:
        city = canonical_city(r.city)
        key = OTHER_CITIES if city == OTHER_CITIES else city_key(city)
        if key in seen:
            raise HTTPException(422, f"Ville en double : {city}")
        seen[key] = DeliveryRate(supplier_id=sid, city=city, fee=Decimal(str(r.fee)), lead_days=r.lead_days)
    await session.execute(delete(DeliveryRate).where(DeliveryRate.supplier_id == sid))
    session.add_all(seen.values())
    await session.commit()
    return _out(seen.values())


@router.get("/rates/{supplier_id}")
async def supplier_rates(supplier_id: str, session: AsyncSession = Depends(get_session)):
    """Grille publique : affichée sur les fiches produits avant l'achat."""
    sid = parse_uuid(supplier_id)
    if not sid or not await session.get(User, sid):
        raise HTTPException(404, "Fournisseur inconnu")
    rows = (await session.execute(select(DeliveryRate).where(DeliveryRate.supplier_id == sid))).scalars()
    return _out(rows)
