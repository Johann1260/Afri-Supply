"""
media_standard.py — format unique des photos et vidéos produits.

Photos : chaque image envoyée par un fournisseur est réécrite au même gabarit, quelle que soit sa source
(téléphone, scan, capture) :
  * orientation corrigée (EXIF), métadonnées retirées (position GPS des photos de téléphone comprise) ;
  * carré de 1200 × 1200 px, fond blanc, produit entier centré (pas de recadrage qui couperait l'article) ;
  * WebP qualité 82 : ~60 à 150 Ko, net sur un écran de téléphone comme d'ordinateur ;
  * plus une version 400 px (« <id>@400.webp » à côté de « <id>@1200.webp ») pour les listes et vignettes.

Vidéos : pas de conversion côté serveur (pas de ffmpeg sur la plateforme d'hébergement). Les règles sont
contrôlées à l'envoi : MP4, WebM ou MOV, 60 s et 50 Mo au plus, 3 par produit, une image de couverture
générée à partir de la vidéo et passée au même gabarit que les photos.
"""
from __future__ import annotations

import io
import re
import uuid

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

IMAGE_SIZE = 1200          # côté du carré final
THUMB_SIZE = 400           # version des listes et vignettes
IMAGE_MIN_SIDE = 300       # en dessous, la photo serait floue une fois agrandie
IMAGE_QUALITY = 82

VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
VIDEO_MAX_BYTES = 50 * 1024 * 1024
VIDEO_MAX_SECONDS = 60
VIDEO_MAX_PER_PRODUCT = 3

# Garde-fou contre les images « bombes » (dimensions énormes, fichier minuscule)
Image.MAX_IMAGE_PIXELS = 60_000_000


def standardize_image_set(content: bytes) -> tuple[bytes, bytes]:
    """Photo → (carré 1200 px, carré 400 px), WebP. Même contrôle que standardize_image."""
    big = standardize_image(content)
    img = Image.open(io.BytesIO(big)).resize((THUMB_SIZE, THUMB_SIZE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "WEBP", quality=80, method=6)
    return big, out.getvalue()


STANDARD_SUFFIX = "@1200.webp"
# Dans une URL publique le « @ » peut être écrit « %40 » (les premières photos converties l'étaient) :
# les deux formes désignent le même fichier.
_STD_RE = re.compile(r"(@|%40)1200\.webp$")


def is_standard(url: str) -> bool:
    return bool(_STD_RE.search(url or ""))


def thumb_of(url: str) -> str:
    return _STD_RE.sub(lambda m: f"{m.group(1)}400.webp", url) if is_standard(url) else url


async def store_standard_image(content: bytes, owner_id: str) -> str:
    """Photo au format standard : « <id>@1200.webp » (URL renvoyée) et sa vignette « <id>@400.webp »."""
    from services.storage_service import upload_image  # import tardif : storage ne dépend pas de ce module
    big, small = standardize_image_set(content)
    stem = uuid.uuid4()
    url = await upload_image(big, f"{stem}{STANDARD_SUFFIX}", owner_id)
    await upload_image(small, f"{stem}@400.webp", owner_id)
    return url


MAX_REMOTE_IMAGE = 15 * 1024 * 1024


async def fetch_image(url: str) -> bytes:
    """Télécharge une photo déjà en ligne (conversion des anciennes fiches). Unsplash : version 1600 px."""
    if url.startswith("https://images.unsplash.com/"):
        url = re.sub(r"([?&])w=\d+", r"\1w=1600", url)
    if not url.startswith("https://"):
        raise ValueError("Adresse d'image non prise en charge")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        r = await client.get(url)
    if r.status_code >= 300 or len(r.content) > MAX_REMOTE_IMAGE:
        raise ValueError(f"Téléchargement impossible ({r.status_code})")
    return r.content


def standardize_image(content: bytes) -> bytes:
    """Photo quelconque → WebP carré 1200 px, fond blanc. ValueError si l'image est illisible ou trop petite."""
    try:
        img = Image.open(io.BytesIO(content))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError("Image illisible ou trop grande") from e
    img = ImageOps.exif_transpose(img)
    if getattr(img, "is_animated", False):
        img.seek(0)
    if min(img.size) < IMAGE_MIN_SIDE:
        raise ValueError(f"Image trop petite (au moins {IMAGE_MIN_SIDE} px de côté)")

    # Transparence → fond blanc
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        img = bg
    else:
        img = img.convert("RGB")

    img.thumbnail((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), (255, 255, 255))
    canvas.paste(img, ((IMAGE_SIZE - img.width) // 2, (IMAGE_SIZE - img.height) // 2))

    out = io.BytesIO()
    canvas.save(out, "WEBP", quality=IMAGE_QUALITY, method=6)
    return out.getvalue()
