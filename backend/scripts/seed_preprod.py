"""Jeu de données d'exemple pour la préproduction : fournisseurs, acheteurs, catalogue illustré,
promotions, commandes terminées avec avis, appels d'offres ouverts avec devis, articles de blog.

Le script n'écrit pas en base : il produit un fichier SQL idempotent (relancer ne crée pas de
doublons) à exécuter sur la base de préproduction (éditeur SQL Supabase, psql…).

    PREPROD_DEMO_PASSWORD='…' python -m scripts.seed_preprod > seed_preprod.sql

Le mot de passe commun des comptes n'est jamais écrit dans le dépôt : il vient de
PREPROD_DEMO_PASSWORD et seul son empreinte bcrypt figure dans le SQL.

Toutes les entreprises et personnes sont fictives ; les adresses sont en @example.com.
Photos : Unsplash, filtre « licence gratuite » (Unsplash License : usage commercial libre,
sans attribution obligatoire). Identifiants des photos dans PHOTOS ci-dessous.
"""
import json
import os
import sys
import uuid
from decimal import Decimal

from passlib.context import CryptContext

NS = uuid.UUID("0b6e3c52-7a1d-4c55-9a0e-5eed0f2026c1")
_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _id(kind: str, key: str) -> str:
    return str(uuid.uuid5(NS, f"{kind}:{key}"))


def _uid(account: dict) -> str:
    """Identifiant d'un compte de démo : tiré de son adresse d'origine (« id_email ») s'il a changé de nom."""
    return _id("user", account.get("id_email", account["email"]))


def _img(photo_id: str) -> str:
    return f"https://images.unsplash.com/photo-{photo_id}?auto=format&fit=crop&w=1200&q=80"


