import hashlib
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_redis
from db.models import BlogPost, User
from db.serialize import parse_uuid, row_to_dict
from db.session import get_session
from dependencies import get_current_user_optional, require_perm
from models.admin_role import has_permission
from models.common import BlogPostCreate, BlogPostUpdate
from services import storage_service as storage

router = APIRouter(prefix="/blog", tags=["blog"])

def _can_see_drafts(u: dict | None) -> bool:
    return bool(u and u.get("user_type") == "admin" and has_permission(u, "manage_actualites"))

async def _post_dict(session: AsyncSession, post: BlogPost) -> dict:
    d = row_to_dict(post)
    d["author_name"] = (await session.execute(select(User.full_name).where(User.id == post.author_id))
                        ).scalar_one_or_none() if post.author_id else None
    return d

@router.get("")
async def get_posts(skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=50), published: bool = True,
                    u: dict | None = Depends(get_current_user_optional),
                    session: AsyncSession = Depends(get_session)):
    # Les brouillons ne sont listés que pour les admins habilités
    conds = [] if (not published and _can_see_drafts(u)) else [BlogPost.is_published.is_(True)]
    rows = (await session.execute(select(BlogPost, User.full_name)
            .outerjoin(User, User.id == BlogPost.author_id).where(*conds)
            .order_by(BlogPost.created_at.desc()).offset(skip).limit(limit))).all()
    total = (await session.execute(select(func.count()).select_from(BlogPost).where(*conds))).scalar_one()
    posts = [{**row_to_dict(p), "author_name": name} for p, name in rows]
    return {"posts": posts, "total": total}

@router.get("/{post_id}")
async def get_post(post_id: str, u: dict | None = Depends(get_current_user_optional),
                   session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(post_id)
    post = await session.get(BlogPost, pid) if pid else None
    if not post or (not post.is_published and not _can_see_drafts(u)):
        raise HTTPException(404, "Article non trouvé")
    return await _post_dict(session, post)


_BOT = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|curl|wget|python|headless", re.I)

def _visitor_key(request: Request, u: dict | None) -> str:
    if u:
        return f"u:{u['id']}"
    fwd = request.headers.get("x-forwarded-for", "")
    ip = request.headers.get("x-real-ip") or (fwd.split(",")[0].strip() if fwd else "")         or (request.client.host if request.client else "")
    raw = f"{ip}|{request.headers.get('user-agent', '')}"
    return "a:" + hashlib.sha256(raw.encode()).hexdigest()[:32]

@router.post("/{post_id}/view")
async def record_view(post_id: str, request: Request, u: dict | None = Depends(get_current_user_optional),
                      session: AsyncSession = Depends(get_session)):
    """Une vue = un lecteur distinct par article et par 24 h ; robots et admins ne comptent pas."""
    pid = parse_uuid(post_id)
    post = await session.get(BlogPost, pid) if pid else None
    if not post or not post.is_published:
        raise HTTPException(404, "Article non trouvé")
    counted = False
    if not (u and u.get("user_type") == "admin") and not _BOT.search(request.headers.get("user-agent", "")):
        r = await get_redis()
        fresh = True
        if r:
            try:
                fresh = bool(await r.set(f"blogview:{pid}:{_visitor_key(request, u)}", 1, nx=True, ex=86400))
            except Exception:
                fresh = True   # Redis indisponible : on compte plutôt que de perdre la vue
        if fresh:
            await session.execute(update(BlogPost).where(BlogPost.id == pid).values(views=BlogPost.views + 1))
            await session.commit()
            counted = True
    views = (await session.execute(select(BlogPost.views).where(BlogPost.id == pid))).scalar_one()
    return {"views": views, "counted": counted}

@router.post("")
async def create_post(data: BlogPostCreate, u: dict = Depends(require_perm("manage_actualites")),
                      session: AsyncSession = Depends(get_session)):
    post = BlogPost(**data.model_dump(exclude_none=True), author_id=parse_uuid(u["id"]))
    session.add(post)
    await session.commit()
    await session.refresh(post)
    return await _post_dict(session, post)

@router.put("/{post_id}")
async def update_post(post_id: str, data: BlogPostUpdate, u: dict = Depends(require_perm("manage_actualites")),
                      session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(post_id)
    post = await session.get(BlogPost, pid) if pid else None
    if not post: raise HTTPException(404, "Article non trouvé")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(post, k, v)
    await session.commit()
    await session.refresh(post)
    return await _post_dict(session, post)

@router.delete("/{post_id}")
async def delete_post(post_id: str, u: dict = Depends(require_perm("manage_actualites")),
                      session: AsyncSession = Depends(get_session)):
    pid = parse_uuid(post_id)
    post = await session.get(BlogPost, pid) if pid else None
    if post:
        await session.delete(post)
        await session.commit()
    return {"message": "Article supprimé"}

_COVER_TYPES = {"image/jpeg", "image/png", "image/webp"}
_COVER_MAX = 8 * 1024 * 1024

@router.post("/{post_id}/cover")
async def upload_cover(post_id: str, file: UploadFile = File(...), u: dict = Depends(require_perm("manage_actualites")),
                       session: AsyncSession = Depends(get_session)):
    """Image de couverture d'un article : remplace la précédente (qui est supprimée du stockage)."""
    pid = parse_uuid(post_id)
    post = await session.get(BlogPost, pid) if pid else None
    if not post: raise HTTPException(404, "Article non trouvé")
    ct = file.content_type or ""
    if ct not in _COVER_TYPES:
        raise HTTPException(400, "Image JPEG, PNG ou WebP attendue")
    raw = await file.read()
    if len(raw) > _COVER_MAX:
        raise HTTPException(413, "Image trop volumineuse (max 8 Mo)")
    ext = re.sub(r"[^.a-z0-9]", "", Path(file.filename).suffix.lower())[:6] if file.filename else ""
    try:
        url = await storage.upload_media(raw, f"{uuid.uuid4().hex}{ext}", ct, f"blog/{post.id}")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except storage.StorageError as e:
        raise HTTPException(502, str(e))
    old = post.cover_image
    post.cover_image = url
    await session.commit()
    await session.refresh(post)
    if old and old != url:
        await storage.delete_public([old])   # ne touche que nos propres fichiers
    return await _post_dict(session, post)
