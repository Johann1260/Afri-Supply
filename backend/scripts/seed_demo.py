"""Données de démonstration pour une base locale (jamais en production).

    python -m scripts.seed_demo

Comptes créés (mot de passe commun : DEMO_PASSWORD ci-dessous) :
    demo.admin@example.com       administrateur
    demo.fournisseur@example.com fournisseur validé
    demo.acheteur@example.com    acheteur
Relancer le script ne crée pas de doublons.
"""
import asyncio
import uuid
from decimal import Decimal

from sqlalchemy import select

from config import get_settings
from db.models import Category, DeliveryRate, Product, User
from db.session import dispose_engine, get_sessionmaker
from services.auth_service import hash_password
from services.bypass_service import generate_anonymous_id
from scripts.seed_preprod import CATEGORY_PHOTOS, PHOTOS, _img

DEMO_PASSWORD = "Demo2026!local"
NS = uuid.UUID("6f1c2d6e-0000-4000-8000-00000000d3a0")

CATEGORIES = [
    ("BTP et matériaux", "Construction materials", "Ciment, fer, tôles, agrégats."),
    ("Agroalimentaire", "Food & agriculture", "Céréales, huiles, épices, produits transformés."),
    ("Emballages", "Packaging", "Sacs, cartons, bouteilles, films."),
    ("Équipement industriel", "Industrial equipment", "Moteurs, pompes, groupes électrogènes."),
    ("Textile", "Textile", "Tissus, pagnes, vêtements de travail."),
]

# Photos libres de droits (Unsplash), les mêmes que le catalogue de préproduction : aucune fiche sans image
CATEGORY_PHOTO_KEYS = ["btp", "agro", "emb", "maint", "textile"]
PRODUCT_PHOTO_KEYS = ["ciment", "fer", "tole", "riz", "huile", "poivre", "sacs", "cartons", "groupe", "pompe",
                      "pagne", "tenues"]

PRODUCTS = [
    # (catégorie, nom, description, prix FCFA, unité, MOQ, stock)
    (0, "Ciment CPJ 42.5", "Sac de 50 kg, livré sur palette de 40 sacs.", 5200, "sac", 40, 4000),
    (0, "Fer à béton HA 12", "Barre de 12 m, acier haute adhérence.", 4800, "barre", 50, 2500),
    (0, "Tôle bac alu 0,40 mm", "Longueur 3 m, coloris rouge brique ou gris.", 6500, "feuille", 20, 900),
    (1, "Riz parfumé 25 kg", "Brisure 5 %, récolte 2026.", 17500, "sac", 10, 1200),
    (1, "Huile de palme raffinée", "Bidon de 20 L, qualité alimentaire.", 21000, "bidon", 5, 600),
    (1, "Poivre blanc de Penja", "IGP, conditionné en sachets de 1 kg.", 14000, "kg", 5, 300),
    (2, "Sacs tissés PP 50 kg", "Polypropylène, impression 2 couleurs possible.", 150, "pièce", 1000, 50000),
    (2, "Cartons double cannelure", "Format 40 x 30 x 30 cm.", 450, "pièce", 500, 12000),
    (3, "Groupe électrogène 20 kVA", "Diesel, insonorisé, démarrage automatique.", 6800000, "unité", 1, 8),
    (3, "Pompe immergée 1,5 kW", "Débit 6 m³/h, inox.", 385000, "unité", 1, 25),
    (4, "Pagne wax 6 yards", "Coton 100 %, motifs au choix.", 9500, "pièce", 12, 800),
    (4, "Combinaison de travail", "Coton/polyester, bandes réfléchissantes.", 12500, "pièce", 20, 400),
]


def _id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(NS, f"{kind}:{key}")


async def _user(s, email, full_name, user_type, **kw):
    existing = await s.scalar(select(User.id).where(User.email == email))
    if existing:
        return existing
    uid = _id("user", email)
    s.add(User(id=uid, email=email, password_hash=hash_password(DEMO_PASSWORD), full_name=full_name,
               user_type=user_type, account_status="active", email_verified=True,
               anonymous_id=generate_anonymous_id(str(uid)), country="Cameroun", city="Douala", **kw))
    return uid


async def main():
    if get_settings().environment == "production":
        raise SystemExit("seed_demo refuse de tourner en production.")
    async with get_sessionmaker()() as s:
        await _user(s, "demo.admin@example.com", "Admin Démo", "admin", admin_role="superadmin")
        sup = await _user(s, "demo.fournisseur@example.com", "Paul Ndongo", "supplier",
                          company_name="Ndongo Matériaux SARL", phone="+237690000001")
        await _user(s, "demo.acheteur@example.com", "Aïcha Bello", "buyer", company_name="Bello Construction")

        cat_ids = []
        for name, name_en, desc in CATEGORIES:
            existing = await s.scalar(select(Category).where(Category.name == name))
            image = _img(CATEGORY_PHOTOS[CATEGORY_PHOTO_KEYS[len(cat_ids)]])
            if existing:
                existing.image_url = existing.image_url or image
                cat_ids.append(existing.id)
                continue
            cid = _id("category", name)
            s.add(Category(id=cid, name=name, name_en=name_en, description=desc, image_url=image))
            cat_ids.append(cid)

        for (cat, name, desc, price, unit, moq, stock), key in zip(PRODUCTS, PRODUCT_PHOTO_KEYS):
            pid = _id("product", name)
            images = [_img(x) for x in PHOTOS[key]]
            existing = await s.get(Product, pid)
            if existing:
                if not existing.images:
                    existing.images = images
                continue
            s.add(Product(id=pid, supplier_id=sup, category_id=cat_ids[cat], name=name, description=desc,
                          price=Decimal(price), unit=unit, min_order_quantity=moq, stock_quantity=stock,
                          images=images, is_approved=True, is_available=True))

        # Tarifs de livraison du fournisseur démo : connus de l'acheteur avant le paiement
        for city, fee, days in (("Douala", 5000, 1), ("Yaoundé", 15000, 3), ("*", 30000, 7)):
            if not await s.get(DeliveryRate, (sup, city)):
                s.add(DeliveryRate(supplier_id=sup, city=city, fee=Decimal(fee), lead_days=days))
        await s.commit()
    await dispose_engine()
    print(f"OK : 3 comptes, {len(CATEGORIES)} catégories, {len(PRODUCTS)} produits.")


if __name__ == "__main__":
    asyncio.run(main())
