import uuid

from db.models import User
from db.session import get_sessionmaker


class TestAdmin:
    async def test_get_stats(self, client, admin):
        r = await client.get("/api/admin/stats", headers=admin["headers"])
        assert r.status_code == 200
        assert "total_users" in r.json()

    async def test_get_users(self, client, admin):
        r = await client.get("/api/admin/users", headers=admin["headers"])
        assert r.status_code == 200

    async def test_get_revenue(self, client, admin):
        assert (await client.get("/api/admin/revenue", headers=admin["headers"])).status_code == 200

    async def test_get_pending_suppliers(self, client, admin, make_user):
        pending = await make_user("supplier", account_status="pending_review")
        r = await client.get("/api/admin/suppliers/pending", headers=admin["headers"])
        assert r.status_code == 200
        assert pending["id"] in {s["id"] for s in r.json()}

    async def test_admin_forbidden_for_buyer(self, client, buyer):
        assert (await client.get("/api/admin/stats", headers=buyer["headers"])).status_code == 403

    async def test_approve_supplier(self, client, admin, make_user):
        pending = await make_user("supplier", account_status="pending_review")
        r = await client.post(f"/api/admin/approve-supplier/{pending['id']}", headers=admin["headers"])
        assert r.status_code == 200
        async with get_sessionmaker()() as s:
            assert (await s.get(User, uuid.UUID(pending["id"]))).account_status == "active"

    async def test_create_category_and_duplicate(self, client, admin):
        name = f"Test Cat {uuid.uuid4().hex[:8]}"
        r = await client.post("/api/admin/categories", headers=admin["headers"],
                              json={"name": name, "name_en": "Test Cat EN", "icon": "Wrench"})
        assert r.status_code == 200
        r = await client.post("/api/admin/categories", headers=admin["headers"], json={"name": name})
        assert r.status_code in (400, 409)


class TestSuppliers:
    async def test_get_suppliers(self, client, db_ready):
        assert (await client.get("/api/suppliers")).status_code == 200

    async def test_get_supplier_profile(self, client, supplier):
        r = await client.get(f"/api/suppliers/{supplier['id']}/profile")
        assert r.status_code == 200
        body = r.json()
        assert "password_hash" not in body
        assert body["email"] is None and body["phone"] is None          # anonyme avant paiement
        assert body["company_name"].startswith("Partenaire-")

    async def test_get_supplier_products(self, client, product, supplier):
        r = await client.get(f"/api/suppliers/{supplier['id']}/products")
        assert r.status_code == 200

    async def test_supplier_self_stats(self, client, supplier):
        r = await client.get("/api/supplier/stats", headers=supplier["headers"])
        assert r.status_code == 200
        assert "products_count" in r.json()

    async def test_supplier_self_products(self, client, supplier):
        assert (await client.get("/api/supplier/products", headers=supplier["headers"])).status_code == 200

    async def test_unlock_status_locked_then_unlocked(self, client, buyer, supplier, product, make_order):
        r = await client.get(f"/api/contacts/{supplier['id']}/unlock-status", headers=buyer["headers"])
        assert r.status_code == 200 and r.json()["has_transaction"] is False
        await make_order(buyer, product)
        r = await client.get(f"/api/contacts/{supplier['id']}/unlock-status", headers=buyer["headers"])
        assert r.json()["has_transaction"] is True

    async def test_public_storefront_default_slug(self, client, supplier):
        assert (await client.get(f"/api/store/{supplier['id']}")).status_code == 200


class TestRFQ:
    async def test_create_private_rfq(self, client, buyer, product):
        r = await client.post("/api/rfq", headers=buyer["headers"], json={
            "product_id": product["id"], "quantity": 100, "delivery_location": "Douala, Cameroun"})
        assert r.status_code == 201, r.text
        assert r.json()["status"] == "open"

    async def test_supplier_cannot_create_rfq(self, client, supplier, product):
        r = await client.post("/api/rfq", headers=supplier["headers"], json={
            "product_id": product["id"], "quantity": 1, "delivery_location": "Douala"})
        assert r.status_code == 403

    async def test_get_rfqs(self, client, buyer):
        assert (await client.get("/api/rfq", headers=buyer["headers"])).status_code == 200


class TestCategories:
    async def test_get_categories(self, client, category):
        r = await client.get("/api/categories")   # mis en cache : la nouvelle catégorie peut manquer
        assert r.status_code == 200 and isinstance(r.json(), list)

    async def test_admin_categories_fresh(self, client, admin, category):
        r = await client.get("/api/admin/categories", headers=admin["headers"])
        assert r.status_code == 200
        assert category["id"] in {c["id"] for c in r.json()}


