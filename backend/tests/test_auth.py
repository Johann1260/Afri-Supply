import uuid

from sqlalchemy import select

from db.models import User
from db.session import get_sessionmaker
from services.auth_service import create_refresh_token


def _email():
    return f"new-{uuid.uuid4().hex[:12]}@example.com"


class TestRegister:
    async def test_register_success(self, client, db_ready):
        email = _email()
        r = await client.post("/api/auth/register", json={
            "email": email, "password": "Test1234!", "full_name": "New User", "user_type": "buyer",
            "phone": f"+2376{uuid.uuid4().int % 10**8:08d}"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert "access_token" in data
        assert data["user"]["email"] == email
        assert data["user"]["account_status"] == "pending_email"
        async with get_sessionmaker()() as s:
            u = await s.scalar(select(User).where(User.email == email))
        assert u.anonymous_id.startswith("Partenaire-") and u.password_hash != "Test1234!"

    async def test_register_duplicate_case_insensitive(self, client, buyer):
        r = await client.post("/api/auth/register", json={
            "email": buyer["email"].upper(), "password": "Test1234!", "full_name": "Dup", "user_type": "buyer",
            "phone": f"+2376{uuid.uuid4().int % 10**8:08d}"})
        assert r.status_code == 400
        assert "déjà utilisé" in r.json()["detail"]

    async def test_register_invalid_email(self, client, db_ready):
        r = await client.post("/api/auth/register", json={
            "email": "not-an-email", "password": "Test1234!", "full_name": "Bad", "user_type": "buyer"})
        assert r.status_code == 422


class TestLogin:
    async def test_login_success(self, client, buyer):
        r = await client.post("/api/auth/login", json={"email": buyer["email"], "password": buyer["password"]})
        assert r.status_code == 200
        assert "access_token" in r.json()

    async def test_login_wrong_password(self, client, buyer):
        r = await client.post("/api/auth/login", json={"email": buyer["email"], "password": "Wrong1234!"})
        assert r.status_code == 401

    async def test_login_nonexistent(self, client, db_ready):
        r = await client.post("/api/auth/login", json={"email": _email(), "password": "Test1234!"})
        assert r.status_code == 401


class TestMe:
    async def test_get_me(self, client, buyer):
        r = await client.get("/api/auth/me", headers=buyer["headers"])
        assert r.status_code == 200
        assert r.json()["email"] == buyer["email"]
        assert "password_hash" not in r.json()

    async def test_get_me_no_token(self, client):
        r = await client.get("/api/auth/me")
        assert r.status_code in (401, 403)

    async def test_update_me(self, client, buyer):
        r = await client.put("/api/auth/me", headers=buyer["headers"], json={"full_name": "Updated Name"})
        assert r.status_code == 200
        assert r.json()["full_name"] == "Updated Name"


class TestPassword:
    async def test_change_password(self, client, buyer):
        r = await client.put("/api/auth/password", headers=buyer["headers"],
                             json={"current_password": buyer["password"], "new_password": "NewPass1234!"})
        assert r.status_code == 200
        r = await client.post("/api/auth/login", json={"email": buyer["email"], "password": "NewPass1234!"})
        assert r.status_code == 200

    async def test_change_password_wrong_current(self, client, buyer):
        r = await client.put("/api/auth/password", headers=buyer["headers"],
                             json={"current_password": "Wrong!", "new_password": "NewPass1234!"})
        assert r.status_code == 400

    async def test_change_password_too_short(self, client, buyer):
        r = await client.put("/api/auth/password", headers=buyer["headers"],
                             json={"current_password": buyer["password"], "new_password": "123"})
        assert r.status_code in (400, 422)


class TestRefreshAndLogout:
    async def test_refresh_with_refresh_token(self, client, buyer):
        r = await client.post("/api/auth/refresh", json={"refresh_token": create_refresh_token(buyer["id"])})
        assert r.status_code == 200, r.text
        assert "access_token" in r.json()

    async def test_refresh_rejects_access_token(self, client, buyer):
        access = buyer["headers"]["Authorization"].split()[1]
        r = await client.post("/api/auth/refresh", json={"refresh_token": access})
        assert r.status_code == 401

    async def test_refresh_token_not_in_query(self, client, buyer):
        r = await client.post("/api/auth/refresh", params={"refresh_token": create_refresh_token(buyer["id"])})
        assert r.status_code == 422

    async def test_logout_invalidates_token(self, client, buyer):
        r = await client.post("/api/auth/login", json={"email": buyer["email"], "password": buyer["password"]})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert (await client.post("/api/auth/logout", headers=h)).status_code == 200
        assert (await client.get("/api/auth/me", headers=h)).status_code == 401
