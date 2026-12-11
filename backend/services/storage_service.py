"""
storage_service.py — fichiers sur Supabase Storage, avec repli disque local en développement.

Trois buckets (créés par la migration 0003) :
  * product-images     public  — images produits (URL publique, cache CDN long)
  * blog-media         public  — médias des actualités
  * company-documents  privé   — pièces KYC des fournisseurs : jamais d'URL publique,
                                  lues via une URL signée de courte durée (admin uniquement)

En base on stocke :
  * pour les buckets publics, l'URL publique (le frontend l'affiche telle quelle) ;
  * pour les documents, une référence « company-documents/<user_id>/<fichier> », jamais une URL.

Sans SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY (dev, tests), les fichiers vont sur disque :
publics sous uploads/ (servi par /uploads), privés sous private_uploads/ (jamais servi en statique).
"""
from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote, unquote

import httpx

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

PRODUCT_IMAGES = "product-images"
PRODUCT_VIDEOS = "product-videos"   # migration 0019 : envoi direct du navigateur (URL signée)
BLOG_MEDIA = "blog-media"
COMPANY_DOCUMENTS = "company-documents"
PUBLIC_BUCKETS = {PRODUCT_IMAGES, PRODUCT_VIDEOS, BLOG_MEDIA}

# Dossiers du repli local (publics : sous le montage statique /uploads)
_LOCAL_PUBLIC = {PRODUCT_IMAGES: Path("uploads/products"), PRODUCT_VIDEOS: Path("uploads/product-videos"),
                 BLOG_MEDIA: Path("uploads/blog")}
_LOCAL_PRIVATE = Path("private_uploads/documents")

MAX_IMAGE_SIZE = 5 * 1024 * 1024     # 5 Mo
MAX_DOC_SIZE = 10 * 1024 * 1024      # 10 Mo
MAX_MEDIA_SIZE = 50 * 1024 * 1024    # 50 Mo

IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
               ".webp": "image/webp", ".gif": "image/gif"}
DOC_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


class StorageError(Exception):
    """Échec côté stockage (réseau, quota…) : à traduire en 502/503 par l'appelant."""


# ── Contrôle du contenu ──────────────────────────────────────────────────────
# Le Content-Type et l'extension viennent du client : on vérifie la signature réelle du fichier.
_MAGIC = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "application/pdf": (b"%PDF-",),
}

def sniff_matches(content: bytes, content_type: str) -> bool:
    if content_type == "image/webp":
        return content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    sigs = _MAGIC.get(content_type)
    return True if sigs is None else content.startswith(sigs)


def _check(content: bytes, filename: str, types: dict[str, str], max_size: int, label: str) -> tuple[str, str]:
    ext = Path(filename or "").suffix.lower()
    ct = types.get(ext)
    if not ct:
        raise ValueError(f"Extension non supportée : {ext or '(aucune)'}")
    if len(content) > max_size:
        raise ValueError(f"{label} trop volumineux (max {max_size // (1024 * 1024)} Mo)")
    if not sniff_matches(content, ct):
        raise ValueError("Le contenu du fichier ne correspond pas à son extension")
    return ext, ct


# ── Supabase Storage (API REST) ──────────────────────────────────────────────
def _base() -> str:
    return settings.supabase_url.rstrip("/") + "/storage/v1"

def _headers(extra: dict | None = None) -> dict:
    key = settings.supabase_service_role_key
    return {"apikey": key, "Authorization": f"Bearer {key}", **(extra or {})}

def public_url(bucket: str, path: str) -> str:
    return f"{_base()}/object/public/{bucket}/{quote(path, safe='/@')}"


