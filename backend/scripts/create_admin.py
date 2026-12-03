"""Crée le premier compte administrateur (superadmin) d'une base déployée.

Usage, depuis backend/ :  python -m scripts.create_admin

Tout est demandé au clavier : l'URL de la base (si DATABASE_URL n'est pas défini), l'e-mail,
le nom et le mot de passe. Les secrets ne sont ni affichés, ni passés en argument, ni écrits
nulle part. Refuse si l'e-mail existe déjà.
"""
import asyncio
import getpass
import os
import sys

# Avant tout import de l'appli : la configuration est lue une seule fois, à l'import.
if not os.environ.get("DATABASE_URL"):
    os.environ["DATABASE_URL"] = getpass.getpass("URL de la base (pooler Supabase, masquée) : ").strip()
os.environ.setdefault("JWT_SECRET", "non-utilise-par-ce-script-0123456789abcdef")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/0")

import uuid  # noqa: E402

from sqlalchemy import select  # noqa: E402

from db.models import User  # noqa: E402
from db.session import dispose_engine, get_sessionmaker  # noqa: E402
from services.auth_service import hash_password  # noqa: E402
from services.bypass_service import generate_anonymous_id  # noqa: E402


async def main() -> int:
    if not os.environ["DATABASE_URL"].startswith("postgresql+asyncpg://"):
        print("L'URL doit commencer par postgresql+asyncpg://")
        return 1
    email = input("E-mail de l'administrateur : ").strip().lower()
    name = input("Nom affiché : ").strip() or "Admin AfriSupply"
    password = getpass.getpass("Mot de passe (12 caractères minimum, masqué) : ")
    if len(password) < 12 or password != getpass.getpass("Confirmer le mot de passe : "):
        print("Mot de passe trop court, ou les deux saisies diffèrent.")
        return 1
    try:
        async with get_sessionmaker()() as session:
            if (await session.execute(select(User.id).where(User.email == email))).first():
                print("Un compte existe déjà avec cet e-mail.")
                return 1
            uid = uuid.uuid4()
            session.add(User(id=uid, email=email, password_hash=hash_password(password), full_name=name,
                             user_type="admin", admin_role="superadmin", account_status="active",
                             email_verified=True, anonymous_id=generate_anonymous_id(str(uid))))
            await session.commit()
        print(f"Administrateur créé : {email}")
        return 0
    finally:
        await dispose_engine()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
