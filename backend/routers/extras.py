"""Compléments du logigramme (décembre 2026) :
pièces jointes d'une demande de devis relues par l'équipe (B5.5), liste de contrôle RCCM / NIU (A1.3),
fiche de revue produit avec score et doublons (A2.1), attributs par famille (A6.5, F2.2),
signalement d'un message ou d'un avis (U.19), recherche globale (U.2)."""
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Category, ContentReport, Message, Order, Product, RFQ, RFQInvitation, Review, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user, require_perm
from services import storage_service as storage
from services.admin_log_service import log_action
from services.cache_service import CATEGORIES_KEY, cache_del, cache_del_pattern
from services.kyc_service import checklist
from services.notification_service import add_notification
from services.rate_limit import make_limiter

router = APIRouter(tags=["extras"])
limiter = make_limiter()
MAX_RFQ_FILES = 6
SEP = "::"


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── B5.5 Plans et pièces jointes d'une demande ───────────────────────────────
def _split(att: str) -> tuple[str, str]:
    name, _, ref = att.partition(SEP)
    return (name, ref) if ref else (Path(att).name, att)


async def _rfq_or_404(session: AsyncSession, rfq_id: str) -> RFQ:
    rid = parse_uuid(rfq_id)
    rfq = await session.get(RFQ, rid) if rid else None
    if not rfq: raise HTTPException(404, "Demande non trouvée")
    return rfq