async def _put(bucket: str, path: str, content: bytes, content_type: str, cache: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(f"{_base()}/object/{bucket}/{quote(path)}", content=content,
                                  headers=_headers({"Content-Type": content_type, "Cache-Control": cache,
                                                    "x-upsert": "false"}))
    except httpx.HTTPError as e:
        raise StorageError(f"Stockage injoignable : {e}") from e
    if r.status_code >= 300:
        logger.error(f"Storage upload {bucket}/{path} failed: {r.status_code} {r.text[:200]}")
        raise StorageError("Échec de l'envoi du fichier")


async def store(bucket: str, path: str, content: bytes, content_type: str) -> str:
    """Enregistre le fichier. Renvoie l'URL publique (bucket public) ou la référence (bucket privé)."""
    public = bucket in PUBLIC_BUCKETS
    if settings.storage_enabled:
        await _put(bucket, path, content, content_type,
                   "public, max-age=31536000, immutable" if public else "private, max-age=0")
        return public_url(bucket, path) if public else f"{bucket}/{path}"
    # Repli local
    root = _LOCAL_PUBLIC[bucket] if public else _LOCAL_PRIVATE
    dest = root / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    if public:
        return "/" + dest.as_posix()
    return f"{bucket}/{path}"


# ── API métier ───────────────────────────────────────────────────────────────
async def upload_image(content: bytes, filename: str, owner_id: str) -> str:
    """Image produit → URL publique. `filename` doit déjà être unique (uuid)."""
    _, ct = _check(content, filename, IMAGE_TYPES, MAX_IMAGE_SIZE, "Image")
    return await store(PRODUCT_IMAGES, f"{owner_id}/{filename}", content, ct)


async def signed_video_upload(owner_id: str, filename: str) -> dict:
    """Vidéo produit : URL d'envoi signée, à usage unique, vers « product-videos/<owner>/<fichier> ».
    Le navigateur envoie le fichier directement au stockage : une vidéo dépasse la taille de requête
    acceptée par l'API (4,5 Mo). Le bucket impose lui-même type et taille (migration 0019)."""
    if not settings.storage_enabled:
        raise StorageError("Envoi de vidéos indisponible sans stockage Supabase")
    path = f"{owner_id}/{filename}"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"{_base()}/object/upload/sign/{PRODUCT_VIDEOS}/{quote(path)}", headers=_headers())
    except httpx.HTTPError as e:
        raise StorageError(f"Stockage injoignable : {e}") from e
    if r.status_code >= 300:
        logger.error(f"Signed video upload failed: {r.status_code} {r.text[:200]}")
        raise StorageError("Impossible de préparer l'envoi de la vidéo")
    signed = r.json().get("url") or ""
    return {"upload_url": f"{_base()}{signed}" if signed.startswith("/") else signed,
            "url": public_url(PRODUCT_VIDEOS, path)}


async def check_product_video(url: str, owner_id: str, max_bytes: int) -> None:
    """Vérifie qu'une vidéo annoncée est bien dans le dossier du fournisseur, envoyée, et dans les limites."""
    parsed = _split_public(url or "")
    if not parsed or parsed[0] != PRODUCT_VIDEOS or not parsed[1].startswith(f"{owner_id}/"):
        raise ValueError("Vidéo inconnue")
    if not settings.storage_enabled:
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.head(url)
    except httpx.HTTPError as e:
        raise StorageError(f"Stockage injoignable : {e}") from e
    if r.status_code >= 300:
        raise ValueError("Vidéo introuvable : l'envoi n'est pas allé au bout")
    if int(r.headers.get("content-length") or 0) > max_bytes:
        raise ValueError("Vidéo trop volumineuse")
    if not (r.headers.get("content-type") or "").startswith("video/"):
        raise ValueError("Ce fichier n'est pas une vidéo")


async def upload_document(content: bytes, filename: str, owner_id: str) -> str:
    """Pièce KYC → référence privée « company-documents/<owner>/<fichier> »."""
    _, ct = _check(content, filename, DOC_TYPES, MAX_DOC_SIZE, "Document")
    return await store(COMPANY_DOCUMENTS, f"{owner_id}/{filename}", content, ct)


async def upload_media(content: bytes, filename: str, content_type: str, folder: str) -> str:
    """Média d'actualité (type déjà validé par l'appelant) → URL publique."""
    if len(content) > MAX_MEDIA_SIZE:
        raise ValueError("Fichier trop volumineux (max 50 Mo)")
    if not sniff_matches(content, content_type):
        raise ValueError("Le contenu du fichier ne correspond pas à son type")
    return await store(BLOG_MEDIA, f"{folder}/{filename}", content, content_type)


