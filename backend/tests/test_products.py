import uuid

from db.models import Product
from db.session import get_sessionmaker

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def real_png(w=800, h=500) -> bytes:
    import io as _io
    from PIL import Image
    buf = _io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 30)).save(buf, "PNG")
    return buf.getvalue()


class TestProductsList:
    async def test_get_products(self, client, product):
        r = await client.get("/api/products")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    async def test_search_and_category_filter(self, client, product, category):
        r = await client.get("/api/products", params={"search": "acier", "category_id": category["id"]})
        assert r.status_code == 200
        assert [p["id"] for p in r.json()] == [product["id"]]

    async def test_search_with_like_wildcards(self, client, product, category):
        r = await client.get("/api/products", params={"search": "100%", "category_id": category["id"]})
        assert r.status_code == 200 and r.json() == []

    async def test_filter_price(self, client, product, category):
        r = await client.get("/api/products", params={"min_price": 1000, "max_price": 50000,
                                                      "category_id": category["id"]})
        assert r.status_code == 200 and len(r.json()) == 1
        r = await client.get("/api/products", params={"min_price": 9000, "category_id": category["id"]})
        assert r.json() == []

    async def test_unknown_sort_field_ignored(self, client, product):
        r = await client.get("/api/products", params={"sort_by": "password_hash"})
        assert r.status_code in (200, 400, 422)

    async def test_unapproved_product_hidden(self, client, make_product, supplier, category):
        await make_product(supplier, category, is_approved=False)
        r = await client.get("/api/products", params={"category_id": category["id"]})
        assert r.json() == []

    async def test_get_popular(self, client, product):
        assert (await client.get("/api/products/popular")).status_code == 200

    async def test_get_count(self, client, product, category):
        r = await client.get("/api/products/count", params={"category_id": category["id"]})
        assert r.status_code == 200
        assert r.json()["count"] == 1


class TestProductDetail:
    async def test_get_product(self, client, product):
        r = await client.get(f"/api/products/{product['id']}")
        assert r.status_code == 200
        assert r.json()["name"] == product["name"]

    async def test_get_product_404(self, client, db_ready):
        assert (await client.get(f"/api/products/{uuid.uuid4()}")).status_code == 404

    async def test_get_product_invalid_id(self, client, db_ready):
        assert (await client.get("/api/products/not-a-uuid")).status_code in (404, 422)


class TestProductCRUD:
    async def test_create_product(self, client, supplier, category):
        r = await client.post("/api/products", headers=supplier["headers"], data={
            "name": "Nouveau Produit", "description": "Test", "price": "5000", "unit": "pièce",
            "category_id": category["id"], "min_order_quantity": "1", "stock_quantity": "10"})
        assert r.status_code == 200, r.text
        assert r.json()["supplier_id"] == supplier["id"]

    async def test_create_product_with_image(self, client, supplier, category):
        r = await client.post("/api/products", headers=supplier["headers"],
                              data={"name": "Avec image", "price": "100", "category_id": category["id"]},
                              files=[("images", ("a.png", real_png(), "image/png"))])
        assert r.status_code == 200, r.text
        assert len(r.json()["images"]) == 1
        assert r.json()["images"][0].endswith("@1200.webp")  # photo réécrite au format standard

    async def test_create_product_tiny_image_rejected(self, client, supplier, category):
        r = await client.post("/api/products", headers=supplier["headers"],
                              data={"name": "Minuscule", "price": "100", "category_id": category["id"]},
                              files=[("images", ("a.png", real_png(120, 120), "image/png"))])
        assert r.status_code == 400

    async def test_video_without_poster_rejected(self, client, supplier, category):
        r = await client.post("/api/products", headers=supplier["headers"],
                              data={"name": "Vidéo", "price": "100", "category_id": category["id"],
                                    "videos": '[{"url": "https://x/v.mp4", "duration": 10}]'})
        assert r.status_code == 400

    async def test_video_upload_url_rules(self, client, supplier):
        bad = await client.post("/api/products/videos/upload-url", headers=supplier["headers"],
                                json={"filename": "v.avi", "size": 1000, "duration": 10})
        assert bad.status_code == 400
        long = await client.post("/api/products/videos/upload-url", headers=supplier["headers"],
                                 json={"filename": "v.mp4", "size": 1000, "duration": 300})
        assert long.status_code == 400

    async def test_create_product_fake_image_rejected(self, client, supplier, category):
        r = await client.post("/api/products", headers=supplier["headers"],
                              data={"name": "Faux", "price": "100", "category_id": category["id"]},
                              files=[("images", ("a.png", b"not an image", "image/png"))])
        assert r.status_code == 400

    async def test_create_product_buyer_forbidden(self, client, buyer, category):
        r = await client.post("/api/products", headers=buyer["headers"],
                              data={"name": "Fail", "price": "1000", "category_id": category["id"]})
        assert r.status_code == 403

    async def test_invalid_specifications_fallback(self, client, supplier, category):
        r = await client.post("/api/products", headers=supplier["headers"], data={
            "name": "Specs", "price": "1000", "category_id": category["id"], "specifications": "not-json{{{"})
        assert r.status_code == 200

    async def test_update_product(self, client, supplier, product):
        r = await client.put(f"/api/products/{product['id']}", headers=supplier["headers"], data={"price": "9000"})
        assert r.status_code == 200
        assert float(r.json()["price"]) == 9000

    async def test_delete_product(self, client, supplier, product):
        r = await client.delete(f"/api/products/{product['id']}", headers=supplier["headers"])
        assert r.status_code == 200
        async with get_sessionmaker()() as s:
            assert await s.get(Product, uuid.UUID(product["id"])) is None

    async def test_delete_product_forbidden(self, client, buyer, product):
        r = await client.delete(f"/api/products/{product['id']}", headers=buyer["headers"])
        assert r.status_code == 403

    async def test_other_supplier_cannot_delete(self, client, make_user, product):
        other = await make_user("supplier")
        r = await client.delete(f"/api/products/{product['id']}", headers=other["headers"])
        assert r.status_code in (403, 404)


class TestProductSheet:
    async def test_get_sheet_pdf(self, client, product):
        r = await client.get(f"/api/products/{product['id']}/sheet")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/pdf"


class TestProductReviews:
    async def test_get_reviews(self, client, product):
        r = await client.get(f"/api/products/{product['id']}/reviews")
        assert r.status_code == 200
        assert isinstance(r.json(), list)
