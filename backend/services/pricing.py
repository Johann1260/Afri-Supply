"""Prix effectif d'un produit : promotion datée en cours, sinon palier de quantité, sinon prix de base.
Un seul calcul, utilisé par le panier, le paiement et l'affichage : le prix vu est le prix payé."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

MAX_TIERS = 5


def promo_active(p, at: Optional[datetime] = None) -> bool:
    at = at or datetime.now(timezone.utc)
    return bool(p.promo_price is not None and p.promo_starts_at and p.promo_ends_at
                and p.promo_starts_at <= at < p.promo_ends_at)


def unit_price(p, qty: int = 1, at: Optional[datetime] = None) -> Decimal:
    if promo_active(p, at):
        return Decimal(p.promo_price)
    best = Decimal(p.price)
    for t in p.price_tiers or []:
        try:
            if qty >= int(t["min_qty"]) and Decimal(str(t["price"])) < best:
                best = Decimal(str(t["price"]))
        except (KeyError, ValueError, TypeError, InvalidOperation):
            continue
    return best


def clean_tiers(raw: Any, base_price: Decimal, moq: int) -> list[dict]:
    """Paliers : quantités croissantes au-dessus du minimum de commande, prix décroissants
    et inférieurs au prix de base. Lève ValueError avec un message lisible sinon."""
    if not raw: return []
    if not isinstance(raw, list) or len(raw) > MAX_TIERS:
        raise ValueError(f"Jusqu'à {MAX_TIERS} paliers de prix")
    tiers, last_q, last_p = [], moq, base_price
    for t in sorted(raw, key=lambda x: int(x.get("min_qty", 0)) if isinstance(x, dict) else 0):
        try:
            q, price = int(t["min_qty"]), Decimal(str(t["price"]))
        except (KeyError, ValueError, TypeError, InvalidOperation):
            raise ValueError("Palier invalide : quantité minimale et prix requis")
        if q <= last_q or price <= 0 or price >= last_p:
            raise ValueError("Chaque palier doit viser une quantité plus grande et un prix plus bas")
        tiers.append({"min_qty": q, "price": float(price)})
        last_q, last_p = q, price
    return tiers