async def list_objects(bucket: str) -> list[dict]:
    """Tous les fichiers d'un bucket public, sur deux niveaux (« <dossier>/<fichier> ») :
    [{name, created_at}]. Passe par l'API Storage : le rôle base de données de l'API ne lit pas le schéma storage."""
    out: list[dict] = []
    if not settings.storage_enabled:
        root = _LOCAL_PUBLIC[bucket]
        for f in root.glob("*/*") if root.exists() else []:
            out.append({"name": f.relative_to(root).as_posix(), "created_at": None})
        return out

    async def page(client, prefix: str, offset: int) -> list[dict]:
        r = await client.post(f"{_base()}/object/list/{bucket}", headers=_headers(),
                              json={"prefix": prefix, "limit": 1000, "offset": offset,
                                    "sortBy": {"column": "name", "order": "asc"}})
        if r.status_code >= 300:
            raise StorageError(f"Liste du stockage impossible ({r.status_code})")
        return r.json()

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            folders = [x["name"] for x in await page(client, "", 0) if x.get("id") is None]
            for folder in folders:
                offset = 0
                while True:
                    items = await page(client, f"{folder}/", offset)
                    out += [{"name": f"{folder}/{x['name']}", "created_at": x.get("created_at")}
                            for x in items if x.get("id") is not None]
                    if len(items) < 1000:
                        break
                    offset += 1000
    except httpx.HTTPError as e:
        raise StorageError(f"Stockage injoignable : {e}") from e
    return out


def _split_public(url: str) -> tuple[str, str] | None:
    """URL publique (Supabase ou locale) → (bucket, chemin), ou None si elle n'est pas à nous."""
    if settings.supabase_url and url.startswith(_base() + "/object/public/"):
        bucket, _, path = url[len(_base() + "/object/public/"):].partition("/")
        path = unquote(path)   # nom réel de l'objet (« %40 » → « @ »)
        return (bucket, path) if bucket in PUBLIC_BUCKETS and path else None
    for bucket, root in _LOCAL_PUBLIC.items():
        prefix = "/" + root.as_posix() + "/"
        if url.startswith(prefix):
            return bucket, url[len(prefix):]
    return None


async def delete_public(urls: list[str]) -> None:
    """Supprime des fichiers publics. Best-effort : appelé après le commit, n'échoue jamais."""
    by_bucket: dict[str, list[str]] = {}
    for u in urls or []:
        parsed = _split_public(u or "")
        if parsed:
            by_bucket.setdefault(parsed[0], []).append(parsed[1])
    for bucket, paths in by_bucket.items():
        try:
            if settings.storage_enabled:
                async with httpx.AsyncClient(timeout=30) as client:
                    for i in range(0, len(paths), 200):   # par paquets : une requête reste courte
                        await client.request("DELETE", f"{_base()}/object/{bucket}", json={"prefixes": paths[i:i + 200]},
                                             headers=_headers())
            else:
                root = _LOCAL_PUBLIC[bucket].resolve()
                for p in paths:
                    f = (root / p).resolve()
                    if f.is_relative_to(root) and f.is_file():
                        f.unlink()
        except Exception as e:
            logger.warning(f"Storage delete {bucket} failed: {e}")


async def signed_document_url(ref: str, expires_in: int = 300) -> str | None:
    """Référence de document privé → URL signée (Supabase) ou None en repli local
    (l'appelant sert alors le fichier lui-même via local_document_path)."""
    bucket, _, path = ref.partition("/")
    if bucket != COMPANY_DOCUMENTS or not path:
        raise ValueError("Référence de document invalide")
    if not settings.storage_enabled:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"{_base()}/object/sign/{bucket}/{quote(path)}",
                                  json={"expiresIn": expires_in}, headers=_headers())
    except httpx.HTTPError as e:
        raise StorageError(f"Stockage injoignable : {e}") from e
    if r.status_code >= 300:
        raise StorageError("Document introuvable dans le stockage")
    signed = r.json().get("signedURL") or r.json().get("signedUrl")
    return f"{_base()}{signed}" if signed and signed.startswith("/") else signed


_LEGACY_DOCS = Path("uploads/documents")   # avant Supabase : « /uploads/documents/<fichier> »

def local_document_path(ref: str) -> Path | None:
    if ref.startswith("/uploads/documents/"):
        root, path = _LEGACY_DOCS.resolve(), ref[len("/uploads/documents/"):]
    else:
        bucket, _, path = ref.partition("/")
        if bucket != COMPANY_DOCUMENTS:
            return None
        root = _LOCAL_PRIVATE.resolve()
    f = (root / path).resolve()
    return f if f.is_relative_to(root) and f.is_file() else None
