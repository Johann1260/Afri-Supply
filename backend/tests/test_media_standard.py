import io

import pytest
from PIL import Image

from services.media_standard import IMAGE_SIZE, standardize_image


def _img(w, h, mode="RGB", color=(10, 120, 200)):
    buf = io.BytesIO()
    Image.new(mode, (w, h), color).save(buf, "PNG")
    return buf.getvalue()


def test_scene_photo_fills_the_square():
    out = Image.open(io.BytesIO(standardize_image(_img(1600, 900)))).convert("RGB")
    assert out.size == (IMAGE_SIZE, IMAGE_SIZE)
    for xy in ((5, 5), (600, 5), (5, 600), (600, 600)):                 # pas de bande blanche
        assert out.getpixel(xy) != (255, 255, 255)


def _product_on_white(w, h, box):
    im = Image.new("RGB", (w, h), (255, 255, 255))
    im.paste(Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (200, 30, 30)), box[:2])
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_product_on_white_stays_whole_and_centred():
    # produit étroit et haut, collé à gauche : il doit revenir entier, centré, avec une marge
    out = Image.open(io.BytesIO(standardize_image(_product_on_white(1000, 800, (50, 100, 250, 700))))).convert("RGB")
    assert out.getpixel((600, 600))[0] > 150                          # produit au centre
    assert out.getpixel((600, 30)) == (255, 255, 255)                  # marge en haut
    assert out.getpixel((600, 1170)) == (255, 255, 255)                # marge en bas
    assert out.getpixel((600, 90))[0] > 150                            # occupe presque toute la hauteur


def test_old_letterboxed_photo_is_unpadded():
    # ancien gabarit : photo 1200 x 675 au centre d'un carré blanc
    im = Image.new("RGB", (1200, 1200), (255, 255, 255))
    im.paste(Image.new("RGB", (1200, 675), (40, 90, 160)), (0, 262))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    out = Image.open(io.BytesIO(standardize_image(buf.getvalue()))).convert("RGB")
    for xy in ((5, 5), (600, 5), (5, 1195), (600, 600)):
        assert out.getpixel(xy) != (255, 255, 255)


def test_transparency_becomes_white():
    out = Image.open(io.BytesIO(standardize_image(_img(500, 500, "RGBA", (0, 0, 0, 0))))).convert("RGB")
    assert out.getpixel((600, 600)) == (255, 255, 255)


def test_rejects_garbage_and_tiny():
    with pytest.raises(ValueError):
        standardize_image(b"not an image")
    with pytest.raises(ValueError):
        standardize_image(_img(100, 100))


def test_image_set_has_thumbnail():
    from services.media_standard import THUMB_SIZE, standardize_image_set
    big, small = standardize_image_set(_img(900, 600))
    assert Image.open(io.BytesIO(big)).size == (IMAGE_SIZE, IMAGE_SIZE)
    assert Image.open(io.BytesIO(small)).size == (THUMB_SIZE, THUMB_SIZE)
    assert len(small) < len(big)
