"""
media_standard.py — format unique des photos et vidéos produits.

Photos : chaque image envoyée par un fournisseur est réécrite au même gabarit, quelle que soit sa source
(téléphone, scan, capture) :
  * orientation corrigée (EXIF), métadonnées retirées (position GPS des photos de téléphone comprise) ;
  * carré de 1200 × 1200 px, fond blanc, produit entier centré (pas de recadrage qui couperait l'article) ;
  * WebP qualité 82 : ~60 à 150 Ko, net sur un écran de téléphone comme d'ordinateur.

Vidéos : pas de conversion côté serveur (pas de ffmpeg sur la plateforme d'hébergement). Les règles sont
contrôlées à l'envoi : MP4, WebM ou MOV, 60 s et 50 Mo au plus, 3 par produit, une image de couverture
générée à partir de la vidéo et passée au même gabarit que les photos.
"""
from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

IMAGE_SIZE = 1200          # côté du carré final
IMAGE_MIN_SIDE = 300       # en dessous, la photo serait floue une fois agrandie
IMAGE_QUALITY = 82

VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
VIDEO_MAX_BYTES = 50 * 1024 * 1024
VIDEO_MAX_SECONDS = 60
VIDEO_MAX_PER_PRODUCT = 3

# Garde-fou contre les images « bombes » (dimensions énormes, fichier minuscule)
Image.MAX_IMAGE_PIXELS = 60_000_000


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
