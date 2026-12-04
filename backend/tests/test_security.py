import uuid

from sqlalchemy import select

from db.models import Product, User
from db.session import get_sessionmaker
from services.bypass_service import detect_bypass, generate_anonymous_id


class TestBypassDetection:
    def test_phone_detected(self):
        assert detect_bypass("Mon numéro 691234567") is True

    def test_email_detected(self):
        assert detect_bypass("Contactez moi sur test@gmail.com") is True

    def test_whatsapp_detected(self):
        assert detect_bypass("Rejoignez-moi sur WhatsApp") is True

    def test_url_detected(self):
        assert detect_bypass("Voir https://example.com") is True

    def test_clean_message(self):
        assert detect_bypass("Je voudrais 500 tubes acier 40x40") is False

    def test_empty_message(self):
        assert detect_bypass("") is False
        assert detect_bypass(None) is False

    def test_anonymous_id_consistent(self):
        assert generate_anonymous_id("user-123") == generate_anonymous_id("user-123")
        assert generate_anonymous_id("user-123").startswith("Partenaire-")

    def test_anonymous_id_different_users(self):
        assert generate_anonymous_id("a") != generate_anonymous_id("b")


class TestBypassObfuscation:
    def test_at_dot_obfuscation(self):
        assert detect_bypass("contact me john (at) gmail (dot) com") is True

    def test_arobase_french(self):
        assert detect_bypass("écris moi: pierre arobase yahoo point fr") is True

    def test_accents_no_false_positive(self):
        assert detect_bypass("Je peux héberger 500 unités en stock") is False

    def test_whatsapp_variants(self):
        assert detect_bypass("ping me on whats app please") is True
        assert detect_bypass("envoie sur WeChat") is True


class TestAuthSecurity:
    async def test_garbage_token_rejected(self, client):
        r = await client.get("/api/auth/me", headers={"Authorization": "Bearer expired.token.here"})
        assert r.status_code in (401, 403)

    async def test_no_token_rejected(self, client):
        assert (await client.get("/api/auth/me")).status_code in (401, 403)

    async def test_unknown_user_token_rejected(self, client, db_ready):
        from services.auth_service import create_access_token
        r = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {create_access_token(str(uuid.uuid4()))}"})
        assert r.status_code in (401, 403)


class TestInputValidation:
    async def test_xss_in_name(self, client, buyer):
        r = await client.put("/api/auth/me", headers=buyer["headers"], json={"full_name": "<script>alert('xss')</script>"})
        assert r.status_code == 200
        assert "<script>" not in r.json()["full_name"]

    async def test_sql_like_search_is_inert(self, client, db_ready):
        r = await client.get("/api/products", params={"search": "'; drop table users; --"})
        assert r.status_code == 200


class TestPrivilegeEscalation:
    async def test_register_cannot_become_admin(self, client, db_ready):  # get_session est résolu avant le corps
        r = await client.post("/api/auth/register", json={
            "email": "evil@example.com", "password": "Test1234!", "full_name": "Evil", "user_type": "admin"})
        assert r.status_code == 422

    async def test_register_invalid_user_type(self, client, db_ready):  # get_session est résolu avant le corps
        r = await client.post("/api/auth/register", json={
            "email": "evil2@example.com", "password": "Test1234!", "full_name": "Evil", "user_type": "superuser"})
        assert r.status_code == 422

    async def test_register_short_password_rejected(self, client, db_ready):  # get_session est résolu avant le corps
        r = await client.post("/api/auth/register", json={
            "email": "short@example.com", "password": "abc", "full_name": "X", "user_type": "buyer"})
        assert r.status_code == 422

    async def test_update_me_cannot_change_role(self, client, buyer):
        await client.put("/api/auth/me", headers=buyer["headers"], json={"user_type": "admin", "account_status": "active"})
        async with get_sessionmaker()() as s:
            assert (await s.get(User, uuid.UUID(buyer["id"]))).user_type == "buyer"


