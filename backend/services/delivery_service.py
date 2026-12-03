"""Livraison chiffrée avant paiement, et remboursements dus aux acheteurs.

Un fournisseur publie un tarif par ville (DeliveryRate) ; '*' couvre les autres villes. Le panier
est chiffré avec ces tarifs avant le paiement : l'acheteur paie marchandise + livraison, et le
séquestre couvre les deux. Un fournisseur sans tarif pour la ville ne peut pas être payé : on ne
laisse plus le fournisseur fixer la livraison après encaissement.
"""
from __future__ import annotations

import unicodedata
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import DeliveryRate, Refund

OTHER_CITIES = "*"
# Villes proposées au fournisseur et à l'acheteur (le marché actuel est le Cameroun).
CITIES = [
    "Douala", "Yaoundé", "Bafoussam", "Bamenda", "Garoua", "Maroua", "Ngaoundéré", "Bertoua",
    "Ebolowa", "Kribi", "Limbé", "Buea", "Kumba", "Nkongsamba", "Edéa", "Dschang", "Foumban",
]


def city_key(city: str | None) -> str:
    """Clé de comparaison : sans accents, sans casse, espaces réduits ('Yaounde ' == 'Yaoundé')."""
    s = unicodedata.normalize("NFKD", (city or "").strip())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.casefold().split())


def canonical_city(city: str) -> str:
    """Nom de ville tel qu'enregistré : la forme officielle si elle est connue, sinon le texte saisi."""
    if city.strip() == OTHER_CITIES:
        return OTHER_CITIES
    k = city_key(city)
    return next((c for c in CITIES if city_key(c) == k), " ".join(city.split()))


async def rates_for(session: AsyncSession, supplier_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, DeliveryRate]]:
    rows = (await session.execute(select(DeliveryRate).where(DeliveryRate.supplier_id.in_(supplier_ids)))).scalars()
    out: dict[uuid.UUID, dict[str, DeliveryRate]] = {}
    for r in rows:
        out.setdefault(r.supplier_id, {})[city_key(r.city) if r.city != OTHER_CITIES else OTHER_CITIES] = r
    return out


def pick_rate(rates: dict[str, DeliveryRate] | None, city: str | None) -> DeliveryRate | None:
    if not rates:
        return None
    return rates.get(city_key(city)) or rates.get(OTHER_CITIES)


async def quote(session: AsyncSession, snapshot: list[dict], city: str | None) -> dict:
    """Chiffre un panier figé pour une ville.

    Retourne, par fournisseur : sous-total, frais (None si le fournisseur ne livre pas cette
    ville), délai ; plus les totaux et la liste des produits non livrables."""
    by_supplier: dict[str, dict] = {}
    for i in snapshot:
        g = by_supplier.setdefault(i["supplier_id"], {"supplier_id": i["supplier_id"], "subtotal": Decimal("0"),
                                                      "products": []})
        g["subtotal"] += Decimal(str(i["locked_price"])) * int(i["quantity"])
        g["products"].append(i["locked_name"])
    rates = await rates_for(session, [uuid.UUID(s) for s in by_supplier])
    groups, missing = [], []
    for sid, g in by_supplier.items():
        r = pick_rate(rates.get(uuid.UUID(sid)), city) if city else None
        g["delivery_fee"] = r.fee if r else None
        g["lead_days"] = r.lead_days if r else None
        if r is None:
            missing.extend(g["products"])
        groups.append(g)
    subtotal = sum((g["subtotal"] for g in groups), Decimal("0"))
    delivery = sum((g["delivery_fee"] or Decimal("0") for g in groups), Decimal("0"))
    return {"city": city, "groups": groups, "subtotal": subtotal, "delivery_total": delivery,
            "total": subtotal + delivery, "undeliverable": missing}


def quote_out(q: dict) -> dict:
    """Version JSON d'un devis (montants en nombres)."""
    f = lambda d: float(d) if d is not None else None  # noqa: E731
    return {"city": q["city"], "subtotal": f(q["subtotal"]), "delivery_total": f(q["delivery_total"]),
            "total": f(q["total"]), "undeliverable": q["undeliverable"], "deliverable": not q["undeliverable"],
            "groups": [{"supplier_id": g["supplier_id"], "subtotal": f(g["subtotal"]),
                        "delivery_fee": f(g["delivery_fee"]), "lead_days": g["lead_days"],
                        "products": g["products"]} for g in q["groups"]]}


def add_refund(session: AsyncSession, *, buyer_id, amount: Decimal, reason: str, details: str = "",
               order_id=None, payment_transaction_id=None) -> Refund | None:
    """Enregistre une somme due à l'acheteur (à verser puis solder par un admin)."""
    if amount <= 0:
        return None
    r = Refund(buyer_id=buyer_id, amount=amount, reason=reason, details=details[:1000],
               order_id=order_id, payment_transaction_id=payment_transaction_id)
    session.add(r)
    return r