@router.post("/rfq/{rfq_id}/attachments", status_code=201)
@limiter.limit("20/minute")
async def add_rfq_attachment(request: Request, rfq_id: str, file: UploadFile = File(...),
                             u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    rfq = await _rfq_or_404(session, rfq_id)
    if str(rfq.buyer_id) != u["id"]: raise HTTPException(403, "Seul l'acheteur joint des plans à sa demande")
    if len(rfq.attachments or []) >= MAX_RFQ_FILES: raise HTTPException(400, f"{MAX_RFQ_FILES} fichiers au plus")
    name = Path(file.filename or "plan").name[:120].replace(SEP, "-")
    try:
        ref = await storage.upload_document(await file.read(), f"{uuid.uuid4()}{Path(name).suffix.lower()}",
                                            f"rfq-attachments/{u['id']}")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    rfq.attachments = list(rfq.attachments or []) + [f"{name}{SEP}{ref}"]
    rfq.attachments_approved = False      # tout nouveau fichier repasse par la relecture
    admins = (await session.execute(select(User.id).where(User.user_type == "admin",
                                                          User.account_status == "active"))).scalars().all()
    for a in admins:
        add_notification(session, a, "admin", "Pièce jointe à relire",
                         f"{rfq.rfq_number} — « {name} » : vérifiez qu'elle ne porte aucune coordonnée avant de la partager.",
                         rfq.id)
    await session.commit()
    return {"attachments": _att_out(rfq, True)}


def _att_out(rfq: RFQ, full: bool) -> list[dict]:
    if not full and not rfq.attachments_approved:
        return []
    return [{"index": i, "name": _split(a)[0]} for i, a in enumerate(rfq.attachments or [])]


async def _can_read_attachments(session: AsyncSession, rfq: RFQ, u: dict) -> bool:
    if u.get("user_type") == "admin" or str(rfq.buyer_id) == u["id"]:
        return True
    if u.get("user_type") != "supplier" or not rfq.attachments_approved:
        return False
    from routers.sourcing import _can_quote
    return await _can_quote(session, rfq, u) or bool(await session.get(RFQInvitation, (rfq.id, parse_uuid(u["id"]))))


@router.get("/rfq/{rfq_id}/attachments")
async def list_rfq_attachments(rfq_id: str, u: dict = Depends(get_current_user),
                               session: AsyncSession = Depends(get_session)):
    rfq = await _rfq_or_404(session, rfq_id)
    full = u.get("user_type") == "admin" or str(rfq.buyer_id) == u["id"]
    if not full and not await _can_read_attachments(session, rfq, u):
        return {"attachments": [], "pending_review": bool(rfq.attachments) and not rfq.attachments_approved}
    return {"attachments": _att_out(rfq, full), "approved": rfq.attachments_approved,
            "pending_review": bool(rfq.attachments) and not rfq.attachments_approved}


@router.get("/rfq/{rfq_id}/attachments/{index}")
async def get_rfq_attachment(rfq_id: str, index: int, u: dict = Depends(get_current_user),
                             session: AsyncSession = Depends(get_session)):
    rfq = await _rfq_or_404(session, rfq_id)
    if not await _can_read_attachments(session, rfq, u): raise HTTPException(403, "Accès refusé")
    atts = rfq.attachments or []
    if not 0 <= index < len(atts): raise HTTPException(404, "Fichier introuvable")
    name, ref = _split(atts[index])
    try:
        url = await storage.signed_document_url(ref)
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    if url: return {"url": url, "name": name}
    path = storage.local_document_path(ref)
    if not path: raise HTTPException(404, "Fichier introuvable")
    return FileResponse(path, filename=name)


@router.delete("/rfq/{rfq_id}/attachments/{index}")
async def delete_rfq_attachment(rfq_id: str, index: int, u: dict = Depends(get_current_user),
                                session: AsyncSession = Depends(get_session)):
    rfq = await _rfq_or_404(session, rfq_id)
    if str(rfq.buyer_id) != u["id"] and u.get("user_type") != "admin": raise HTTPException(403, "Accès refusé")
    atts = list(rfq.attachments or [])
    if not 0 <= index < len(atts): raise HTTPException(404, "Fichier introuvable")
    atts.pop(index)
    rfq.attachments = atts
    await session.commit()
    return {"attachments": _att_out(rfq, True)}


# ── A1.3 Liste de contrôle RCCM / NIU ────────────────────────────────────────
@router.get("/admin/users/{user_id}/kyc-checklist")
async def kyc_checklist(user_id: str, u: dict = Depends(require_perm("approve_supplier")),
                        session: AsyncSession = Depends(get_session)):
    uid = parse_uuid(user_id)
    user = await session.get(User, uid) if uid else None
    if not user: raise HTTPException(404, "Utilisateur non trouvé")
    items = checklist(user)
    dup = None
    if user.nui:
        dup = (await session.execute(select(User.anonymous_id).where(
            func.upper(User.nui) == user.nui.upper(), User.id != user.id).limit(1))).scalar_one_or_none()
    items.insert(2, {"key": "nui_unique", "label": "NIU utilisé par aucun autre compte", "auto": True,
                     "ok": dup is None, "detail": f"Déjà utilisé par {dup}" if dup else None})
    return {"items": items, "capacity": user.capacity, "nui": user.nui, "rc_number": user.rc_number}


class VerifyIn(BaseModel):
    checked: list[str] = Field(default_factory=list, max_length=20)


@router.post("/admin/users/{user_id}/verify")
async def verify_supplier(user_id: str, data: VerifyIn, u: dict = Depends(require_perm("approve_supplier")),
                          session: AsyncSession = Depends(get_session)):
    """Approuve un fournisseur seulement quand les contrôles automatiques passent et que l'admin
    a coché chaque vérification manuelle."""
    out = await kyc_checklist(user_id, u, session)
    failed = [i["label"] for i in out["items"] if i["auto"] and not i["ok"]]
    missing = [i["label"] for i in out["items"] if not i["auto"] and i["key"] not in data.checked]
    if failed or missing:
        raise HTTPException(400, "Dossier incomplet : " + "; ".join(failed + missing))
    from routers.admin import approve_user
    await log_action(u["id"], u.get("full_name", "Admin"), "kyc_checklist",
                     "Liste de contrôle complète : " + ", ".join(data.checked), "user", user_id, session=session)
    return await approve_user(user_id, u, session)


# ── A2.1 Fiche en revue : score de qualité et doublons ───────────────────────
def quality(p: Product) -> tuple[int, list[str]]:
    checks = [
        (len(p.images or []) >= 2, 20, "Au moins 2 photos"),
        (len(p.description or "") >= 80, 20, "Description d'au moins 80 caractères"),
        (len(p.specifications or {}) >= 3, 20, "Au moins 3 caractéristiques techniques"),
        (bool(p.norms), 15, "Norme indiquée"),
        (bool(p.documents), 10, "Fiche technique jointe"),
        (bool(p.price_tiers), 5, "Paliers de prix"),
        (bool(p.name_en), 5, "Nom en anglais"),
        (p.stock_quantity > 0, 5, "Stock renseigné"),
    ]
    score = sum(w for ok, w, _ in checks if ok)
    return score, [label for ok, _, label in checks if not ok]


@router.get("/admin/products/{product_id}/review")
async def product_review_sheet(product_id: str, u: dict = Depends(require_perm("manage_products")),
                               session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    p = await session.get(Product, pid) if pid else None
    if not p: raise HTTPException(404, "Produit non trouvé")
    score, missing = quality(p)
    sim = func.similarity(func.lower(Product.name), p.name.lower())
    try:
        rows = (await session.execute(select(Product.id, Product.name, Product.supplier_id, Product.price, sim.label("s"))
                .where(Product.id != p.id, sim > 0.45).order_by(sim.desc()).limit(8))).all()
    except Exception:  # pg_trgm absent : repli sur une égalité de nom
        await session.rollback()
        rows = [(i, n, s, pr, 1.0) for i, n, s, pr in (await session.execute(
            select(Product.id, Product.name, Product.supplier_id, Product.price)
            .where(Product.id != p.id, func.lower(Product.name) == p.name.lower()).limit(8))).all()]
    dups = [{"id": str(i), "name": n, "price": float(pr), "similarity": round(float(s) * 100),
             "same_supplier": s_id == p.supplier_id} for i, n, s_id, pr, s in rows]
    return {"score": score, "missing": missing, "duplicates": dups}


# ── A6.5 / F2.2 Attributs par famille ────────────────────────────────────────
class AttributesIn(BaseModel):
    attributes: list[str] = Field(default_factory=list, max_length=30)


@router.put("/admin/categories/{cat_id}/attributes")
async def set_category_attributes(cat_id: str, data: AttributesIn, u: dict = Depends(require_perm("manage_products")),
                                  session: AsyncSession = Depends(get_session)):
    cid = parse_uuid(cat_id)
    cat = await session.get(Category, cid) if cid else None
    if not cat: raise HTTPException(404, "Famille non trouvée")
    cat.attributes = list(dict.fromkeys(a.strip()[:60] for a in data.attributes if a and a.strip()))
    await log_action(u["id"], u.get("full_name", "Admin"), "category_attributes",
                     f"{cat.name} : {', '.join(cat.attributes) or 'aucun'}", "category", cat_id, session=session)
    await session.commit()
    await cache_del(CATEGORIES_KEY)
    await cache_del_pattern("cat:*")
    return row_to_dict(cat)


@router.get("/categories/{cat_id}/attributes")
async def category_attributes(cat_id: str, session: AsyncSession = Depends(get_session)):
    cid = parse_uuid(cat_id)
    cat = await session.get(Category, cid) if cid else None
    return {"attributes": list(cat.attributes or []) if cat else []}


# ── U.19 Signaler un message ou un avis ──────────────────────────────────────
class ReportIn(BaseModel):
    kind: str = Field(..., pattern="^(message|review)$")
    target_id: str
    reason: str = Field(..., min_length=2, max_length=80)
    details: str = Field("", max_length=1000)


@router.post("/reports", status_code=201)
@limiter.limit("10/minute")
async def report_content(request: Request, data: ReportIn, u: dict = Depends(get_current_user),
                         session: AsyncSession = Depends(get_session)):
    tid = parse_uuid(data.target_id)
    if not tid: raise HTTPException(404, "Contenu introuvable")
    if data.kind == "message":
        m = await session.get(Message, tid)
        if not m or str(m.receiver_id) != u["id"]: raise HTTPException(404, "Message introuvable")
    else:
        if not await session.get(Review, tid): raise HTTPException(404, "Avis introuvable")
    exists = await session.scalar(select(ContentReport.id).where(ContentReport.kind == data.kind,
                                  ContentReport.target_id == tid, ContentReport.reporter_id == parse_uuid(u["id"])))
    if exists: return {"message": "Déjà signalé, merci"}
    session.add(ContentReport(kind=data.kind, target_id=tid, reporter_id=parse_uuid(u["id"]),
                              reason=data.reason.strip(), details=data.details.strip()))
    await session.commit()
    return {"message": "Signalement transmis à l'équipe AfriSupply"}


@router.get("/admin/content-reports")
async def list_content_reports(status: str = Query("open", pattern="^(open|dismissed|actioned)$"),
                               u: dict = Depends(require_perm("manage_products")),
                               session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(ContentReport).where(ContentReport.status == status)
                                  .order_by(ContentReport.created_at.desc()).limit(200))).scalars().all()
    out = []
    for r in rows:
        excerpt = None
        if r.kind == "message":
            m = await session.get(Message, r.target_id)
            excerpt = m.content[:300] if m else None
        else:
            rv = await session.get(Review, r.target_id)
            excerpt = (rv.comment or "")[:300] if rv else None
        out.append({**row_to_dict(r), "excerpt": excerpt})
    return out


class ReportDecision(BaseModel):
    action: str = Field(..., pattern="^(dismiss|remove)$")


@router.put("/admin/content-reports/{report_id}")
async def decide_content_report(report_id: str, data: ReportDecision, u: dict = Depends(require_perm("manage_products")),
                                session: AsyncSession = Depends(get_session)):
    rid = parse_uuid(report_id)
    r = await session.get(ContentReport, rid) if rid else None
    if not r: raise HTTPException(404, "Signalement non trouvé")
    if data.action == "remove":
        if r.kind == "message":
            m = await session.get(Message, r.target_id)
            if m: m.content = "[message retiré par la modération]"
        else:
            rv = await session.get(Review, r.target_id)
            if rv: rv.comment = "[avis retiré par la modération]"
    r.status = "actioned" if data.action == "remove" else "dismissed"
    r.handled_by, r.handled_at = parse_uuid(u["id"]), _now()
    await log_action(u["id"], u.get("full_name", "Admin"), f"report_{data.action}",
                     f"Signalement {r.kind} {r.target_id}", r.kind, str(r.target_id), session=session)
    await session.commit()
    return {"message": "Signalement traité"}


# ── U.2 Recherche globale : produits, demandes de devis, commandes ───────────
@router.get("/search")
@limiter.limit("60/minute")
async def global_search(request: Request, q: str = Query(..., min_length=2, max_length=80),
                        u: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    like = f"%{q.strip()}%"
    uid = parse_uuid(u["id"])
    products = (await session.execute(select(Product.id, Product.name, Product.images).where(
        Product.is_approved.is_(True), Product.is_hidden.is_(False),
        or_(Product.name.ilike(like), Product.name_en.ilike(like), Product.norms.ilike(like)))
        .order_by(Product.review_count.desc()).limit(6))).all()
    rfq_q = select(RFQ.id, RFQ.rfq_number, RFQ.title, RFQ.product_name, RFQ.status).where(
        or_(RFQ.title.ilike(like), RFQ.rfq_number.ilike(like), RFQ.product_name.ilike(like)))
    if u.get("user_type") == "buyer":
        rfq_q = rfq_q.where(RFQ.buyer_id == uid)
    elif u.get("user_type") == "supplier":
        rfq_q = rfq_q.where(or_(RFQ.rfq_type == "public", RFQ.id.in_(
            select(RFQInvitation.rfq_id).where(RFQInvitation.supplier_id == uid))))
    rfqs = (await session.execute(rfq_q.order_by(RFQ.created_at.desc()).limit(6))).all()
    ord_q = select(Order.id, Order.order_number, Order.status, Order.total).where(Order.order_number.ilike(like))
    if u.get("user_type") != "admin":
        ord_q = ord_q.where(or_(Order.buyer_id == uid, Order.supplier_id == uid))
    orders = (await session.execute(ord_q.order_by(Order.created_at.desc()).limit(6))).all()
    return {
        "products": [{"id": str(i), "name": n, "image": (im or [None])[0]} for i, n, im in products],
        "rfqs": [{"id": str(i), "number": num, "title": t or pn, "status": st} for i, num, t, pn, st in rfqs],
        "orders": [{"id": str(i), "number": num, "status": st, "total": float(tot)} for i, num, st, tot in orders],
    }


# ── B2.3 Variantes : fiches du même fournisseur, même famille, nom proche ────
@router.get("/products/{product_id}/variants")
async def product_variants(product_id: str, session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(product_id)
    p = await session.get(Product, pid) if pid else None
    if not p or not p.is_approved: return []
    base = select(Product.id, Product.name, Product.price, Product.unit, Product.specifications).where(
        Product.id != p.id, Product.supplier_id == p.supplier_id, Product.is_approved.is_(True),
        Product.is_hidden.is_(False), Product.is_available.is_(True))
    if p.category_id:
        base = base.where(Product.category_id == p.category_id)
    stem = " ".join(p.name.split()[:2]).lower()
    try:
        sim = func.similarity(func.lower(Product.name), p.name.lower())
        rows = (await session.execute(base.where(or_(sim > 0.35, func.lower(Product.name).like(f"{stem}%")))
                                      .order_by(sim.desc()).limit(8))).all()
    except Exception:
        await session.rollback()
        rows = (await session.execute(base.where(func.lower(Product.name).like(f"{stem}%")).limit(8))).all()
    return [{"id": str(i), "name": n, "price": float(pr), "unit": u,
             "specifications": {k: v for k, v in list((sp or {}).items())[:3]}} for i, n, pr, u, sp in rows]
