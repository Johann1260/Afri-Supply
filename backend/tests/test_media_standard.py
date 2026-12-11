import io

import pytest
from PIL import Image

from services.media_standard import IMAGE_SIZE, standardize_image


def _img(w, h, mode="RGB", color=(10, 120, 200)):
    buf = io.BytesIO()
    Image.new(mode, (w, h), color).save(buf, "PNG")
    return buf.getvalue()


def test_landscape_becomes_white_padded_square_webp():
    out = Image.open(io.BytesIO(standardize_image(_img(1600, 900))))
    assert out.format == "WEBP" and out.size == (IMAGE_SIZE, IMAGE_SIZE)
    assert out.convert("RGB").getpixel((5, 5)) == (255, 255, 255)        # bande blanche en haut
    assert out.convert("RGB").getpixel((600, 600)) != (255, 255, 255)    # produit au centre


def test_transparency_becomes_white():
    out = Image.open(io.BytesIO(standardize_image(_img(500, 500, "RGBA", (0, 0, 0, 0))))).convert("RGB")
    assert out.getpixel((600, 600)) == (255, 255, 255)


def test_rejects_garbage_and_tiny():
    with pytest.raises(ValueError):
        standardize_image(b"not an image")
    with pytest.raises(ValueError):
        standardize_image(_img(100, 100))
