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
    "agro": ("Agroalimentaire", "Agri-food", "Grains",
             "Céréales, cacao, café, épices, huiles."),
    "emb": ("Emballages", "Packaging", "Package",
            "Sacs tissés, cartons, bouteilles, palettes."),
    "energie": ("Énergie et équipements", "Energy & equipment", "Lightning",
                "Groupes électrogènes, pompes, solaire."),
    "textile": ("Textile et EPI", "Textiles & PPE", "TShirt",
                "Pagnes, tenues de travail, casques et protections."),
}

# Description anglaise de chaque catégorie (site bilingue)
CATEGORY_DESC_EN = {
    "btp": "Cement, blocks, sand, paint, plumbing.", "metal": "Rebar, sheets, tubes and sections.",
    "maint": "Parts, maintenance contracts, safety equipment.", "agro": "Cereals, cocoa, coffee, spices, oils.",
    "emb": "Woven bags, cartons, bottles, pallets.", "energie": "Generators, pumps, solar.",
    "textile": "Wax prints, workwear, helmets and protective gear.",
}

# Photo de couverture de chaque catégorie (accueil, page Catégories), distincte des photos produits
CATEGORY_PHOTOS = {
    "btp": "1668609268461-4f6a15269ff1",       # ouvrier sur un tas de briques
    "metal": "1781157076377-3c17f8c365ee",     # charpente en acier
    "maint": "1759692071969-c32285cffc40",     # réparation d'engrenages industriels
    "agro": "1793146886051-524e0917e36c",      # sacs et paniers de grains au marché
    "emb": "1773125929765-99d4d67e831d",       # cartons stockés en entrepôt
    "energie": "1768839722298-0491a671634d",   # rangées de panneaux solaires
    "textile": "1768212565426-58b089b6386d",   # pagnes africains en vente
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
    "mbarga": dict(email="mbarga.agro@example.com", full_name="Joseph Mbarga",
                   company_name="Coopérative Mbarga Agro", city="Yaoundé", phone="+237690100003",
                   nui="M0718 2200 9876C", rc_number="RC/YAO/2018/B/2290", families=["agro"]),
    "njombe": dict(email="saveurs.njombe@example.com", full_name="Esther Ekwalla",
                   company_name="Saveurs de Njombé SARL", city="Nkongsamba", phone="+237690100004",
                   nui="M0920 3300 5555D", rc_number="RC/NKS/2020/B/0412", families=["agro"]),
    "embalcam": dict(email="embalcam.industries@example.com", full_name="Rodrigue Tchatchoua",
                     company_name="Embal'Cam Industries", city="Douala", phone="+237690100005",
                     nui="M0317 4400 7777E", rc_number="RC/DLA/2017/B/3310", families=["emb"]),
    "energieplus": dict(email="energie.plus@example.com", full_name="Alain Fouda",
                        company_name="Énergie Plus Services", city="Yaoundé", phone="+237690100006",
                        nui="M0519 6600 2468F", rc_number="RC/YAO/2019/B/1555",
                        families=["energie", "maint"]),
    "waxpro": dict(email="wax.pro@example.com", full_name="Mireille Kamga",
                   company_name="Wax & Pro Textiles", city="Bafoussam", phone="+237690100007",
                   nui="M0822 1100 1357G", rc_number="RC/BFM/2022/B/0098", families=["textile"]),
}

BUYERS = {
    "batisseurs": dict(email="achats.batisseurs@example.com", full_name="Hervé Onana",
                       company_name="Les Bâtisseurs du Wouri", city="Douala", phone="+237690200001"),
    "hotel": dict(email="economat.hotel-sanaga@example.com", full_name="Brigitte Ngo Mbock",
                  company_name="Hôtel Sanaga (fictif)", city="Yaoundé", phone="+237690200002"),
    "transfo": dict(email="appro.cacao-transfo@example.com", full_name="Paul Essomba",
                    company_name="Transfo Cacao Centre", city="Yaoundé", phone="+237690200003"),
    "mines": dict(email="logistique.mines-est@example.com", full_name="Ibrahim Moussa",
                  company_name="Carrières de l'Est", city="Bertoua", phone="+237690200004"),
}