def q(v) -> str:
    """Littéral SQL."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float, Decimal)):
        return str(v)
    if isinstance(v, (dict, list)) and not (isinstance(v, list) and v and isinstance(v[0], str)):
        return "'" + json.dumps(v, ensure_ascii=False).replace("'", "''") + "'::jsonb"
    if isinstance(v, list):
        return "array[" + ",".join(q(x) for x in v) + "]::text[]"
    return "'" + str(v).replace("'", "''") + "'"


# ── Catégories (les trois premières existent déjà en préproduction) ─────────────────────────
CATEGORIES = {
    "btp": ("Construction BTP", "Building & Construction", "HardHat",
            "Ciment, blocs, sable, peinture, plomberie."),
    "metal": ("Construction Métallique", "Metal Construction", "Wrench",
              "Fer à béton, tôles, tubes et profilés."),
    "maint": ("Maintenance Industrielle", "Industrial Maintenance", "Gear",
              "Pièces, contrats d'entretien, équipements de sécurité."),
    "energie": ("Énergie et équipements", "Energy & equipment", "Lightning",
                "Groupes électrogènes, pompes, solaire."),
    "epi": ("Sécurité et EPI", "Safety & PPE", "ShieldCheck",
            "Casques, chaussures, harnais, gants et tenues de chantier."),
    "soudure": ("Soudure et outillage", "Welding & tools", "Hammer",
                "Postes à souder, électrodes, disques, meuleuses et outillage d'atelier."),
    "levage": ("Levage et manutention", "Lifting & handling", "Truck",
               "Palans, élingues, transpalettes et échafaudages."),
    "elec": ("Électricité industrielle", "Industrial electrical", "Plug",
             "Câbles, armoires électriques et moteurs."),
}

# Description anglaise de chaque catégorie (site bilingue)
CATEGORY_DESC_EN = {
    "btp": "Cement, blocks, sand, paint, plumbing.", "metal": "Rebar, sheets, tubes and sections.",
    "maint": "Parts, lubricants, maintenance contracts.", "energie": "Generators, pumps, solar.",
    "epi": "Helmets, safety boots, harnesses, gloves and site workwear.",
    "soudure": "Welders, electrodes, cutting discs, grinders and workshop tools.",
    "levage": "Hoists, slings, pallet trucks and scaffolding.",
    "elec": "Cables, electrical cabinets and motors.",
}

# Photo de couverture de chaque catégorie (accueil, page Catégories), distincte des photos produits
CATEGORY_PHOTOS = {
    "btp": "1668609268461-4f6a15269ff1",       # ouvrier sur un tas de briques
    "metal": "1781157076377-3c17f8c365ee",     # charpente en acier
    "maint": "1759692071969-c32285cffc40",     # réparation d'engrenages industriels
    "energie": "1768839722298-0491a671634d",   # rangées de panneaux solaires
    "epi": "1776397280297-7654582c7fe1",       # ouvriers équipés sur un échafaudage
    "soudure": "1683470156390-703e9313dab6",   # soudeur à l'atelier
    "levage": "1741076421985-721b7cf7d9dd",    # grue levant un panneau
    "elec": "1635335874521-7987db781153",      # câblage d'un tableau électrique
}

# ── Comptes (fictifs) ───────────────────────────────────────────────────────────────────────
ADMIN = ("preprod.admin@example.com", "Administrateur Préprod")

SUPPLIERS = {
    "ndjock": dict(email="ndjock.materiaux@example.com", full_name="Serge Ndjock",
                   company_name="Ndjock Matériaux SARL", city="Douala", phone="+237690100001",
                   nui="M0421 5500 1234A", rc_number="RC/DLA/2019/B/1201", families=["btp"]),
    "ndoumbe": dict(email="aciers.ndoumbe@example.com", full_name="Clarisse Ndoumbè",
                    company_name="Aciers Ndoumbè & Fils", city="Douala", phone="+237690100002",
                    nui="M0615 7700 4321B", rc_number="RC/DLA/2016/B/0877", families=["metal", "btp"]),
    "energieplus": dict(email="energie.plus@example.com", full_name="Alain Fouda",
                        company_name="Énergie Plus Services", city="Yaoundé", phone="+237690100006",
                        nui="M0519 6600 2468F", rc_number="RC/YAO/2019/B/1555",
                        families=["energie", "maint"]),
    "protecpro": dict(id_email="wax.pro@example.com", email="protecpro.securite@example.com",
                      full_name="Mireille Kamga", company_name="ProtecPro Sécurité", city="Douala",
                      phone="+237690100007", nui="M0822 1100 1357G", rc_number="RC/DLA/2022/B/0098",
                      families=["epi"]),
    "soudure": dict(email="soudure.outils-wouri@example.com", full_name="Blaise Tchokouani",
                    company_name="Soudure & Outils du Wouri", city="Douala", phone="+237690100008",
                    nui="M0123 8800 2468H", rc_number="RC/DLA/2021/B/1774", families=["soudure", "metal"]),
    "levage": dict(email="levage.pro@example.com", full_name="Daniel Mbappè",
                   company_name="Levage Pro Cameroun", city="Douala", phone="+237690100009",
                   nui="M0224 9900 1122J", rc_number="RC/DLA/2018/B/0963", families=["levage", "btp"]),
    "electro": dict(email="electro.bonaberi@example.com", full_name="Carine Ebongue",
                    company_name="Électro-Industrie Bonabéri", city="Douala", phone="+237690100010",
                    nui="M0325 7700 3344K", rc_number="RC/DLA/2020/B/2051", families=["elec", "maint"]),
}

BUYERS = {
    "batisseurs": dict(email="achats.batisseurs@example.com", full_name="Hervé Onana",
                       company_name="Les Bâtisseurs du Wouri", city="Douala", phone="+237690200001"),
    "cimenterie": dict(id_email="economat.hotel-sanaga@example.com",
                       email="maintenance.cimenterie-littoral@example.com", full_name="Brigitte Ngo Mbock",
                       company_name="Cimenterie du Littoral (fictif)", city="Douala", phone="+237690200002"),
    "chaudronnerie": dict(id_email="appro.cacao-transfo@example.com",
                          email="achats.chaudronnerie-bonaberi@example.com", full_name="Paul Essomba",
                          company_name="Chaudronnerie de Bonabéri (fictif)", city="Douala", phone="+237690200003"),
    "mines": dict(email="logistique.mines-est@example.com", full_name="Ibrahim Moussa",
                  company_name="Carrières de l'Est", city="Bertoua", phone="+237690200004"),
}

# Grilles de livraison : (ville, frais, délai en jours) ; « * » = reste du pays
DELIVERY = {
    "ndjock": [("Douala", 5000, 1), ("Yaoundé", 20000, 3), ("Kribi", 25000, 3), ("*", 45000, 7)],
    "ndoumbe": [("Douala", 8000, 1), ("Yaoundé", 25000, 3), ("Bafoussam", 30000, 4), ("*", 50000, 8)],
    "energieplus": [("Yaoundé", 10000, 1), ("Douala", 25000, 3), ("Bertoua", 40000, 5), ("*", 60000, 8)],
    "protecpro": [("Douala", 3000, 1), ("*", 15000, 5)],
    "soudure": [("Douala", 4000, 1), ("*", 20000, 5)],
    "levage": [("Douala", 15000, 1), ("*", 60000, 7)],
    "electro": [("Douala", 6000, 1), ("*", 30000, 6)],
}

# ── Photos Unsplash (licence gratuite) ─────────────────────────────────────────────────────
PHOTOS = {
    "ciment": ["1773394089934-3e29f2a3d6a9", "1793371930890-b1c6263844e5"],
    "blocs": ["1565626424178-c699f6601afd", "1641375863453-238c8b00b867"],
    "sable": ["1730627283177-f43b83c3850c", "1786269691602-519fdaa112ea"],
    "peinture": ["1643822308521-1da534425d82", "1456086272160-b28b0645b729"],
    "pvc": ["1545193329-4a052e14eb8f", "1729169927271-7826d8aae360"],
    "fer": ["1763771420746-c75fefab51b5", "1794329117174-df5c5ab9beec", "1768677903496-becc4be07258"],
    "tole": ["1779941373840-a93f6e0d5db0", "1673645652800-1abf606a2772"],
    "tubes": ["1649706286480-1c6f3f3c1fb1", "1779718811629-92d973f0badb"],
    "riz": ["1644377949116-c4a6b529241c", "1645331465778-eb409d112198"],
    "mais": ["1651667343153-6dc318e27e41", "1758985811930-cac1f2114030"],
    "cacao": ["1493925410384-84f842e616fb", "1573710661345-610f790e1218", "1781453641222-5eefaed81436"],
    "cafe": ["1524350876685-274059332603", "1562051036-e0eea191d42f"],
    "poivre": ["1649952052743-5e8f37c348c5", "1506085621370-98b475435879"],
    "huile": ["1474979266404-7eaacbcd87c5", "1781453640085-fe0eba7e03b6"],
    "sacs": ["1523293915678-d126868e96f1", "1745680636997-dca47973113d"],
    "cartons": ["1624137527136-66e631bdaa0e", "1769355104335-acef3aa4c9b6"],
    "bouteilles": ["1571727153934-b9e0059b7ab2", "1536939459926-301728717817"],
    "palettes": ["1573209680076-bd7ec7007616", "1778830355021-7ce744ea3755"],
    "groupe": ["1783753445514-b09b4017aae3", "1780445392484-38a4852a1fd8"],
    "pompe": ["1700318092011-6e4666e94ab5", "1534641614095-6222aed9bdd6"],
    "solaire": ["1509391366360-2e959784a276", "1508514177221-188b1cf16e9d"],
    "entretien": ["1653878729171-efea1af9e7a8", "1636867900334-025210ac78a0"],
    "pagne": ["1552710307-537199cd41c0", "1578509566163-068acd11b8e7", "1768212566108-4ce4f329e4d2"],
    "casques": ["1552879890-3a06dd3a06c2", "1781157080615-ffde66c035a5"],
    "tenues": ["1662309376159-b95fb193d96b", "1622612023350-b15f063eabe6"],
    "port": ["1590497008432-598f04441de8", "1605732562742-3023a888e56e"],
    "chantier": ["1512207736890-6ffed8a84e8d"],
    "cacaoyer": ["1781453642358-e6f8a279724e"],
    "roulements": ["1776671236324-d9b94d727f25", "1643933871541-090062935680"],
    "vannes": ["1620203853151-496c7228306c", "1670689334896-8fa8291daa27"],
    "atelier": ["1649777689164-c4ad5dd3a83c", "1660446695706-ba4478934091"],
    "ipe": ["1745162391671-244e8d3ccd5f", "1724814884431-5f931c9620ae"],
    "caisses": ["1771904866827-8850e545f415", "1766040923580-16ad32fae8b4"],
    "caisses-bois": ["1776191707298-6e5b42b51940", "1777793919351-0fef3f41f7af"],
    "confection": ["1790943780822-9918073fe9f1", "1784123476705-f92b827da974"],
    "structure-pv": ["1745162451436-2593789f3c94", "1776918570438-886f538edd93"],
    "epices": ["1778079247396-9c0e01c83c8b", "1795818106507-18129b404e02"],
    "poste-mma": ["1780702675585-d3ebba738381", "1764245546004-e6b743242a80"],
    "electrodes": ["1504328345606-18bbc8c9d7d1", "1526634140919-468dc3ae3870"],
    "disques": ["1564182998523-6923112e7d6b", "1564182842519-8a3b2af3e228"],
    "meuleuse": ["1739206509849-016cb3112196", "1674117068691-034b4bf87bc2"],
    "masque-soudeur": ["1507497806295-753c4108560c", "1466779561253-0a08336ba2ab"],
    "palan": ["1477168561719-12b71b09935b", "1728245286489-2c9958a6fc3c"],
    "elingue": ["1718738002405-b149aac720bf", "1697983246506-562b0d9c6768"],
    "transpalette": ["1791421870389-d9fa98e7e1fc", "1783547113304-7c4b4c0b41a4"],
    "echafaudage": ["1765706845871-951abd038627", "1713593930871-e21d7f9ef4a1"],
    "cable": ["1758965364875-e090e5423d2d", "1775714351784-51e93e4c12a7"],
    "armoire": ["1780034766312-73825064806c", "1544724569-5f546fd6f2b5"],
    "moteur": ["1778226818989-0afea75bf9e7", "1563456020111-f02d832ae94c"],
    "corniere": ["1763926062529-1edf8664c366", "1702388247780-fedec1db0b5d"],
    "upn": ["1763926025477-423847028860", "1702388247780-fedec1db0b5d"],
    "tole-plane": ["1739105329094-70e964758e05", "1697698532634-ea59b636ccea"],
    "boulons": ["1564226591723-659ff3852b2a", "1613945831677-383c19ad7721"],
    "graisse": ["1524514587686-e2909d726e9b", "1783305002162-a42bebceb2ec"],
    "huile-hydro": ["1558617867-659c667b6809", "1777304610456-e9d6206b19a2"],
    "courroies": ["1568833124796-dbb1a543880b", "1681815231883-8a68a0af6466"],
    "chaussures": ["1613325267798-05214c4d65f1", "1620216532950-ed4a4bda6ef1"],
    "harnais": ["1674558346850-7cbd4025ecff", "1674558346964-e7196a409880"],
    "gants": ["1673294861057-4584f92b91d2", "1634852836003-c0aa5b67d243"],
}

# ── Produits ────────────────────────────────────────────────────────────────────────────────
# key: (fournisseur, catégorie, nom, nom EN, description, prix, unité, MOQ, stock, délai j,
#       photos, paliers [(qté, prix)], normes, promo (prix, jours restants) ou None, caractéristiques)
PRODUCTS = {
    "ciment-cpj": ("ndjock", "btp", "Ciment CPJ 42.5 R — sac 50 kg", "Cement CPJ 42.5 R — 50 kg bag",
                   "Ciment portland composé pour béton armé, dalles et fondations. Livré sur palette de 40 sacs, "
                   "stocké à l'abri de l'humidité.", 5250, "sac", 40, 6000, 1, "ciment",
                   [(200, 5100), (800, 4950)], "NC 234:2009 ; EN 197-1", (4950, 12),
                   {"Classe": "42.5 R", "Poids": "50 kg", "Conditionnement": "Palette de 40 sacs"}),
    "ciment-cpa": ("ndjock", "btp", "Ciment CEM I 52.5 — sac 50 kg", "Cement CEM I 52.5 — 50 kg bag",
                   "Ciment haute résistance pour ouvrages d'art et préfabrication.", 6400, "sac", 40, 2500, 2,
                   "ciment", [(400, 6200)], "EN 197-1", None,
                   {"Classe": "52.5 N", "Poids": "50 kg"}),
    "parpaing-15": ("ndjock", "btp", "Parpaing creux 15 x 20 x 40", "Hollow concrete block 15 x 20 x 40",
                    "Bloc vibro-compressé, dosage 250 kg/m³, séché 21 jours.", 390, "bloc", 500, 40000, 2, "blocs",
                    [(2000, 370), (5000, 350)], "NC 115", None,
                    {"Dimensions": "15 x 20 x 40 cm", "Résistance": "≥ 4 MPa"}),
    "sable": ("ndjock", "btp", "Sable de rivière lavé — big bag 1 m³", "Washed river sand — 1 m³ bulk bag",
              "Sable 0/4 lavé du Wouri, idéal pour maçonnerie et enduits.", 18000, "big bag", 5, 600, 1, "sable",
              [(20, 16500)], None, None, {"Granulométrie": "0/4", "Volume": "1 m³"}),
    "peinture": ("ndjock", "btp", "Peinture acrylique façade — seau 25 kg", "Acrylic facade paint — 25 kg bucket",
                 "Peinture mate lessivable, anti-moisissure, teintes sur demande.", 32000, "seau", 4, 350, 3,
                 "peinture", [(20, 29500)], None, (27500, 9), {"Rendement": "6 à 8 m²/kg", "Finition": "Mate"}),
    "pvc-110": ("ndjock", "btp", "Tube PVC évacuation Ø 110 — 4 m", "PVC drainage pipe Ø 110 — 4 m",
                "Tube rigide pour eaux usées et pluviales, emboîtement à coller.", 7800, "tube", 10, 1200, 2, "pvc",
                [(50, 7300)], "NF EN 1329", None, {"Diamètre": "110 mm", "Longueur": "4 m"}),
    "fer-ha10": ("ndoumbe", "metal", "Fer à béton HA 10 — barre 12 m", "Rebar HA 10 — 12 m bar",
                 "Acier haute adhérence FeE500, botte de 100 barres, certificat d'usine fourni.", 3900, "barre", 50,
                 8000, 2, "fer", [(300, 3750), (1000, 3600)], "NF A 35-080 ; FeE500", (3650, 15),
                 {"Diamètre": "10 mm", "Longueur": "12 m", "Nuance": "FeE500"}),
    "fer-ha12": ("ndoumbe", "metal", "Fer à béton HA 12 — barre 12 m", "Rebar HA 12 — 12 m bar",
                 "Acier haute adhérence FeE500 pour poteaux et poutres.", 5600, "barre", 50, 6500, 2, "fer",
                 [(300, 5400), (1000, 5200)], "NF A 35-080 ; FeE500", None,
                 {"Diamètre": "12 mm", "Longueur": "12 m"}),
    "tole-bac": ("ndoumbe", "metal", "Tôle bac aluzinc 0,40 mm — 3 m", "Aluzinc roofing sheet 0.40 mm — 3 m",
                 "Tôle nervurée prélaquée, rouge brique, gris anthracite ou bleu. Découpe sur mesure.", 7200,
                 "feuille", 20, 3000, 3, "tole", [(100, 6900), (400, 6600)], "EN 10346", (6500, 20),
                 {"Épaisseur": "0,40 mm", "Longueur": "3 m", "Largeur utile": "1 m"}),
    "tube-carre": ("ndoumbe", "metal", "Tube carré acier 40 x 40 x 2 — 6 m", "Square steel tube 40 x 40 x 2 — 6 m",
                   "Tube soudé noir pour charpente légère, portails et menuiserie métallique.", 9800, "tube", 10,
                   1500, 2, "tubes", [(60, 9300)], "EN 10219", None,
                   {"Section": "40 x 40 mm", "Épaisseur": "2 mm", "Longueur": "6 m"}),
    "groupe-20": ("energieplus", "energie", "Groupe électrogène diesel 20 kVA insonorisé",
                  "20 kVA soundproof diesel generator",
                  "Démarrage automatique (ATS), réservoir 60 L, garantie 12 mois, mise en service incluse à Yaoundé.",
                  6900000, "unité", 1, 6, 10, "groupe", [], "ISO 8528", (6450000, 18),
                  {"Puissance": "20 kVA", "Carburant": "Diesel", "Niveau sonore": "68 dB à 7 m"}),
    "groupe-60": ("energieplus", "energie", "Groupe électrogène diesel 60 kVA", "60 kVA diesel generator",
                  "Pour PME et chantiers, capot insonorisé, tableau de commande numérique.", 14800000, "unité", 1,
                  3, 21, "groupe", [], "ISO 8528", None, {"Puissance": "60 kVA"}),
    "pompe": ("energieplus", "energie", "Motopompe thermique 3\" — 60 m³/h", "3\" petrol water pump — 60 m³/h",
              "Pour assèchement de fouilles et irrigation, moteur 6,5 ch.", 285000, "unité", 1, 25, 3, "pompe",
              [(5, 270000)], None, None, {"Débit": "60 m³/h", "Raccord": "3 pouces"}),
    "solaire": ("energieplus", "energie", "Panneau solaire monocristallin 450 W", "450 W monocrystalline solar panel",
                "Rendement 21 %, cadre aluminium, garantie de production 25 ans.", 98000, "panneau", 4, 240, 5,
                "solaire", [(20, 93000), (60, 89000)], "IEC 61215 ; IEC 61730", None,
                {"Puissance": "450 Wc", "Rendement": "21 %"}),
    "entretien": ("energieplus", "maint", "Contrat d'entretien groupe électrogène — 12 mois",
                  "12-month generator maintenance contract",
                  "4 visites préventives, vidanges et filtres inclus, intervention sous 24 h à Yaoundé et Douala.",
                  420000, "contrat", 1, 50, 7, "entretien", [], None, None,
                  {"Visites": "4 par an", "Délai d'intervention": "24 h"}),
    "casques": ("protecpro", "epi", "Casque de chantier ABS avec jugulaire", "ABS safety helmet with chin strap",
                "Harnais 6 points réglable, coloris jaune, blanc ou bleu, marquage logo possible.", 3500, "pièce",
                20, 2000, 3, "casques", [(100, 3200), (500, 2900)], "EN 397", None, {"Matière": "ABS"}),
    "tenues": ("protecpro", "epi", "Combinaison de travail haute visibilité", "High-visibility work coverall",
               "Polycoton 260 g/m², bandes rétroréfléchissantes, tailles S à 3XL.", 14500, "pièce", 10, 800, 5,
               "tenues", [(50, 13500), (200, 12800)], "EN ISO 20471", None, {"Grammage": "260 g/m²"}),
    "roulements": ("energieplus", "maint", "Roulements à billes 6205-2RS — lot de 10", "6205-2RS ball bearings — pack of 10",
                   "Roulements étanches pour moteurs électriques, pompes et convoyeurs. Graissés à vie.", 38000, "lot", 1,
                   400, 2, "roulements", [(10, 35500), (40, 33000)], "ISO 15", (34000, 9),
                   {"Référence": "6205-2RS", "Alésage": "25 mm", "Diamètre ext.": "52 mm"}),
    "vannes": ("energieplus", "maint", "Vanne à boisseau sphérique inox DN50", "DN50 stainless steel ball valve",
               "Passage intégral, raccords à brides PN16, pour eau, air et hydrocarbures légers.", 96000, "pièce", 2, 120, 4,
               "vannes", [(10, 90000)], "EN 13709 ; PN16", None,
               {"Diamètre": "DN50", "Matière": "Inox 316", "Pression": "16 bar"}),
    "maintenance-machines": ("energieplus", "maint", "Visite de maintenance préventive — ligne de production",
                             "Preventive maintenance visit — production line",
                             "Diagnostic vibratoire, graissage, contrôle des courroies et rapport écrit sous 48 h. "
                             "Intervention à Yaoundé, Douala et Edéa.", 250000, "visite", 1, 40, 5, "atelier", [], None, None,
                             {"Durée": "1 journée, 2 techniciens", "Livrable": "Rapport et plan d'action"}),
    "ipe-200": ("ndoumbe", "metal", "Poutrelle acier IPE 200 — 12 m", "IPE 200 steel beam — 12 m",
                "Profilé laminé S235 pour charpentes, mezzanines et hangars. Découpe à la demande.", 312000, "barre",
                2, 90, 4, "ipe", [(10, 298000), (30, 289000)], "EN 10025 ; S235JR", None,
                {"Hauteur": "200 mm", "Longueur": "12 m", "Poids": "22,4 kg/m"}),
    "structure-pv": ("energieplus", "energie", "Structure de montage solaire toiture — 10 panneaux",
                     "Roof solar mounting kit — 10 panels",
                     "Rails aluminium, crochets inox et visserie pour tôle bac ou tuile.", 265000, "kit", 1, 60, 5,
                     "structure-pv", [(5, 249000)], "EN 1991 (charges de vent)", None,
                     {"Panneaux": "10", "Matière": "Aluminium et inox"}),
    # ── Soudure et outillage ──
    "poste-mma": ("soudure", "soudure", "Poste à souder inverter MMA 250 A", "MMA 250 A inverter welder",
                  "Poste onduleur pour électrodes enrobées jusqu'à Ø 5 mm, Hot Start et Arc Force, livré avec câbles, "
                  "pince porte-électrode et pince de masse.", 185000, "pièce", 1, 40, 2, "poste-mma",
                  [(5, 176000)], "EN 60974-1", None,
                  {"Courant": "20 à 250 A", "Alimentation": "230 V monophasé", "Électrodes": "Ø 1,6 à 5 mm"}),
    "electrodes": ("soudure", "soudure", "Électrodes rutile E6013 Ø 2,5 mm — boîte 5 kg",
                   "E6013 rutile electrodes Ø 2.5 mm — 5 kg box",
                   "Électrodes tous usages pour aciers de construction, amorçage facile, laitier autodétachant.",
                   9500, "boîte", 10, 900, 1, "electrodes", [(50, 9000), (200, 8600)], "AWS A5.1 E6013",
                   (8900, 10), {"Diamètre": "2,5 mm", "Longueur": "350 mm", "Poids": "5 kg"}),
    "disques": ("soudure", "soudure", "Disques à tronçonner métal 230 mm — lot de 25",
                "230 mm metal cutting discs — pack of 25",
                "Disques plats 230 x 2 x 22,2 pour acier et inox, coupe rapide et sans bavure.", 17500, "lot", 4,
                500, 1, "disques", [(20, 16500)], "EN 12413", None,
                {"Diamètre": "230 mm", "Épaisseur": "2 mm", "Alésage": "22,2 mm"}),
    "meuleuse": ("soudure", "soudure", "Meuleuse d'angle 230 mm — 2 400 W", "230 mm angle grinder — 2,400 W",
                 "Démarrage progressif, poignée anti-vibrations, protection de disque réglable sans outil.", 68000,
                 "pièce", 1, 60, 2, "meuleuse", [(5, 64500)], "EN 62841", None,
                 {"Puissance": "2 400 W", "Disque": "230 mm", "Vitesse": "6 600 tr/min"}),
    "masque-soudeur": ("soudure", "soudure", "Masque de soudeur à cristaux auto-obscurcissants",
                       "Auto-darkening welding helmet",
                       "Teinte variable 9 à 13, réglage de sensibilité et de délai, 4 capteurs.", 24500, "pièce", 5,
                       300, 2, "masque-soudeur", [(20, 23000)], "EN 379 ; EN 175", None,
                       {"Teinte": "DIN 9 à 13", "Capteurs": "4"}),
    # ── Levage et manutention ──
    "palan": ("levage", "levage", "Palan électrique à chaîne 1 t — levée 6 m", "1 t electric chain hoist — 6 m lift",
              "Palan triphasé avec commande pendante, frein électromagnétique et fin de course haut et bas. "
              "Pose et essai de charge possibles à Douala.", 465000, "pièce", 1, 12, 5, "palan", [(3, 445000)],
              "EN 14492-2", None, {"Charge": "1 000 kg", "Levée": "6 m", "Alimentation": "400 V triphasé"}),
    "elingue": ("levage", "levage", "Élingue sangle polyester 2 t — 3 m", "2 t polyester webbing sling — 3 m",
                "Sangle plate à boucles renforcées, étiquette de charge cousue, coefficient de sécurité 7:1.", 8500,
                "pièce", 10, 600, 1, "elingue", [(50, 7900)], "EN 1492-1", None,
                {"Charge": "2 t", "Longueur": "3 m", "Largeur": "60 mm"}),
    "transpalette": ("levage", "levage", "Transpalette manuel 2,5 t — fourches 1 150 mm",
                     "Manual pallet truck 2.5 t — 1,150 mm forks",
                     "Pompe hydraulique monobloc, galets polyuréthane, pour entrepôts et ateliers.", 215000, "pièce",
                     1, 25, 3, "transpalette", [(4, 205000)], "EN ISO 3691-5", (199000, 14),
                     {"Capacité": "2 500 kg", "Fourches": "1 150 x 540 mm"}),
    "echafaudage": ("levage", "btp", "Échafaudage acier de façade — module 2 m x 0,7 m",
                    "Steel facade scaffolding — 2 m x 0.7 m module",
                    "Cadres galvanisés, planchers aluminium, garde-corps et plinthes inclus. Location ou vente.",
                    98000, "module", 4, 200, 3, "echafaudage", [(20, 92000)], "EN 12810 ; EN 12811", None,
                    {"Hauteur de cadre": "2 m", "Largeur": "0,7 m", "Classe": "3 (200 kg/m²)"}),
    # ── Électricité industrielle ──
    "cable-r2v": ("electro", "elec", "Câble U1000 R2V 3G2,5 mm² — couronne 100 m", "U1000 R2V 3G2.5 mm² cable — 100 m",
                  "Câble rigide pour installations industrielles fixes, enterré sous fourreau ou sur chemin de câbles.",
                  52000, "couronne", 2, 400, 2, "cable", [(10, 49500)], "NF C 32-321", None,
                  {"Section": "3 x 2,5 mm²", "Longueur": "100 m", "Tension": "1 000 V"}),
    "armoire": ("electro", "elec", "Armoire électrique métallique IP55 — 1 200 x 800 x 300",
                "IP55 steel electrical cabinet — 1,200 x 800 x 300",
                "Tôle d'acier peinte, plaque de montage, porte à serrure, entrées de câbles par le bas.", 285000,
                "pièce", 1, 15, 4, "armoire", [], "IEC 62208", None,
                {"Dimensions": "1 200 x 800 x 300 mm", "Indice": "IP55"}),
    "moteur": ("electro", "elec", "Moteur électrique asynchrone 7,5 kW — 1 500 tr/min",
               "7.5 kW induction motor — 1,500 rpm",
               "Moteur triphasé à pattes, rendement IE3, pour pompes, convoyeurs et ventilateurs.", 395000, "pièce",
               1, 18, 3, "moteur", [(3, 378000)], "IEC 60034 ; IE3", None,
               {"Puissance": "7,5 kW", "Vitesse": "1 500 tr/min", "Tension": "400 V"}),
    # ── Construction métallique ──
    "corniere": ("ndoumbe", "metal", "Cornière acier égale 50 x 50 x 5 — 6 m", "Equal steel angle 50 x 50 x 5 — 6 m",
                 "Cornière laminée S235 pour charpente, supports et cadres. Découpe et perçage à la demande.", 14500,
                 "barre", 20, 2500, 2, "corniere", [(100, 13800)], "EN 10056 ; S235JR", None,
                 {"Section": "50 x 50 x 5 mm", "Longueur": "6 m", "Poids": "3,77 kg/m"}),
    "upn-100": ("ndoumbe", "metal", "Profilé UPN 100 acier S235 — 12 m", "UPN 100 steel channel S235 — 12 m",
                "Fer en U laminé pour ossatures, pannes et châssis.", 98000, "barre", 5, 300, 3, "upn",
                [(20, 94000)], "EN 10279 ; S235JR", None, {"Hauteur": "100 mm", "Longueur": "12 m", "Poids": "10,6 kg/m"}),
    "tole-plane": ("ndoumbe", "metal", "Tôle plane acier S235 2 mm — 1 000 x 2 000", "S235 steel plate 2 mm — 1,000 x 2,000",
                   "Tôle laminée à froid pour chaudronnerie, carters et habillages.", 42000, "feuille", 10, 900, 2,
                   "tole-plane", [(50, 40000)], "EN 10025-2", None, {"Épaisseur": "2 mm", "Format": "1 000 x 2 000 mm"}),
    "boulons-hr": ("ndoumbe", "metal", "Boulons HR 10.9 M16 x 60 avec écrou — lot de 50",
                   "HR 10.9 M16 x 60 bolts with nuts — pack of 50",
                   "Boulonnerie haute résistance pour assemblages de charpente, zingage lamellaire.", 27500, "lot", 4,
                   700, 2, "boulons", [(20, 25500)], "EN 14399-4", None, {"Classe": "10.9", "Filetage": "M16"}),
    # ── Maintenance industrielle ──
    "graisse": ("energieplus", "maint", "Graisse lithium EP2 — seau 18 kg", "EP2 lithium grease — 18 kg pail",
                "Graisse extrême pression pour roulements, paliers et articulations soumis à de fortes charges.",
                46000, "seau", 2, 250, 2, "graisse", [(10, 43500)], "DIN 51825 KP2K-30", None,
                {"Grade": "NLGI 2", "Conditionnement": "Seau 18 kg"}),
    "huile-hydro": ("energieplus", "maint", "Huile hydraulique HV 46 — fût 208 L", "HV 46 hydraulic oil — 208 L drum",
                    "Huile anti-usure à haut indice de viscosité pour presses, engins et centrales hydrauliques.",
                    385000, "fût", 1, 60, 3, "huile-hydro", [(5, 368000)], "ISO 11158 HV ; DIN 51524-3", None,
                    {"Viscosité": "ISO VG 46", "Volume": "208 L"}),
    "courroies": ("energieplus", "maint", "Courroies trapézoïdales SPZ 1250 — lot de 10", "SPZ 1250 V-belts — pack of 10",
                  "Courroies étroites pour transmissions de moteurs, compresseurs et ventilateurs.", 38000, "lot", 2,
                  150, 2, "courroies", [(10, 35500)], "ISO 4184", None, {"Profil": "SPZ", "Longueur": "1 250 mm"}),
    # ── Sécurité et EPI ──
    "chaussures": ("protecpro", "epi", "Chaussures de sécurité S3 — embout acier", "S3 safety boots — steel toe cap",
                   "Semelle antiperforation, antidérapante et résistante aux hydrocarbures, pointures 38 à 47.", 19500,
                   "paire", 10, 1500, 2, "chaussures", [(50, 18200), (200, 17000)], "EN ISO 20345 S3", None,
                   {"Embout": "Acier 200 J", "Pointures": "38 à 47"}),
    "harnais": ("protecpro", "epi", "Harnais antichute 2 points avec longe à absorbeur",
                "2-point fall-arrest harness with shock-absorbing lanyard",
                "Points d'accrochage dorsal et sternal, longe 1,8 m avec connecteurs à vis.", 42000, "kit", 5, 200,
                3, "harnais", [(20, 39500)], "EN 361 ; EN 355", None, {"Points d'accrochage": "2", "Longe": "1,8 m"}),
    "gants": ("protecpro", "epi", "Gants de manutention cuir — lot de 12 paires", "Leather handling gloves — 12 pairs",
              "Paume cuir de bovin, dos toile, protection contre l'abrasion et les coupures.", 21000, "lot", 5, 400, 1,
              "gants", [(25, 19500)], "EN 388", None, {"Matière": "Cuir de bovin", "Tailles": "9 et 10"}),
}

# ── Commandes terminées et avis (acheteur, fournisseur, produit, quantité, note, commentaire, jours) ───
REVIEWS = [
    ("batisseurs", "ciment-cpj", 400, 5, "Livraison à l'heure sur le chantier de Bonabéri, sacs intacts.", 40),
    ("batisseurs", "fer-ha10", 600, 5, "Certificat d'usine joint, barres droites. Rien à redire.", 33),
    ("batisseurs", "tole-bac", 150, 4, "Bonne tôle, couleur conforme. Un jour de retard.", 25),
    ("mines", "groupe-20", 1, 5, "Mise en service rapide, technicien sérieux.", 52),
    ("mines", "casques", 120, 4, "Casques solides, jugulaires un peu courtes.", 18),
    ("cimenterie", "poste-mma", 3, 5, "Postes robustes, livrés avec câbles et pinces. Prise en main rapide.", 21),
    ("cimenterie", "graisse", 20, 5, "Graisse conforme à la fiche technique, livrée en 48 h à Bonabéri.", 15),
    ("cimenterie", "courroies", 6, 4, "Bonnes courroies. Une référence manquait, livrée le lendemain.", 12),
    ("chaudronnerie", "corniere", 300, 5, "Cornières bien droites, certificat matière fourni.", 45),
    ("chaudronnerie", "electrodes", 80, 4, "Électrodes régulières, boîtes bien scellées.", 28),
    ("mines", "tenues", 60, 5, "Tailles conformes, bonne tenue au lavage.", 10),
    ("batisseurs", "parpaing-15", 3000, 4, "Blocs réguliers, deux palettes avec casse remplacées.", 8),
]

# Commandes en cours (acheteur, produit, quantité, statut)
IN_PROGRESS = [
    ("batisseurs", "ciment-cpj", 200, "processing"),
    ("cimenterie", "palan", 1, "shipped"),
    ("chaudronnerie", "tole-plane", 40, "confirmed"),
]

# Appels d'offres publics ouverts, avec devis
RFQS = [
    dict(key="kribi", buyer="batisseurs", cat="btp", title="Ciment CPJ 42.5 pour chantier à Kribi",
         description="Fourniture de 2 000 sacs livrés en 4 rotations sur 6 semaines. Déchargement sur site.",
         quantity=2000, unit="sac", target=5000, location="Kribi", days=10,
         quotes=[("ndjock", 4980, 3, "Livraison en 4 rotations, déchargement compris.")]),
    dict(key="charpente", buyer="chaudronnerie", cat="metal",
         title="Profilés UPN 100 pour charpente d'entrepôt",
         description="60 barres de 12 m, découpe à longueur selon plan, livraison en deux rotations à Bonabéri.",
         quantity=60, unit="barre", target=95000, location="Douala", days=14,
         quotes=[("ndoumbe", 96500, 5, "Découpe à longueur comprise, livraison en deux rotations.")]),
    dict(key="solaire", buyer="mines", cat="energie", title="Kit solaire 20 kWc pour base vie",
         description="Panneaux, onduleurs et batteries pour base vie isolée, étude et pose comprises.",
         quantity=1, unit="installation", target=None, location="Bertoua", days=20, quotes=[]),
]

BLOG = [
    ("acheter-ciment-chantier", "Bien acheter son ciment pour un chantier",
     "Classe de résistance, stockage, rotations de livraison : les points à vérifier avant de commander.",
     "## Choisir la classe\n\nLe CPJ 42.5 couvre la plupart des usages courants ; le CEM I 52.5 se réserve "
     "aux ouvrages exigeants.\n\n## Stocker\n\nSur palette, à l'abri, pas plus de 10 sacs de haut.\n\n"
     "## Faire livrer\n\nFractionnez les livraisons au rythme du chantier pour limiter la casse.",
     "chantier", ["BTP", "achats"]),
    ("choisir-poste-a-souder", "Choisir un poste à souder pour l'atelier",
     "Procédé, intensité, alimentation : les critères pour équiper un atelier de construction métallique.",
     "## Le procédé\n\nL'arc à électrode enrobée (MMA) reste le plus simple sur chantier ; le semi-automatique "
     "(MIG/MAG) va plus vite en atelier sur de la tôle.\n\n## L'intensité\n\n250 A couvrent les électrodes "
     "jusqu'à 4 mm, soit l'essentiel de la charpente courante.\n\n## L'alimentation\n\nSur groupe électrogène, "
     "choisissez un poste onduleur tolérant aux variations de tension.",
     "poste-mma", ["soudure", "atelier"]),
    ("sequestre-comment-ca-marche", "Paiement sous séquestre : comment ça marche",
     "Votre paiement est bloqué jusqu'à la réception conforme de la marchandise.",
     "## Le principe\n\nVous payez, AfriSupply garde les fonds.\n\n## La livraison\n\nÀ réception, vous donnez "
     "le code de livraison au transporteur.\n\n## Le versement\n\nLe fournisseur est payé une fois la réception "
     "confirmée, ou après le délai prévu sans litige.", "port", ["paiement", "confiance"]),
]


def build(password: str) -> str:
    pw_hash = _pwd.hash(password)
    out = ["-- Données d'exemple AfriSupply (préproduction). Généré par scripts/seed_preprod.py.",
           "begin;"]
    cat_sql = lambda k: f"(select id from public.categories where name = {q(CATEGORIES[k][0])})"

    for key, (name, name_en, icon, desc) in CATEGORIES.items():
        out.append(f"insert into public.categories (id, name, name_en, icon, description) "
                   f"select {q(_id('cat', key))}, {q(name)}, {q(name_en)}, {q(icon)}, {q(desc)} "
                   f"where not exists (select 1 from public.categories where name = {q(name)});")
        out.append(f"update public.categories set icon = {q(icon)}, description = coalesce(description, {q(desc)}), "
                   f"description_en = coalesce(description_en, {q(CATEGORY_DESC_EN[key])}), "
                   f"image_url = {q(_img(CATEGORY_PHOTOS[key]))} where name = {q(name)};")

    def user(uid, email, full_name, user_type, extra: dict):
        from services.bypass_service import generate_anonymous_id
        cols = dict(id=uid, email=email, password_hash=pw_hash, full_name=full_name, user_type=user_type,
                    account_status="active", email_verified=True, phone_verified=True,
                    anonymous_id=generate_anonymous_id(uid), country="Cameroun", **extra)
        fam = cols.pop("families", None)
        names = ", ".join(cols)
        vals = ", ".join(q(v) for v in cols.values())
        if fam:
            names += ", product_families"
            vals += ", array[" + ", ".join(cat_sql(f) for f in fam) + "]"
        out.append(f"insert into public.users ({names}) values ({vals}) on conflict (email) do nothing;")

    user(_id("user", ADMIN[0]), ADMIN[0], ADMIN[1], "admin", dict(admin_role="superadmin", city="Douala"))
    for k, s in SUPPLIERS.items():
        user(_uid(s), s["email"], s["full_name"], "supplier",
             {x: s[x] for x in ("company_name", "city", "phone", "nui", "rc_number", "families")})
    for k, b in BUYERS.items():
        user(_uid(b), b["email"], b["full_name"], "buyer",
             {x: b[x] for x in ("company_name", "city", "phone")})

    sid = lambda k: _uid(SUPPLIERS[k])
    bid = lambda k: _uid(BUYERS[k])
    pid = lambda k: _id("product", k)

    for k, rows in DELIVERY.items():
        for city, fee, days in rows:
            out.append(f"insert into public.delivery_rates (supplier_id, city, fee, lead_days) values "
                       f"({q(sid(k))}, {q(city)}, {fee}, {days}) on conflict do nothing;")

    # Notes par produit, issues des avis
    ratings: dict[str, list[int]] = {}
    for _, p, _, r, _, _ in REVIEWS:
        ratings.setdefault(p, []).append(r)

    for key, (sup, cat, name, name_en, desc, price, unit, moq, stock, lead, photo, tiers, norms, promo,
              specs) in PRODUCTS.items():
        rs = ratings.get(key, [])
        cols = dict(id=pid(key), supplier_id=sid(sup), name=name, name_en=name_en, description=desc,
                    price=price, unit=unit, min_order_quantity=moq, stock_quantity=stock, lead_time_days=lead,
                    images=[_img(x) for x in PHOTOS[photo]],
                    price_tiers=[{"min_qty": a, "price": float(b)} for a, b in tiers],
                    norms=norms, specifications=specs, is_available=True, is_approved=True,
                    rating=round(sum(rs) / len(rs), 2) if rs else 0, rating_sum=sum(rs), review_count=len(rs))
        names = ", ".join(cols) + ", category_id"
        vals = ", ".join(q(v) for v in cols.values()) + ", " + cat_sql(cat)
        if promo:
            names += ", promo_price, promo_starts_at, promo_ends_at"
            vals += f", {promo[0]}, now() - interval '2 days', now() + interval '{promo[1]} days'"
        out.append(f"insert into public.products ({names}) values ({vals}) on conflict (id) do nothing;")

    def order(key, buyer, prod, qty, status, days_ago, completed: bool):
        sup, *_ = PRODUCTS[prod]
        price = PRODUCTS[prod][5]
        tiers = PRODUCTS[prod][11]
        for a, b in tiers:
            if qty >= a:
                price = b
        subtotal = price * qty
        fee = next(f for c, f, _ in DELIVERY[sup] if c == BUYERS[buyer]["city"]) \
            if any(c == BUYERS[buyer]["city"] for c, _, _ in DELIVERY[sup]) else DELIVERY[sup][-1][1]
        total = subtotal + fee
        rate = 5
        oid = _id("order", key)
        number = "AS-PP-" + oid[:8].upper()
        at = f"now() - interval '{days_ago} days'"
        extra_cols = ", accepted_at, shipped_at, delivered_at, completed_at, received_at, reception_status" \
            if completed else ", accepted_at"
        extra_vals = (f", {at} + interval '3 hours', {at} + interval '1 day', {at} + interval '2 days', "
                      f"{at} + interval '3 days', {at} + interval '2 days', 'conforming'") if completed \
            else f", {at} + interval '2 hours'"
        if not completed and status == "shipped":
            extra_cols += ", shipped_at, carrier"
            extra_vals += f", {at} + interval '1 day', 'Transports Mvog-Betsi (fictif)'"
        out.append(
            "insert into public.orders (id, order_number, buyer_id, supplier_id, status, payment_status, "
            "payment_method, subtotal, delivery_fee, total, trade_assurance, ta_status, shipping_address, "
            f"shipping_city, shipping_country, commission_rate, commission_amount, created_at{extra_cols}) values "
            f"({q(oid)}, {q(number)}, {q(bid(buyer))}, {q(sid(sup))}, {q(status)}, 'paid', 'mobile_money', "
            f"{subtotal}, {fee}, {total}, true, {q('released' if completed else 'held')}, "
            f"{q('Zone industrielle, entrepôt principal')}, {q(BUYERS[buyer]['city'])}, 'Cameroun', {rate}, "
            f"{round(subtotal * rate / 100)}, {at}{extra_vals}) on conflict (id) do nothing;")
        out.append(
            "insert into public.order_items (id, order_id, product_id, product_name, product_image, unit, quantity, "
            f"price) values ({q(_id('item', key))}, {q(oid)}, {q(pid(prod))}, {q(PRODUCTS[prod][2])}, "
            f"{q(_img(PHOTOS[PRODUCTS[prod][10]][0]))}, {q(PRODUCTS[prod][6])}, {qty}, {price}) "
            "on conflict (id) do nothing;")
        out.append(
            "insert into public.trade_assurance (id, order_id, buyer_id, supplier_id, amount, status, buyer_confirmed, "
            f"hold_until, created_at{', released_at' if completed else ''}) values ({q(_id('ta', key))}, {q(oid)}, "
            f"{q(bid(buyer))}, {q(sid(sup))}, {total}, {q('released' if completed else 'held')}, {q(completed)}, "
            f"{at} + interval '14 days', {at}{(', ' + at + ' + interval ' + q('3 days')) if completed else ''}) "
            "on conflict (id) do nothing;")
        return oid, sup

    for i, (buyer, prod, qty, rating, comment, days) in enumerate(REVIEWS):
        oid, sup = order(f"done-{i}", buyer, prod, qty, "completed", days, True)
        out.append(
            "insert into public.reviews (id, product_id, order_id, supplier_id, user_id, rating, comment, created_at) "
            f"values ({q(_id('review', str(i)))}, {q(pid(prod))}, {q(oid)}, {q(sid(sup))}, {q(bid(buyer))}, "
            f"{rating}, {q(comment)}, now() - interval '{max(days - 4, 1)} days') on conflict (id) do nothing;")
        out.append(
            "insert into public.supplier_ratings (supplier_id, buyer_id, rating, comment) values "
            f"({q(sid(sup))}, {q(bid(buyer))}, {rating}, {q(comment[:500])}) on conflict do nothing;")

    for i, (buyer, prod, qty, status) in enumerate(IN_PROGRESS):
        order(f"open-{i}", buyer, prod, qty, status, 2 + i, False)

    for r in RFQS:
        rid = _id("rfq", r["key"])
        out.append(
            "insert into public.rfqs (id, rfq_number, rfq_type, buyer_id, title, description, category_id, quantity, "
            "unit, target_price, delivery_location, status, mode, closes_at, quote_count, best_price) values "
            f"({q(rid)}, {q('RFQ-PP-' + rid[:8].upper())}, 'public', {q(bid(r['buyer']))}, {q(r['title'])}, "
            f"{q(r['description'])}, {cat_sql(r['cat'])}, {r['quantity']}, {q(r['unit'])}, {q(r['target'])}, "
            f"{q(r['location'])}, 'open', 'standard', now() + interval '{r['days']} days', {len(r['quotes'])}, "
            f"{q(min((x[1] for x in r['quotes']), default=None))}) on conflict (id) do nothing;")
        for sup, unit_price, days, note in r["quotes"]:
            out.append(
                "insert into public.quotations (id, rfq_id, supplier_id, unit_price, quantity, "
                "delivery_time_days, validity_days, moq, notes, status) values "
                f"({q(_id('quote', r['key'] + sup))}, {q(rid)}, {q(sid(sup))}, {unit_price}, {r['quantity']}, "
                f"{days}, 15, 1, {q(note)}, 'pending') on conflict (id) do nothing;")

    admin_id = _id("user", ADMIN[0])
    for slug, title, excerpt, content, photo, tags in BLOG:
        out.append(
            "insert into public.blog_posts (id, title, content, excerpt, cover_image, tags, author_id, is_published) "
            f"values ({q(_id('blog', slug))}, {q(title)}, {q(content)}, {q(excerpt)}, {q(_img(PHOTOS[photo][0]))}, "
            f"{q(tags)}, {q(admin_id)}, true) on conflict (id) do nothing;")

    out.append("commit;")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    pw = os.environ.get("PREPROD_DEMO_PASSWORD", "")
    if len(pw) < 12:
        raise SystemExit("PREPROD_DEMO_PASSWORD manquant ou trop court (12 caractères minimum).")
    sys.stdout.write(build(pw))