class TestBlockedAccounts:
    async def test_pending_email_jwt_rejected(self, client, make_user):
        u = await make_user("buyer", account_status="pending_email", email_verified=False)
        assert (await client.get("/api/auth/me", headers=u["headers"])).status_code == 403

    async def test_deleted_account_jwt_rejected(self, client, make_user):
        u = await make_user("buyer", account_status="deleted")
        assert (await client.get("/api/auth/me", headers=u["headers"])).status_code == 403

    async def test_pending_review_supplier_product_stays_private(self, client, make_user, category, admin):
        """Un fournisseur en vérification prépare son catalogue, mais rien n'est public avant son approbation."""
        s = await make_user("supplier", account_status="pending_review")
        r = await client.post("/api/products", headers=s["headers"],
                              data={"name": "Tube", "price": "1000", "category_id": category["id"]})
        assert r.status_code == 200, r.text
        pid = r.json()["id"]
        assert (await client.get(f"/api/products/{pid}")).status_code == 404
        assert all(p["id"] != pid for p in (await client.get("/api/products")).json())
        r = await client.put(f"/api/admin/products/{pid}/approve", headers=admin["headers"])
        assert r.status_code == 409  # dossier fournisseur d'abord

    async def test_unverified_supplier_cannot_create_product(self, client, make_user, category):
        s = await make_user("supplier", account_status="rejected")
        r = await client.post("/api/products", headers=s["headers"],
                              data={"name": "Tube", "price": "1000", "category_id": category["id"]})
        assert r.status_code == 403


class TestSoftDeleteCascade:
    async def test_admin_delete_user_anonymizes(self, client, admin, supplier, product):
        r = await client.delete(f"/api/admin/users/{supplier['id']}", headers=admin["headers"])
        assert r.status_code == 200, r.text
        async with get_sessionmaker()() as s:
            u = await s.get(User, uuid.UUID(supplier["id"]))
            p = await s.get(Product, uuid.UUID(product["id"]))
        assert u.account_status == "deleted" and u.deleted_at is not None
        assert u.full_name == "[Compte supprimé]"
        assert u.email.endswith("@deleted.afrisupply.local")
        assert u.password_hash is None
        assert p.is_available is False and p.is_approved is False

    async def test_admin_cannot_delete_admin(self, client, admin, make_user):
        other = await make_user("admin", admin_role="support")
        r = await client.delete(f"/api/admin/users/{other['id']}", headers=admin["headers"])
        assert r.status_code == 400


class TestDocuments:
    PDF = b"%PDF-1.4\n%\xe2\xe3\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"

    async def test_kyc_documents_private(self, client, supplier, buyer, admin):
        r = await client.post(f"/api/auth/documents/{supplier['id']}", headers=supplier["headers"],
                              files=[("documents", ("rc.pdf", self.PDF, "application/pdf"))])
        assert r.status_code == 200, r.text
        async with get_sessionmaker()() as s:
            ref = (await s.get(User, uuid.UUID(supplier["id"]))).company_documents[0]
        assert ref.startswith(f"company-documents/{supplier['id']}/")
        assert (await client.get(f"/uploads/documents/{ref.rsplit('/', 1)[-1]}")).status_code == 404
        assert (await client.get(f"/api/admin/users/{supplier['id']}/documents/0", headers=buyer["headers"])).status_code == 403
        r = await client.get(f"/api/admin/users/{supplier['id']}/documents/0", headers=admin["headers"])
        assert r.status_code == 200
        r = await client.get(r.json()["url"], headers=admin["headers"])
        assert r.status_code == 200 and r.content == self.PDF

    async def test_upload_for_someone_else_forbidden(self, client, supplier, make_user):
        other = await make_user("supplier")
        r = await client.post(f"/api/auth/documents/{other['id']}", headers=supplier["headers"],
                              files=[("documents", ("rc.pdf", self.PDF, "application/pdf"))])
        assert r.status_code == 403


class TestCategoryCascade:
    async def test_delete_category_with_products_blocked(self, client, admin, category, product):
        r = await client.delete(f"/api/admin/categories/{category['id']}", headers=admin["headers"])
        assert r.status_code == 409

    async def test_delete_category_force_detaches(self, client, admin, category, product):
        r = await client.delete(f"/api/admin/categories/{category['id']}", params={"force": "true"}, headers=admin["headers"])
        assert r.status_code == 200
        async with get_sessionmaker()() as s:
            assert (await s.scalar(select(Product.category_id).where(Product.id == uuid.UUID(product["id"])))) is None
