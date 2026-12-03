"""Conversion lignes ORM → dict JSON, au même format que l'API Mongo d'origine :
ids en chaîne, dates ISO 8601, montants en float. Le frontend ne voit aucune différence."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import inspect


def to_json_value(v: Any) -> Any:
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, list):
        return [to_json_value(x) for x in v]
    if isinstance(v, dict):
        return {k: to_json_value(x) for k, x in v.items()}
    return v


def row_to_dict(obj: Any, exclude: Iterable[str] = ()) -> dict:
    """Colonnes d'un objet ORM → dict (relations exclues)."""
    skip = set(exclude)
    return {
        attr.key: to_json_value(getattr(obj, attr.key))
        for attr in inspect(obj).mapper.column_attrs
        if attr.key not in skip
    }


def parse_uuid(value: Any) -> uuid.UUID | None:
    """uuid valide ou None (un id mal formé = ressource introuvable, pas une erreur 500)."""
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None
