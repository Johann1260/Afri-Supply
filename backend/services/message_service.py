"""Messagerie (PostgreSQL) — règles communes à l'API REST et au WebSocket.

* On peut écrire à un partenaire avec qui on a une commande payée (dans un sens ou dans l'autre).
* Avant tout paiement, un acheteur peut poser une question à un fournisseur sur l'un de SES produits
  (prix de livraison, délais...) ; le fournisseur peut alors lui répondre dans cette conversation.
  Les coordonnées restent bloquées par le filtre anti-contournement.
* Les admins ne sont pas limités.
* Un message qui tente de contourner la plateforme (téléphone, email...) n'est pas transmis :
  la tentative est journalisée et l'auteur reçoit un message système d'avertissement.
"""
from __future__ import annotations

import html
import re

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import BypassAttempt, Message, Order, Product, User
from db.serialize import parse_uuid, row_to_dict
from services.notification_service import add_notification
from services.bypass_service import BLOCKED_TEXT, detect_bypass, generate_anonymous_id, localize_anonymous_id

SYSTEM_ID = "system"   # identifiant d'API des messages système (sender_id NULL en base)
SYSTEM_NAME = "AfriSupply"


class MessageRefused(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def sanitize(v, n=2000) -> str:
    return re.sub(r"<[^>]+>", "", html.unescape(str(v)))[:n].strip()



async def has_paid_order(session: AsyncSession, a, b) -> bool:
    a, b = parse_uuid(a), parse_uuid(b)
    q = select(Order.id).where(Order.payment_status == "paid", or_(
        and_(Order.buyer_id == a, Order.supplier_id == b),
        and_(Order.buyer_id == b, Order.supplier_id == a))).limit(1)
    return (await session.execute(q)).first() is not None


async def may_write(session: AsyncSession, user: dict, uid, rid, pid) -> bool:
    """Règle d'ouverture d'une conversation (voir l'en-tête du module)."""
    if rid == uid or user.get("user_type") == "admin":
        return True
    if await has_paid_order(session, uid, rid):
        return True
    if user.get("user_type") == "buyer" and pid is not None:
        owner = await session.scalar(select(Product.supplier_id).where(Product.id == pid))
        if owner == rid:
            return True
    # Réponse à quelqu'un qui nous a déjà écrit (message non système)
    q = select(Message.id).where(Message.sender_id == rid, Message.receiver_id == uid).limit(1)
    return (await session.execute(q)).first() is not None


async def _context(session: AsyncSession, uid, rid, order_id: str | None, rfq_id: str | None) -> dict:
    """Commande ou demande citée : elle doit concerner les deux interlocuteurs."""
    from db.models import Order, RFQ
    out = {}
    if order_id:
        oid = parse_uuid(order_id)
        o = await session.get(Order, oid) if oid else None
        if not o or {o.buyer_id, o.supplier_id} != {uid, rid}:
            raise MessageRefused(404, "Commande introuvable pour cette conversation")
        out["order_id"] = o.id
    if rfq_id:
        qid = parse_uuid(rfq_id)
        r = await session.get(RFQ, qid) if qid else None
        if not r or r.buyer_id not in (uid, rid):
            raise MessageRefused(404, "Demande introuvable pour cette conversation")
        out["rfq_id"] = r.id
    return out


async def _rfq_party(session: AsyncSession, rfq_id, uid, rid) -> bool:
    """Acheteur et fournisseur liés par une demande (invité ou ayant chiffré) peuvent en parler."""
    if rfq_id is None:
        return False
    from db.models import Quotation, RFQ, RFQInvitation
    r = await session.get(RFQ, rfq_id)
    supplier = rid if r.buyer_id == uid else uid
    if await session.get(RFQInvitation, (r.id, supplier)):
        return True
    return bool(await session.scalar(select(Quotation.id).where(Quotation.rfq_id == r.id,
                                                                Quotation.supplier_id == supplier).limit(1)))


async def send(session: AsyncSession, user: dict, receiver_id: str, content: str,
               product_id: str | None, reason: str, order_id: str | None = None,
               rfq_id: str | None = None) -> tuple[Message, bool]:
    """Valide puis enregistre un message (sans commit). Retourne (message, bloqué).
    Le fil peut être rattaché à un produit, une commande ou une demande de devis (B8.1)."""
    rid = parse_uuid(receiver_id)
    if rid is None or not await session.get(User, rid):
        raise MessageRefused(404, "Destinataire non trouvé")
    uid = parse_uuid(user["id"])
    pid = parse_uuid(product_id) if product_id else None
    ctx = await _context(session, uid, rid, order_id, rfq_id)
    if not (await may_write(session, user, uid, rid, pid) or await _rfq_party(session, ctx.get("rfq_id"), uid, rid)):
        raise MessageRefused(403, "Commande payée requise pour démarrer cette conversation")
    content = sanitize(content)
    if not content:
        raise MessageRefused(400, "Message vide")
    if detect_bypass(content):
        session.add(BypassAttempt(user_id=uid, target_id=rid, original_content=content, reason=reason))
        # Le contenu n'est jamais transmis : seul l'auteur reçoit l'avertissement
        msg = Message(sender_id=None, receiver_id=uid, product_id=pid, content=BLOCKED_TEXT, is_system=True, **ctx)
        blocked = True
    else:
        # Prévenir le destinataire une seule fois tant qu'il n'a pas lu (pas une notification par message)
        already_unread = (await session.execute(select(Message.id).where(
            Message.sender_id == uid, Message.receiver_id == rid, Message.is_read.is_(False)).limit(1))).first()
        msg = Message(sender_id=uid, receiver_id=rid, product_id=pid, content=content, **ctx)
        blocked = False
        if not already_unread:
            who = localize_anonymous_id(generate_anonymous_id(str(uid)), "fr")
            add_notification(session, rid, "message", "Nouveau message", f"{who} vous a écrit : {content[:80]}",
                             related_id=uid)
    session.add(msg)
    await session.flush()
    await session.refresh(msg)
    return msg, blocked


def _name(user_id: str | None, viewer_id: str, lang: str) -> str:
    if user_id is None:
        return SYSTEM_NAME
    if user_id == viewer_id:
        return "Vous" if lang == "fr" else "You"
    return localize_anonymous_id(generate_anonymous_id(user_id), lang)


def message_dict(m: Message, viewer_id: str, lang: str = "fr", you_label: bool = False) -> dict:
    d = row_to_dict(m)
    if d["sender_id"] is None:
        d["sender_id"] = SYSTEM_ID
    for role in ("sender", "receiver"):
        pid = None if d[f"{role}_id"] == SYSTEM_ID else d[f"{role}_id"]
        if you_label:
            d[f"{role}_name"] = _name(pid, viewer_id, lang)
        else:  # l'auteur voit aussi son propre identifiant anonyme (format historique)
            d[f"{role}_name"] = SYSTEM_NAME if pid is None else localize_anonymous_id(generate_anonymous_id(pid), lang)
    d["is_system_warning"] = m.is_system
    return d