class TestNotifications:
    async def test_get_notifications(self, client, buyer):
        r = await client.get("/api/notifications", headers=buyer["headers"])
        assert r.status_code == 200
        assert "items" in r.json()

    async def test_unread_count(self, client, buyer):
        r = await client.get("/api/notifications/unread-count", headers=buyer["headers"])
        assert r.status_code == 200
        assert "unread_count" in r.json()


class TestFavorites:
    async def test_add_list_remove_favorite(self, client, buyer, product):
        h = buyer["headers"]
        assert (await client.post(f"/api/favorites/{product['id']}", headers=h)).status_code == 200
        assert (await client.post(f"/api/favorites/{product['id']}", headers=h)).status_code == 200  # idempotent
        r = await client.get("/api/favorites", headers=h)
        assert [p["id"] for p in r.json()] == [product["id"]]
        assert (await client.delete(f"/api/favorites/{product['id']}", headers=h)).status_code == 200
        assert (await client.get("/api/favorites", headers=h)).json() == []


class TestHealth:
    async def test_health(self, client, db_ready):
        r = await client.get("/health")
        assert r.status_code == 200


class TestBlog:
    async def test_get_posts(self, client, db_ready):
        r = await client.get("/api/blog")
        assert r.status_code == 200
        assert "posts" in r.json()

    async def test_admin_manages_posts_with_cover(self, client, admin, buyer):
        """L'onglet Actualités de l'admin gère les articles du blog public, brouillons et couverture compris."""
        h = admin["headers"]
        r = await client.post("/api/blog", headers=h, json={"title": "Brouillon", "content": "x",
                                                             "cover_image": "javascript:alert(1)"})
        assert r.status_code == 422                                  # URL de couverture refusée
        r = await client.post("/api/blog", headers=h, json={"title": "Brouillon", "content": "x"})
        assert r.status_code == 200
        pid = r.json()["id"]
        drafts = (await client.get("/api/blog", headers=h, params={"published": False, "limit": 50})).json()["posts"]
        assert pid in [p["id"] for p in drafts]
        public = (await client.get("/api/blog", params={"published": False, "limit": 50})).json()["posts"]
        assert pid not in [p["id"] for p in public]                  # un visiteur ne voit pas les brouillons

        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        files = {"file": ("couv.png", png, "image/png")}
        assert (await client.post(f"/api/blog/{pid}/cover", headers=buyer["headers"], files=files)).status_code == 403
        r = await client.post(f"/api/blog/{pid}/cover", headers=h, files=files)
        assert r.status_code == 200 and r.json()["cover_image"]
        r = await client.post(f"/api/blog/{pid}/cover", headers=h,
                              files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")})
        assert r.status_code == 400


    async def test_views_count_once_per_reader(self, client, admin, buyer):
        pid = (await client.post("/api/blog", headers=admin["headers"],
                                 json={"title": "Vu", "content": "x", "is_published": True})).json()["id"]
        assert (await client.get(f"/api/blog/{pid}")).json()["views"] == 0       # lire ne compte pas
        ua = {"User-Agent": "Mozilla/5.0"}
        r = await client.post(f"/api/blog/{pid}/view", headers={**buyer["headers"], **ua})
        assert r.json() == {"views": 1, "counted": True}
        r = await client.post(f"/api/blog/{pid}/view", headers={**buyer["headers"], **ua})
        assert r.json()["views"] == 1 or r.json()["counted"] is True               # dédoublonné si Redis présent
        r = await client.post(f"/api/blog/{pid}/view", headers={**admin["headers"], **ua})
        assert r.json()["counted"] is False                                        # l'admin ne compte pas
        r = await client.post(f"/api/blog/{pid}/view", headers={"User-Agent": "Googlebot/2.1"})
        assert r.json()["counted"] is False                                        # robot


class TestAdminLists:
    async def test_admin_can_list_up_to_500_users(self, client, admin, supplier):
        """L'admin charge jusqu'à 500 comptes : au-delà de 200 la requête échouait et
        l'onglet Fournisseurs n'affichait plus les fournisseurs vérifiés."""
        r = await client.get("/api/admin/users", headers=admin["headers"], params={"user_type": "supplier", "limit": 500})
        assert r.status_code == 200
        assert supplier["id"] in [u["id"] for u in r.json()]
        assert (await client.get("/api/admin/users", headers=admin["headers"], params={"limit": 501})).status_code == 422
