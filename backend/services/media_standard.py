"""
media_standard.py — format unique des photos et vidéos produits.

Photos : chaque image envoyée par un fournisseur est réécrite au même gabarit, quelle que soit sa source
(téléphone, scan, capture) :
  * orientation corrigée (EXIF), métadonnées retirées (position GPS des photos de téléphone comprise) ;
  * carré de 1200 × 1200 px qui remplit toujours la vignette :
      - photo « de situation » (chantier, atelier, stock) : recadrée au centre, sans bandes blanches ;
      - produit détouré sur fond blanc : produit entier, centré, avec une marge régulière ;
      - photo déjà passée par l'ancien gabarit (bandes blanches en haut et en bas, ou à gauche et à droite) :
        bandes retirées puis recadrée ;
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
from PIL import Image, ImageChops, ImageOps, UnidentifiedImageError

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


# Version du gabarit dans le nom du fichier (« <id>-v2@1200.webp ») : une photo d'un gabarit plus ancien
# (v1 : bandes blanches) est refaite par le bouton de conversion de l'admin.
FORMAT_VERSION = "-v2"
_CURRENT_RE = re.compile(re.escape(FORMAT_VERSION) + r"(@|%40)1200\.webp$")


def is_current(url: str) -> bool:
    return bool(_CURRENT_RE.search(url or ""))


def thumb_of(url: str) -> str:
    return _STD_RE.sub(lambda m: f"{m.group(1)}400.webp", url) if is_standard(url) else url


async def store_standard_image(content: bytes, owner_id: str) -> str:
    """Photo au format standard : « <id>@1200.webp » (URL renvoyée) et sa vignette « <id>@400.webp »."""
    from services.storage_service import upload_image  # import tardif : storage ne dépend pas de ce module
    big, small = standardize_image_set(content)
    stem = f"{uuid.uuid4()}{FORMAT_VERSION}"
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

    canvas = _square(img)
    out = io.BytesIO()
    canvas.save(out, "WEBP", quality=IMAGE_QUALITY, method=6)
    return out.getvalue()


_WHITE = 245            # au-dessus : pixel considéré comme blanc
PRODUCT_MARGIN = 0.06   # marge autour d'un produit détouré


def _white_edges(img: Image.Image) -> dict[str, bool]:
    """Pour chaque bord (bande de 3 px), vrai si au moins 97 % des pixels sont blancs."""
    g = img.convert("L").point(lambda v: 255 if v >= _WHITE else 0)
    w, h = g.size
    strips = {"top": (0, 0, w, 3), "bottom": (0, h - 3, w, h), "left": (0, 0, 3, h), "right": (w - 3, 0, w, h)}
    out = {}
    for side, box in strips.items():
        part = g.crop(box)
        hist = part.histogram()
        out[side] = hist[255] >= 0.97 * (part.width * part.height)
    return out


def _content_box(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Rectangle des pixels qui ne sont pas blancs."""
    mask = ImageChops.difference(img, Image.new("RGB", img.size, (255, 255, 255))).convert("L")
    return mask.point(lambda v: 255 if v > 255 - _WHITE else 0).getbbox()


def _cover(img: Image.Image) -> Image.Image:
    """Recadrage centré au carré, puis 1200 px."""
    side = min(img.size)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    return img.crop((left, top, left + side, top + side)).resize((IMAGE_SIZE, IMAGE_SIZE),
                                                                 Image.Resampling.LANCZOS)


def _square(img: Image.Image) -> Image.Image:
    edges = _white_edges(img)
    box = _content_box(img)
    if box is None:                                   # image toute blanche
        return Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), (255, 255, 255))
    if all(edges.values()):
        # Produit détouré sur fond blanc : entier, centré, marge régulière
        item = img.crop(box)
        inner = round(IMAGE_SIZE * (1 - 2 * PRODUCT_MARGIN))
        item.thumbnail((inner, inner), Image.Resampling.LANCZOS)
        if max(item.size) < inner:                    # petit produit : agrandi jusqu'à la marge
            k = inner / max(item.size)
            item = item.resize((max(1, round(item.width * k)), max(1, round(item.height * k))),
                               Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), (255, 255, 255))
        canvas.paste(item, ((IMAGE_SIZE - item.width) // 2, (IMAGE_SIZE - item.height) // 2))
        return canvas
    # Bandes blanches de l'ancien gabarit sur deux bords opposés : retirées avant recadrage
    l, t, r, b = 0, 0, img.width, img.height
    if edges["top"] and edges["bottom"] and not (edges["left"] or edges["right"]):
        t, b = box[1], box[3]
    elif edges["left"] and edges["right"] and not (edges["top"] or edges["bottom"]):
        l, r = box[0], box[2]
    if (r - l) < IMAGE_MIN_SIDE or (b - t) < IMAGE_MIN_SIDE:
        l, t, r, b = 0, 0, img.width, img.height
    return _cover(img.crop((l, t, r, b)))
