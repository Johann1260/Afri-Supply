"""Certificats et fiches techniques joints à un devis (F4.5) ou à une commande préparée (F5.4).

Le fournisseur dépose ; l'acheteur concerné, le fournisseur et AfriSupply les consultent par un
lien signé de courte durée. Les fichiers restent privés (même stockage que les pièces KYC)."""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from slowapi import Limiter
from services.rate_limit import make_limiter
from slowapi.util import get_remote_address
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import RFQ, Order, Quotation, TradeDocument
from db.serialize import parse_uuid
from db.session import get_session
from dependencies import get_current_user
from services import storage_service as storage
from services.notification_service import add_notification

router = APIRouter(prefix="/documents", tags=["documents"])
limiter = make_limiter()

KINDS = ("certificate", "datasheet", "invoice", "other")
MAX_PER_TARGET = 8


def _is_admin(u: dict) -> bool:
    return u.get("user_type") == "admin"


async def _quotation(session: AsyncSession, quotation_id: str) -> tuple[Quotation, RFQ]:
    qid = parse_uuid(quotation_id)
    q = await session.get(Quotation, qid) if qid else None
    rfq = await session.get(RFQ, q.rfq_id) if q else None
    if not q or not rfq: raise HTTPException(404, "Devis introuvable")
    return q, rfq


async def _order(session: AsyncSession, order_id: str) -> Order:
    oid = parse_uuid(order_id)
    o = await session.get(Order, oid) if oid else None
    if not o: raise HTTPException(404, "Commande introuvable")
    return o


def _out(d: TradeDocument) -> dict:
    return {"id": str(d.id), "kind": d.kind, "name": d.name, "created_at": d.created_at.isoformat(),
            "quotation_id": str(d.quotation_id) if d.quotation_id else None,
            "order_id": str(d.order_id) if d.order_id else None}


async def _store(session: AsyncSession, u: dict, file: UploadFile, kind: str, **target) -> TradeDocument:
    if kind not in KINDS: raise HTTPException(400, "Type de document inconnu")
    col = TradeDocument.quotation_id if "quotation_id" in target else TradeDocument.order_id
    count = (await session.execute(select(func.count()).where(col == next(iter(target.values()))))).scalar_one()
    if count >= MAX_PER_TARGET: raise HTTPException(400, f"{MAX_PER_TARGET} documents au plus")
    data = await file.read()
    name = Path(file.filename or "document").name[:120]
    try:
        ref = await storage.upload_document(data, f"{uuid.uuid4()}{Path(name).suffix.lower()}",
                                            f"trade-documents/{u['id']}")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    doc = TradeDocument(uploader_id=parse_uuid(u["id"]), kind=kind, ref=ref, name=name, **target)
    session.add(doc)
    return doc


@router.post("/quotation/{quotation_id}", status_code=201)
@limiter.limit("20/minute")
async def attach_to_quotation(request: Request, quotation_id: str, kind: str = Form("certificate"),
                              file: UploadFile = File(...), u: dict = Depends(get_current_user),
                              session: AsyncSession = Depends(get_session)):
    q, rfq = await _quotation(session, quotation_id)
    if str(q.supplier_id) != u["id"]: raise HTTPException(403, "Seul l'auteur du devis peut y joindre un document")
    if q.status not in ("pending", "accepted"): raise HTTPException(400, "Devis clos")
    doc = await _store(session, u, file, kind, quotation_id=q.id)
    add_notification(session, rfq.buyer_id, "quotation", "Document ajouté à un devis",
                     f"Un fournisseur a joint « {doc.name} » à son devis.", rfq.id)
    await session.commit()
    return _out(doc)


@router.post("/order/{order_id}", status_code=201)
@limiter.limit("20/minute")
async def attach_to_order(request: Request, order_id: str, kind: str = Form("certificate"),
                          file: UploadFile = File(...), u: dict = Depends(get_current_user),
                          session: AsyncSession = Depends(get_session)):
    o = await _order(session, order_id)
    if str(o.supplier_id) != u["id"]: raise HTTPException(403, "Fournisseur de la commande uniquement")
    if o.payment_status != "paid" or o.status in ("cancelled", "refunded"):
        raise HTTPException(400, "Commande non payée ou annulée")
    doc = await _store(session, u, file, kind, order_id=o.id)
    add_notification(session, o.buyer_id, "order", f"Commande {o.order_number}",
                     f"Le fournisseur a joint « {doc.name} » à votre commande.", o.id)
    await session.commit()
    return _out(doc)


@router.get("/quotation/{quotation_id}")
async def list_for_quotation(quotation_id: str, u: dict = Depends(get_current_user),
                             session: AsyncSession = Depends(get_session)):
    q, rfq = await _quotation(session, quotation_id)
    if not _is_admin(u) and u["id"] not in (str(q.supplier_id), str(rfq.buyer_id)):
        raise HTTPException(404, "Devis introuvable")
    rows = (await session.execute(select(TradeDocument).where(TradeDocument.quotation_id == q.id)
                                  .order_by(TradeDocument.created_at))).scalars().all()
    return [_out(d) for d in rows]


@router.get("/order/{order_id}")
async def list_for_order(order_id: str, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    o = await _order(session, order_id)
    if not _is_admin(u) and u["id"] not in (str(o.supplier_id), str(o.buyer_id)):
        raise HTTPException(404, "Commande introuvable")
    rows = (await session.execute(select(TradeDocument).where(TradeDocument.order_id == o.id)
                                  .order_by(TradeDocument.created_at))).scalars().all()
    return [_out(d) for d in rows]


async def _readable(session: AsyncSession, doc_id: str, u: dict) -> TradeDocument:
    did = parse_uuid(doc_id)
    d = await session.get(TradeDocument, did) if did else None
    if d is None: raise HTTPException(404, "Document introuvable")
    if _is_admin(u): return d
    if d.quotation_id:
        q, rfq = await _quotation(session, str(d.quotation_id))
        parties = (str(q.supplier_id), str(rfq.buyer_id))
    else:
        o = await _order(session, str(d.order_id))
        parties = (str(o.supplier_id), str(o.buyer_id))
    if u["id"] not in parties: raise HTTPException(404, "Document introuvable")
    return d


@router.get("/{doc_id}/file")
async def get_file(doc_id: str, u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    d = await _readable(session, doc_id, u)
    try:
        url = await storage.signed_document_url(d.ref)
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    if url: return {"url": url, "name": d.name}
    path = storage.local_document_path(d.ref)
    if not path: raise HTTPException(404, "Document introuvable")
    return FileResponse(path, filename=d.name)


@router.delete("/{doc_id}")
async def delete_doc(doc_id: str, u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    d = await _readable(session, doc_id, u)
    if str(d.uploader_id) != u["id"]: raise HTTPException(403, "Seul l'auteur peut retirer ce document")
    await session.delete(d)
    await session.commit()
    return {"message": "Document retiré"}
