"""Carnet d'adresses de livraison (logigramme B3.3) : l'acheteur enregistre ses sites
(dépôt, chantier, magasin) et en choisit un au paiement."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Address
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user

router = APIRouter(prefix="/addresses", tags=["addresses"])
MAX_ADDRESSES = 20


class AddressIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    address: str = Field(..., min_length=3, max_length=300)
    city: str = Field(..., min_length=2, max_length=80)
    country: str = Field("Cameroun", min_length=2, max_length=60)
    contact_phone: Optional[str] = Field(None, max_length=30)
    is_default: bool = False


def _out(a: Address) -> dict:
    return {"id": str(a.id), "label": a.label, "address": a.address, "city": a.city, "country": a.country,
            "contact_phone": a.contact_phone, "is_default": a.is_default}


async def _mine(session: AsyncSession, address_id: str, u: dict) -> Address:
    aid = parse_uuid(address_id)
    a = await session.get(Address, aid) if aid else None
    if a is None or str(a.user_id) != u["id"]: raise HTTPException(404, "Adresse introuvable")
    return a


async def _clear_default(session: AsyncSession, uid) -> None:
    await session.execute(update(Address).where(Address.user_id == uid, Address.is_default.is_(True))
                          .values(is_default=False))
    await session.flush()


@router.get("")
async def list_addresses(u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Address).where(Address.user_id == parse_uuid(u["id"]))
                                  .order_by(Address.is_default.desc(), Address.created_at))).scalars().all()
    return [_out(a) for a in rows]


@router.post("", status_code=201)
async def add_address(data: AddressIn, u: dict = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    uid = parse_uuid(u["id"])
    count = (await session.execute(select(func.count()).where(Address.user_id == uid))).scalar_one()
    if count >= MAX_ADDRESSES: raise HTTPException(400, f"{MAX_ADDRESSES} adresses au plus")
    if data.is_default or count == 0:
        await _clear_default(session, uid)
    a = Address(user_id=uid, **{**data.model_dump(), "is_default": data.is_default or count == 0})
    session.add(a)
    await session.commit()
    return _out(a)


@router.put("/{address_id}")
async def edit_address(address_id: str, data: AddressIn, u: dict = Depends(get_current_user),
                       session: AsyncSession = Depends(get_session)):
    a = await _mine(session, address_id, u)
    if data.is_default and not a.is_default:
        await _clear_default(session, a.user_id)
    for k, v in data.model_dump().items():
        if k == "is_default" and not v and a.is_default: continue   # on garde toujours une adresse par défaut
        setattr(a, k, v)
    await session.commit()
    return _out(a)


@router.delete("/{address_id}")
async def delete_address(address_id: str, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    a = await _mine(session, address_id, u)
    was_default, uid = a.is_default, a.user_id
    await session.delete(a)
    await session.flush()
    if was_default:
        nxt = (await session.execute(select(Address).where(Address.user_id == uid)
                                     .order_by(Address.created_at).limit(1))).scalar_one_or_none()
        if nxt: nxt.is_default = True
    await session.commit()
    return {"message": "Adresse supprimée"}
