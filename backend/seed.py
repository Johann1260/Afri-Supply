"""Données de démonstration (dev uniquement) : 3 catégories, 3 comptes, 6 produits.
Usage : `python seed.py` depuis backend/, après `alembic upgrade head`. Refusé en production.
Idempotent : relancer ne crée pas de doublons."""
from decimal import Decimal
import os, secrets, uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from db.models import Category, Product, User
from db.session import dispose_engine, get_sessionmaker
from services.auth_service import hash_password
from services.bypass_service import generate_anonymous_id

CATEGORIES = [
    {"name": "Construction Métallique", "name_en": "Metal Construction", "icon": "Wrench",
     "description": "Structures métalliques, charpentes, portails et équipements en acier"},
    {"name": "Construction BTP", "name_en": "Building & Construction", "icon": "HardHat",
     "description": "Matériaux de construction, ciment, équipements de chantier"},
    {"name": "Maintenance Industrielle", "name_en": "Industrial Maintenance", "icon": "Gear",
     "description": "Pièces détachées, outillage, équipements de maintenance"},
]


async def _upsert_user(session, email: str, password: str, **fields) -> tuple[uuid.UUID, bool]:
    """Crée le compte s'il n'existe pas. Renvoie (id, créé)."""
    new_id = uuid.uuid4()
    created = (await session.execute(pg_insert(User).values(
        id=new_id, email=email, password_hash=hash_password(password), account_status="active",
        email_verified=True, anonymous_id=generate_anonymous_id(str(new_id)), **fields,
    ).on_conflict_do_nothing(index_elements=[User.email]).returning(User.id))).scalar_one_or_none()
    if created:
        return created, True
    return (await session.execute(select(User.id).where(User.email == email))).scalar_one(), False