# Grilles de livraison : (ville, frais, délai en jours) ; « * » = reste du pays
DELIVERY = {
    "ndjock": [("Douala", 5000, 1), ("Yaoundé", 20000, 3), ("Kribi", 25000, 3), ("*", 45000, 7)],
    "ndoumbe": [("Douala", 8000, 1), ("Yaoundé", 25000, 3), ("Bafoussam", 30000, 4), ("*", 50000, 8)],
    "mbarga": [("Yaoundé", 3000, 1), ("Douala", 12000, 2), ("*", 25000, 5)],
    "njombe": [("Nkongsamba", 2000, 1), ("Douala", 7000, 2), ("Yaoundé", 12000, 3), ("*", 20000, 6)],
    "embalcam": [("Douala", 6000, 1), ("Yaoundé", 18000, 3), ("*", 35000, 6)],
    "energieplus": [("Yaoundé", 10000, 1), ("Douala", 25000, 3), ("Bertoua", 40000, 5), ("*", 60000, 8)],
    "waxpro": [("Bafoussam", 2000, 1), ("Douala", 6000, 2), ("Yaoundé", 6000, 2), ("*", 12000, 5)],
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
    "riz": ("mbarga", "agro", "Riz long grain parfumé — sac 25 kg", "Fragrant long-grain rice — 25 kg bag",
            "Brisure 5 %, triée et dépoussiérée, récolte 2026.", 17500, "sac", 10, 2400, 2, "riz",
            [(50, 16800), (200, 16200)], None, (16400, 7), {"Brisure": "5 %", "Poids": "25 kg"}),
    "mais": ("mbarga", "agro", "Maïs grain jaune séché — sac 100 kg", "Dried yellow maize — 100 kg bag",
             "Humidité ≤ 13 %, pour provenderies et minoteries.", 26000, "sac", 10, 900, 3, "mais",
             [(60, 24500)], None, None, {"Humidité": "≤ 13 %", "Poids": "100 kg"}),
    "cacao": ("mbarga", "agro", "Fèves de cacao fermentées — sac 64 kg", "Fermented cocoa beans — 64 kg bag",
              "Grade I, fermentation 6 jours, séchage solaire. Traçabilité par parcelle.", 185000, "sac", 5, 300, 5,
              "cacao", [(40, 179000)], "Grade I ; teneur en eau ≤ 7,5 %", None,
              {"Grade": "I", "Poids": "64 kg", "Origine": "Centre"}),
    "cafe": ("mbarga", "agro", "Café robusta vert — sac 60 kg", "Green robusta coffee — 60 kg bag",
             "Café trié grade 2, récolte de l'Ouest.", 96000, "sac", 5, 220, 5, "cafe", [(30, 92000)], None, None,
             {"Variété": "Robusta", "Grade": "2", "Poids": "60 kg"}),
    "poivre": ("njombe", "agro", "Poivre blanc de Penja — 1 kg", "Penja white pepper — 1 kg",
               "IGP, récolte manuelle, séché au soleil, sachet kraft refermable.", 14500, "kg", 5, 400, 2, "poivre",
               [(25, 13800), (100, 13000)], "IGP Poivre de Penja", (13200, 10), {"Conditionnement": "Sachet 1 kg"}),
    "huile": ("njombe", "agro", "Huile de palme raffinée — bidon 20 L", "Refined palm oil — 20 L can",
              "Qualité alimentaire, oléine double fractionnement.", 21500, "bidon", 5, 900, 2, "huile",
              [(40, 20500)], None, None, {"Volume": "20 L"}),
    "sacs-pp": ("embalcam", "emb", "Sacs tissés polypropylène 50 kg", "Woven polypropylene bags 50 kg",
                "Sacs PP laminés, impression 2 couleurs en option, couture fond simple.", 160, "pièce", 1000,
                80000, 4, "sacs", [(5000, 145), (20000, 130)], None, (135, 14),
                {"Contenance": "50 kg", "Grammage": "80 g/m²"}),
    "cartons": ("embalcam", "emb", "Cartons double cannelure 40 x 30 x 30", "Double-wall cartons 40 x 30 x 30",
                "Carton brun résistant pour export, livré à plat par paquets de 25.", 480, "pièce", 500, 20000, 3,
                "cartons", [(2000, 440), (10000, 410)], None, None, {"Format": "40 x 30 x 30 cm"}),
    "bouteilles": ("embalcam", "emb", "Bouteilles PET 1,5 L avec bouchon", "1.5 L PET bottles with cap",
                   "Préformes soufflées sur place, bouchon 28 mm, carton de 100.", 95, "pièce", 2000, 60000, 3,
                   "bouteilles", [(10000, 88)], "Contact alimentaire", None, {"Volume": "1,5 L", "Col": "28 mm"}),
    "palettes": ("embalcam", "emb", "Palette bois traitée NIMP 15 — 1200 x 1000", "ISPM 15 wooden pallet",
                 "Palette 4 entrées traitée HT, marquée pour l'export.", 6500, "pièce", 20, 1500, 4, "palettes",
                 [(100, 6100)], "NIMP 15 (ISPM 15)", None, {"Dimensions": "1200 x 1000 mm"}),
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
    "pagne": ("waxpro", "textile", "Pagne wax 100 % coton — pièce de 6 yards", "100% cotton wax print — 6 yards",
              "Motifs au choix sur catalogue, teinture grand teint.", 9800, "pièce", 12, 1500, 2, "pagne",
              [(60, 9200), (240, 8700)], None, (8900, 6), {"Longueur": "6 yards", "Matière": "Coton"}),
    "casques": ("waxpro", "textile", "Casque de chantier ABS avec jugulaire", "ABS safety helmet with chin strap",
                "Harnais 6 points réglable, coloris jaune, blanc ou bleu, marquage logo possible.", 3500, "pièce",
                20, 2000, 3, "casques", [(100, 3200), (500, 2900)], "EN 397", None, {"Matière": "ABS"}),
    "tenues": ("waxpro", "textile", "Combinaison de travail haute visibilité", "High-visibility work coverall",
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
    "caisses": ("embalcam", "emb", "Caisse plastique gerbable 50 L", "50 L stackable plastic crate",
                "Polyéthylène haute densité, alimentaire, ajourée pour fruits, légumes et poissons.", 4200, "pièce", 50,
                3000, 3, "caisses", [(200, 3900), (1000, 3600)], "Contact alimentaire", (3800, 11),
                {"Volume": "50 L", "Dimensions": "60 x 40 x 30 cm"}),
    "caisses-bois": ("embalcam", "emb", "Caisse bois export avec fermoirs", "Export wooden crate with clasps",
                     "Contreplaqué traité NIMP 15, fermoirs métalliques, sur mesure pour pièces et machines.", 38500,
                     "pièce", 5, 300, 6, "caisses-bois", [(20, 35000)], "NIMP 15 (ISPM 15)", None,
                     {"Dimensions": "Sur mesure", "Charge": "Jusqu'à 500 kg"}),
    "uniformes": ("waxpro", "textile", "Uniformes d'entreprise en pagne wax — sur mesure",
                  "Custom company uniforms in wax print",
                  "Chemises et ensembles brodés au logo, prise de mesures sur site à Douala, Yaoundé et Bafoussam.",
                  18500, "tenue", 20, 600, 14, "confection", [(100, 17000), (300, 15900)], None, None,
                  {"Tailles": "Sur mesure", "Broderie": "Logo inclus"}),
    "structure-pv": ("energieplus", "energie", "Structure de montage solaire toiture — 10 panneaux",
                     "Roof solar mounting kit — 10 panels",
                     "Rails aluminium, crochets inox et visserie pour tôle bac ou tuile.", 265000, "kit", 1, 60, 5,
                     "structure-pv", [(5, 249000)], "EN 1991 (charges de vent)", None,
                     {"Panneaux": "10", "Matière": "Aluminium et inox"}),
    "piment": ("njombe", "agro", "Piment séché moulu — sac 5 kg", "Ground dried chili — 5 kg bag",
               "Piment du Moungo séché au soleil puis moulu, sans additif.", 22500, "sac", 4, 350, 2, "epices",
               [(20, 21000), (80, 19800)], None, None, {"Origine": "Moungo", "Conditionnement": "Sac kraft 5 kg"}),
}

# ── Commandes terminées et avis (acheteur, fournisseur, produit, quantité, note, commentaire, jours) ───
REVIEWS = [
    ("batisseurs", "ciment-cpj", 400, 5, "Livraison à l'heure sur le chantier de Bonabéri, sacs intacts.", 40),
    ("batisseurs", "fer-ha10", 600, 5, "Certificat d'usine joint, barres droites. Rien à redire.", 33),
    ("batisseurs", "tole-bac", 150, 4, "Bonne tôle, couleur conforme. Un jour de retard.", 25),
    ("mines", "groupe-20", 1, 5, "Mise en service rapide, technicien sérieux.", 52),
    ("mines", "casques", 120, 4, "Casques solides, jugulaires un peu courtes.", 18),
    ("hotel", "riz", 60, 5, "Riz de bonne qualité, très peu de brisures.", 21),
    ("hotel", "poivre", 30, 5, "Arôme excellent, nos clients le remarquent.", 15),
    ("hotel", "huile", 40, 4, "Conforme. Bidons bien scellés.", 12),
    ("transfo", "cacao", 40, 5, "Fèves bien fermentées, taux d'humidité conforme à la fiche.", 45),
    ("transfo", "sacs-pp", 6000, 4, "Impression correcte, délai respecté.", 28),
    ("mines", "tenues", 60, 5, "Tailles conformes, bonne tenue au lavage.", 10),
    ("batisseurs", "parpaing-15", 3000, 4, "Blocs réguliers, deux palettes avec casse remplacées.", 8),
]

# Commandes en cours (acheteur, produit, quantité, statut)
IN_PROGRESS = [
    ("batisseurs", "ciment-cpj", 200, "processing"),
    ("hotel", "riz", 40, "shipped"),
    ("transfo", "cacao", 10, "confirmed"),
]

# Appels d'offres publics ouverts, avec devis
RFQS = [
    dict(key="kribi", buyer="batisseurs", cat="btp", title="Ciment CPJ 42.5 pour chantier à Kribi",
         description="Fourniture de 2 000 sacs livrés en 4 rotations sur 6 semaines. Déchargement sur site.",
         quantity=2000, unit="sac", target=5000, location="Kribi", days=10,
         quotes=[("ndjock", 4980, 3, "Livraison en 4 rotations, déchargement compris.")]),
    dict(key="cantine", buyer="hotel", cat="agro", title="Riz parfumé 25 kg — approvisionnement trimestriel",
         description="400 sacs par trimestre, livraison mensuelle à Yaoundé.", quantity=400, unit="sac",
         target=16000, location="Yaoundé", days=14,
         quotes=[("mbarga", 16100, 2, "Prix ferme 3 mois, livraison mensuelle.")]),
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
    ("export-cacao-qualite", "Cacao : ce qui fait un grade I",
     "Fermentation, séchage, humidité : comprendre la fiche qualité d'un lot de fèves.",
     "## Fermentation\n\nSix jours en caisses, brassage régulier.\n\n## Séchage\n\nSolaire de préférence, "
     "jusqu'à 7,5 % d'humidité.\n\n## Contrôle\n\nTest à la coupe sur 300 fèves avant expédition.",
     "cacaoyer", ["agroalimentaire", "qualité"]),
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
        user(_id("user", s["email"]), s["email"], s["full_name"], "supplier",
             {x: s[x] for x in ("company_name", "city", "phone", "nui", "rc_number", "families")})
    for k, b in BUYERS.items():
        user(_id("user", b["email"]), b["email"], b["full_name"], "buyer",
             {x: b[x] for x in ("company_name", "city", "phone")})

    sid = lambda k: _id("user", SUPPLIERS[k]["email"])
    bid = lambda k: _id("user", BUYERS[k]["email"])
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