async def run_seed():
    # Mot de passe admin : SEED_ADMIN_PASSWORD si fourni, sinon aléatoire (affiché une seule fois).
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(16)
    async with get_sessionmaker()() as session:
        existing_products = (await session.execute(select(func.count()).select_from(Product))).scalar_one()
        if existing_products > 30:
            return {"message": "Database already seeded", "products": existing_products}

        # ====================== CATEGORIES ======================
        await session.execute(pg_insert(Category).values(CATEGORIES).on_conflict_do_nothing(index_elements=[Category.name]))
        by_name = dict((await session.execute(select(Category.name, Category.id).where(
            Category.name.in_([c["name"] for c in CATEGORIES])))).all())
        cat_ids = [by_name[c["name"]] for c in CATEGORIES]

        # ====================== UTILISATEURS ======================
        _, admin_created = await _upsert_user(session, "admin@afrisupply.com", admin_password,
            full_name="Admin AfriSupply", user_type="admin", admin_role="superadmin", phone="+237 690 000 001")
        supplier_id, _ = await _upsert_user(session, "supplier@afrisupply.com", "supplier123",
            full_name="Jean-Pierre Mbongo", company_name="Acier Plus SARL", phone="+237 690 000 000",
            country="Cameroun", city="Douala", user_type="supplier")
        await _upsert_user(session, "buyer@afrisupply.com", "buyer123",
            full_name="Marie Ndong", company_name="Constructions Gabon SA", phone="+241 66 000 000",
            country="Gabon", city="Libreville", user_type="buyer")

        # ====================== PRODUITS ======================
        products = [
            {
                "name": "Poutrelles IPE 200",
                "name_en": "IPE 200 Steel Beams",
                "description": "Poutrelles en acier IPE 200, longueur 12m, qualité S235JR. Idéal pour structures de bâtiments industriels.",
                "description_en": "IPE 200 steel beams, 12m length, S235JR quality. Ideal for industrial building structures.",
                "category_id": cat_ids[0],
                "supplier_id": supplier_id,
                "price": 125000.0,
                "min_order_quantity": 10,
                "unit": "pièce",
                "stock_quantity": 500,
                "specifications": {"longueur": "12m", "qualite": "S235JR", "poids": "26.2 kg/m"},
                "images": ["https://images.unsplash.com/photo-1504307651254-35680f356dfd?w=800"],
                "is_available": True,
                "is_approved": True,
                "rating": 4.5,
                "review_count": 12
            },
            {
                "name": "Ciment Portland CEM I 42.5",
                "name_en": "Portland Cement CEM I 42.5",
                "description": "Ciment Portland haute résistance, sac de 50kg. Conforme aux normes CEMAC.",
                "description_en": "High resistance Portland cement, 50kg bag. Compliant with CEMAC standards.",
                "category_id": cat_ids[1],
                "supplier_id": supplier_id,
                "price": 5500.0,
                "min_order_quantity": 100,
                "unit": "sac",
                "stock_quantity": 10000,
                "specifications": {"poids": "50kg", "classe": "42.5N", "norme": "EN 197-1"},
                "images": ["https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=800"],
                "is_available": True,
                "is_approved": True,
                "rating": 4.8,
                "review_count": 45
            },
            {
                "name": "Groupe Électrogène 100 KVA",
                "name_en": "100 KVA Generator Set",
                "description": "Groupe électrogène diesel 100 KVA, démarrage automatique, insonorisé.",
                "description_en": "100 KVA diesel generator set, automatic start, soundproof.",
                "category_id": cat_ids[2],
                "supplier_id": supplier_id,
                "price": 8500000.0,
                "min_order_quantity": 1,
                "unit": "unité",
                "stock_quantity": 15,
                "specifications": {"puissance": "100 KVA", "carburant": "Diesel", "autonomie": "8h"},
                "images": ["https://images.unsplash.com/photo-1621905252507-b35492cc74b4?w=800"],
                "is_available": True,
                "is_approved": True,
                "rating": 4.9,
                "review_count": 8
            },
            {
                "name": "Tôles Ondulées Galvanisées",
                "name_en": "Galvanized Corrugated Sheets",
                "description": "Tôles ondulées galvanisées, épaisseur 0.5mm, longueur 3m. Protection anticorrosion.",
                "description_en": "Galvanized corrugated sheets, 0.5mm thickness, 3m length. Anti-corrosion protection.",
                "category_id": cat_ids[0],
                "supplier_id": supplier_id,
                "price": 15000.0,
                "min_order_quantity": 50,
                "unit": "feuille",
                "stock_quantity": 2000,
                "specifications": {"epaisseur": "0.5mm", "longueur": "3m", "largeur": "0.9m"},
                "images": ["https://images.unsplash.com/photo-1558618666-fcd25c85cd64?w=800"],
                "is_available": True,
                "is_approved": True,
                "rating": 4.3,
                "review_count": 23
            },
            {
                "name": "Bétonnière 350L",
                "name_en": "350L Concrete Mixer",
                "description": "Bétonnière professionnelle 350 litres, moteur diesel, châssis renforcé.",
                "description_en": "Professional 350 liter concrete mixer, diesel engine, reinforced chassis.",
                "category_id": cat_ids[1],
                "supplier_id": supplier_id,
                "price": 1200000.0,
                "min_order_quantity": 1,
                "unit": "unité",
                "stock_quantity": 25,
                "specifications": {"capacite": "350L", "moteur": "Diesel 10HP", "poids": "280kg"},
                "images": ["https://images.unsplash.com/photo-1504307651254-35680f356dfd?w=800"],
                "is_available": True,
                "is_approved": True,
                "rating": 4.6,
                "review_count": 15
            },
            {
                "name": "Compresseur d'Air 500L",
                "name_en": "500L Air Compressor",
                "description": "Compresseur d'air industriel 500 litres, 10 bars, triphasé.",
                "description_en": "Industrial air compressor 500 liters, 10 bars, three-phase.",
                "category_id": cat_ids[2],
                "supplier_id": supplier_id,
                "price": 2800000.0,
                "min_order_quantity": 1,
                "unit": "unité",
                "stock_quantity": 10,
                "specifications": {"capacite": "500L", "pression": "10 bars", "debit": "800 L/min"},
                "images": ["https://images.unsplash.com/photo-1581092160562-40aa08e78837?w=800"],
                "is_available": True,
                "is_approved": True,
                "rating": 4.7,
                "review_count": 6
            }
        ]

        # Pas de doublon sur re-seed : un produit par (fournisseur, nom)
        names = set((await session.execute(select(Product.name).where(Product.supplier_id == supplier_id))).scalars())
        added = 0
        for p in products:
            if p["name"] in names:
                continue
            p["price"] = Decimal(str(p["price"]))
            p["rating"] = Decimal(str(p["rating"]))
            p["rating_sum"] = p["rating"] * p["review_count"]  # cohérent avec rating = somme / nombre
            session.add(Product(**p))
            added += 1
        await session.commit()

    if admin_created and not os.environ.get("SEED_ADMIN_PASSWORD"):
        print(f"[seed] Compte admin créé — mot de passe généré (à changer) : {admin_password}")
    print(f"✅ Seed terminé : {len(CATEGORIES)} catégories, {added} produit(s) ajouté(s), 3 utilisateurs.")
    return {"message": "Database seeded successfully", "categories": len(CATEGORIES), "products": added, "users": 3}


async def _main():
    try:
        await run_seed()
    finally:
        await dispose_engine()

if __name__ == "__main__":
    import asyncio
    from config import get_settings
    if get_settings().is_prod:
        raise SystemExit("Seed interdit en production")
    asyncio.run(_main())
