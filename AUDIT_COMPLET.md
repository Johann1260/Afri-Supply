# Audit complet — AfriSupply (backend FastAPI + frontend React)

Date : 3 décembre 2026 · Périmètre : tout le dépôt (`backend/`, `frontend/`, configs, docs).
Méthode : lecture intégrale du code backend (routes, services, modèles, config), lecture ciblée du frontend, lint statique (ruff), audit des dépendances (pip-audit, npm audit), build du frontend.
Non couvert : exécution des tests backend (ils exigent une MongoDB et un Redis réels), tests d'intrusion sur une instance déployée.

---

## 1. Synthèse

| Gravité | Nombre | Thèmes |
|---|---|---|
| 🔴 Critique | 6 | Paiement Stripe cassé, commandes modifiables par n'importe qui, panier modifiable après paiement, prise de compte via OTP, admin par défaut via `/api/seed`, contrôle des rôles admin inexistant |
| 🟠 Élevé | 9 | Refresh token accepté comme access token, documents KYC publics, suppression de fichiers par chemin arbitraire, ReDoS, dépendances vulnérables, tokens en localStorage, escrow multi-workers… |
| 🟡 Moyen | 14 | Contournement anti-bypass, faux positifs du filtre, flux RFQ sans paiement, caches jamais invalidés, rate-limit inopérant derrière proxy… |
| 🔵 Faible / qualité | 15+ | Code mort, configs incohérentes, routes 404, PWA cassée, i18n non persistée… |

**Verdict : non déployable en production en l'état.** Le cœur métier (encaisser → créer la commande → séquestre → libération) a des failles qui permettent soit de perdre de l'argent, soit d'en voler. La bonne nouvelle : l'architecture est saine (FastAPI + Motor async, index Mongo bien pensés, anonymisation centralisée, idempotence partielle déjà présente) et la plupart des corrections sont locales.

---

## 2. 🔴 Critiques — à corriger avant toute mise en ligne

### C1. Le paiement par carte plante à chaque fois
`backend/routers/payments.py:192-203` — `create_session` utilise `db` sans jamais l'avoir défini (`db = get_db()` manquant). Ruff le confirme (`F821 Undefined name 'db'`).
**Conséquence :** la session Stripe est créée, puis l'API renvoie une 500 avant d'enregistrer la transaction. Si l'acheteur paie malgré tout (l'URL Stripe a pu être obtenue), le webhook ne trouve aucune transaction → **client débité, aucune commande créée**.
**Correctif :** ajouter `db = get_db()` en tête de fonction + un test d'intégration du parcours Stripe (aucun test ne couvre les paiements aujourd'hui).

### C2. N'importe quel utilisateur connecté peut changer le statut de n'importe quelle commande
`backend/routers/orders.py:83-129` — seuls les statuts « fournisseur » (`confirmed`, `processing`, `quality_check`, `shipped`) et « acheteur » (`completed`, `disputed`) vérifient l'identité. `cancelled`, `in_transit`, `delivered`, `refunded` **ne vérifient rien**, même pas que l'appelant est partie à la commande.
**Exploits :** annuler les commandes d'un concurrent, marquer « livré » une commande non livrée (ouvre les avis), passer en `refunded` sans aucun remboursement réel.
**Correctif :** vérifier d'abord `u["id"] in (buyer_id, supplier_id)` (ou admin), puis attribuer chaque transition à un rôle précis. `cancelled` après paiement doit déclencher un remboursement, `refunded` doit être réservé à l'admin.

### C3. Le contenu de la commande vient du panier *au moment de la confirmation*, pas de ce qui a été payé
`backend/routers/payments.py:40-168` (`_create_orders_from_cart`), appelé par le webhook Stripe (l.253) et la confirmation Mobile Money (l.308).
- Stripe : le montant payé est figé, mais les quantités et les produits sont relus dans le panier courant. Un acheteur paie 1 article, ajoute 100 articles avant l'arrivée du webhook → 101 articles commandés. Le `cart_snapshot` ne verrouille que les prix des articles déjà présents ; les nouveaux articles passent au prix courant.
- Mobile Money : aucun snapshot n'est enregistré (`payments.py:281-287`). L'admin valide un montant X, mais les commandes sont créées à partir du panier tel qu'il est au moment du clic — potentiellement très différent.
**Correctif :** créer les commandes exclusivement depuis le snapshot (produits, quantités, prix) stocké dans la transaction ; vérifier que la somme du snapshot = montant encaissé ; vider le panier séparément.

### C4. Prise de contrôle de compte via l'OTP de changement d'email
`backend/routers/otp.py:161-172` — `/otp/send` accepte un `target` et un `purpose` libres. Le flux de changement d'email (`auth.py:293-332`) suppose que le code part vers l'email *actuel*, mais un attaquant qui a une session (vol de token — facilité par H5) peut appeler `/otp/send {purpose:"change_email", target:"attaquant@..."}`, recevoir le code, puis confirmer le nouvel email.
**Bonus :** le même endpoint permet d'envoyer des SMS/WhatsApp Twilio vers n'importe quel numéro (fraude au SMS « pumping », facture Twilio) et des emails vers n'importe quelle adresse (relais de spam).
**Correctif :** ne jamais accepter de `target` client ; envoyer uniquement vers l'email/téléphone vérifié du compte ; restreindre `purpose` à une liste fermée ; rate-limit par utilisateur et par destination.

### C5. `/api/seed` public crée un admin au mot de passe connu
`backend/main.py:216-222` + `backend/seed.py:65-77` — l'endpoint n'a aucune authentification et n'est bloqué que si `ENVIRONMENT == "production"`. La valeur par défaut est `"development"` (`config.py:7`) et les tests utilisent `"testing"`. Le seed crée `admin@afrisupply.com` avec le mot de passe `Admin@AfriSupply2025!` en clair dans le code (et `supplier123` / `buyer123`).
**Conséquence :** toute instance de staging, de démo, ou de prod où la variable est absente ou mal orthographiée (`prod`, `Production `) donne un accès admin complet à quiconque lit le dépôt.
**Correctif :** supprimer la route HTTP (garder `make seed` en CLI), ou l'autoriser seulement si `ENVIRONMENT == "development"` **et** une variable explicite `ALLOW_SEED=1` ; mot de passe admin aléatoire affiché une fois en console. Inverser le défaut : `environment = "production"`. Retirer l'auto-seed de `frontend/src/pages/HomePage.jsx:43-46`.

### C6. Les rôles admin (support, finance, modérateur) n'existent que sur le papier
`backend/routers/admin_management.py:34-40` définit `require_perm()`, mais **aucune route ne l'utilise**. Tout `admin/*` dans `routers/admin.py` utilise `require_admin`, qui ne regarde que `user_type == "admin"`. De plus `has_permission` considère un admin sans rôle comme `superadmin` (fail-open, `models/admin_role.py:23`).
**Conséquence :** un compte « support » peut confirmer des paiements Mobile Money (= créer des commandes payées), résoudre des litiges, supprimer des utilisateurs, réinitialiser le mot de passe d'un superadmin (`admin_management.py:229`, aucune exclusion des admins).
**Correctif :** appliquer `require_perm("...")` à chaque route admin ; rôle par défaut = le moins privilégié ; interdire les actions sur les comptes admin hors superadmin.

---

## 3. 🟠 Élevés

| # | Problème | Où | Correctif |
|---|---|---|---|
| H1 | **Le refresh token (7 jours) est accepté comme access token** : `get_current_user` ne vérifie pas `payload["type"] == "access"`. Même chose pour le WebSocket. | `backend/dependencies.py:61-80`, `routers/websocket.py:47` | Rejeter tout token dont `type != "access"`. |
| H2 | **Documents KYC publics** : pièces d'identité / registres de commerce servis sans authentification par `StaticFiles` sous `/uploads/documents/…`. En S3, l'URL est publique si le bucket l'est. Fallback local silencieux si S3 échoue. | `backend/main.py:175`, `services/storage_service.py:372-405` | Stockage privé + endpoint authentifié (admin ou propriétaire) ou URLs S3 pré-signées à courte durée. |
| H3 | **Suppression de fichiers arbitraires** : `DELETE /admin/actualites/{id}/media?url=../../main.py` → `Path(url.lstrip("/")).unlink()` sans contrôle. | `backend/routers/admin.py:374-392` | Résoudre le chemin et vérifier qu'il est sous `uploads/blog/` ; ne supprimer que si l'URL figure dans le document. |
| H4 | **Upload admin d'extension libre** (`.html`, `.js`, `.svg` avec un content-type image) servi depuis l'origine de l'API → XSS stocké (la CSP `script-src 'self'` autorise justement les scripts servis par l'API). | `backend/routers/admin.py:359-362` | Liste blanche d'extensions, extension dérivée du type réel (magic bytes), `Content-Disposition: attachment` pour les documents. |
| H5 | **Tokens JWT en localStorage** alors que des cookies httpOnly sont aussi posés : le commentaire « immunisé XSS » est faux, tout XSS exfiltre les tokens. | `frontend/src/context/AuthContext.jsx:71-86`, `src/lib/api.jsx:18,68` | Choisir les cookies httpOnly seuls (+ protection CSRF par en-tête/SameSite=strict) et ne plus renvoyer les tokens dans le JSON. |
| H6 | **Recherche fournisseurs = regex utilisateur brute** → ReDoS (`(a+)+$`) qui bloque Mongo. `skip`/`limit` non bornés. | `backend/routers/suppliers.py:125,118-119` | `re.escape(search)` ou index texte ; `limit ≤ 100`. |
| H7 | **Séquestre libéré 4 fois en parallèle et pouvant écraser un litige** : APScheduler démarre dans chacun des 4 workers gunicorn ; la mise à jour ne revérifie pas `status: "held"`, donc un litige ouvert entre la lecture et l'écriture est écrasé en `released`. | `backend/main.py:136-139`, `Dockerfile:21`, `routers/payments.py:431-438` | Filtre `{"id":…, "status":"held"}` dans l'`update_one` ; scheduler dans un process unique ou verrou Redis. Même filtre atomique dans `confirm_delivery` (l.367). |
| H8 | **Dépendances Python vulnérables** (pip-audit) : starlette 0.37.2 et python-multipart 0.0.12 (DoS sur l'analyse des formulaires), python-jose 3.3.0 (confusion d'algorithme, bombe JWE — projet abandonné), pymongo 4.5.0, cryptography, PyJWT, Pillow, aiohttp, requests : plusieurs dizaines d'avis au total. | `backend/requirements.txt` | Monter FastAPI/Starlette/python-multipart à jour, remplacer python-jose par PyJWT, mettre à jour le reste ; épingler pydantic. |
| H9 | **Dépendances npm** : 22 vulnérabilités (14 élevées) dont axios ≤ 1.19, follow-redirects, form-data, postcss, nanoid. | `frontend/package-lock.json` | `npm audit fix` puis vérification du build. |

---

## 4. 🟡 Moyens

**Logique métier & paiements**
- **M1. Trade Assurance jamais activée au paiement carte** : `CheckoutRequest` n'a pas de champ `trade_assurance` (`backend/models/payment.py:4-9`), donc `getattr(data, "trade_assurance", False)` vaut toujours `False` (`payments.py:209`) alors que le frontend envoie la case cochée.
- **M2. Les commandes issues d'un devis (RFQ) ne peuvent pas être payées** : `accept_quotation` crée une commande `pending_payment`/`unpaid` (`routers/quotations.py:458-459`), mais le checkout ne lit que le panier, et `pending_payment` n'existe pas dans les transitions de statut (`orders.py:86-97`) → commande bloquée à vie. Les items utilisent `unit_price` alors que la facture lit `item["price"]` (`orders.py:159`) → 500. Double clic sur « accepter » = deux commandes (aucune transition atomique).
- **M3. Frais de livraison ajoutés après paiement** : le fournisseur augmente `total` après encaissement (`orders.py:199-218`), sans aucune collecte du complément.
- **M4. Stock insuffisant au paiement** : l'acheteur est débité de la totalité, l'article est juste retiré avec une notification « contactez le support » (`payments.py:72-104`). Pas de remboursement automatique ; la variable `reserved` (rollback) n'est jamais utilisée.
- **M5. `/checkout/status/{session_id}` sans contrôle de propriétaire** : renvoie les `order_ids` de n'importe quelle session (`payments.py:215-228`).
- **M6. URLs de retour Stripe contrôlées par le client** (`origin_url`, `payments.py:185-186`) → redirection ouverte après paiement. Utiliser `settings.frontend_url`.
- **M7. Montants non validés** : prix produit, stock, quantités de devis et `unit_price` acceptent négatif/zéro (`models/product.py`, `models/rfq.py:351-359`). Un fournisseur peut afficher un « meilleur prix » négatif.
- **M8. Modération contournable** : un produit approuvé peut être entièrement modifié (nom, description, images, prix) sans repasser en validation (`products.py:216-262`).

**Stratégie anti-contournement (cœur du modèle économique)**
- **M9. Fuites d'identité / de contacts non filtrées** : NUI et RC (identifiants légaux → identité de l'entreprise) exposés publiquement (`suppliers.py:51-53`) ; `social_links` de la vitrine (`models/storefront.py:15`) ; descriptions produits, spécifications, conditions de devis et motifs de refus ne passent pas par `detect_bypass`. Le filtre n'est appliqué qu'aux messages et aux RFQ.
- **M10. Faux positifs bloquants** : la règle « 7 chiffres ou plus » bloque des messages comme « Prix : 1 500 000 XAF » (`services/bypass_service.py:437`) ; les alternatives sans bornes de mot attrapent « signaler », « imobilier » ; le filtre RFQ bloque « email », « appel » — donc « appel d'offres », expression courante en B2B (`routers/rfq.py:32-36`).
- **M11. Les comptes bannis peuvent encore discuter via WebSocket** : le WS ne vérifie pas `account_status` (`websocket.py:54-61`).

**Infrastructure**
- **M12. Rate limiting largement inopérant** : `default_limits=["200/minute"]` sans `SlowAPIMiddleware` n'est jamais appliqué (`main.py:149`) ; chaque routeur crée son propre `Limiter` en mémoire, donc par worker ; `get_remote_address` derrière un proxy/LB voit une seule IP → soit tout le monde est limité ensemble, soit rien.
- **M13. Messagerie temps réel cassée en multi-workers** : `ConnectionManager` est en mémoire par process (`websocket.py:14-35`) ; avec 4 workers, ~3 messages sur 4 n'arrivent pas en direct. Utiliser Redis pub/sub.
- **M14. Invalidations de cache erronées** : clés écrites `product:{id}:{lang}` / `supplier:{id}:{lang}` mais supprimées sans suffixe (`products.py:271`, `suppliers.py:228`, `admin.py:418`) ; approuver/rejeter un produit n'invalide ni la fiche ni les listes → produit rejeté ou supprimé encore servi. Suspendre/supprimer un utilisateur ne vide pas son cache d'auth (60 s) ni ses sessions (`admin.py:149-174`, contrairement à la version de `admin_management.py`). Routes de suspension en double (`PUT` et `POST /admin/users/{id}/suspend`) avec des comportements différents.

---

## 5. 🔵 Faibles & qualité de code

**Backend**
- Email non normalisé à l'inscription (`auth.py:51`) mais normalisé ailleurs → doublons possibles `A@x.com` / `a@x.com`.
- `must_change_password` n'est qu'un indicateur dans la réponse de login, jamais imposé côté serveur.
- L'upload de documents remet un fournisseur déjà actif (ou un acheteur) en `pending_review` (`auth.py:280-283`).
- Activation du changement d'email : pas de nouvelle vérification d'unicité (erreur 500 sur l'index unique), cache utilisateur non invalidé (`auth.py:334-352`).
- Fichiers lus intégralement en mémoire avant le contrôle de taille (uploads jusqu'à 50 Mo × requêtes concurrentes).
- Fallback OTP Mongo : `expires_at` stocké en chaîne ISO → l'index TTL ne supprime jamais rien (`otp_service.py:211`). Client Twilio synchrone qui bloque la boucle async.
- `/blog?published=false` et `/blog/{id}` exposent les brouillons sans authentification (`blog.py:142-155`).
- `resolve_dispute` accepte une `resolution` libre et peut re-résoudre un litige clos (`admin.py:245-259`).
- Identifiant anonyme sur 6 hexadécimaux → collisions dès quelques milliers de comptes.
- Code mort : `_confirm_payment` (`payments.py:32`) alors qu'un test affirme qu'il a été supprimé (`tests/test_audit_fixes.py:95`) ; `POST /orders` obsolète ; `users.py` vide ; `_ALLOWED_MEDIA` défini deux fois.
- `backend/docker-compose.yml` contient en réalité une copie cassée du Makefile → aucun environnement Docker (Mongo + Redis + API) utilisable.
- Outils de dev (black, mypy, flake8, pytest) dans les dépendances de prod ; `pydantic` non épinglé ; `PyJWT` et `python-jose` installés ensemble.
- Tests : ~100 tests mais exigent MongoDB/Redis réels, aucun ne couvre Stripe/MoMo/séquestre, `test_audit_fixes.py` teste le texte du code source plutôt que le comportement ; pas de CI.

**Frontend**
- Langue jamais persistée : `LocaleContext` lit `afri_locale` sans jamais l'écrire, `api.jsx`/`utils.jsx` lisent une autre clé `afrisupply_locale` jamais écrite → retour au français à chaque rechargement, `Accept-Language` toujours `fr`, dates toujours en français (`src/context/LocaleContext.jsx:2174`, `src/lib/api.jsx:22`).
- PWA cassée : le fichier s'appelle `public/Service Worker.js` mais l'enregistrement cible `/service-worker.js` (`src/serviceWorkerRegistration.jsx:19`) ; `manifest.json` est à la racine du frontend, pas dans `public/`, et n'est pas référencé.
- Liens morts : `/orders` (pas de route), `/change-password` (lien des emails de sécurité, `auth.py:325`).
- Dépendances incohérentes : `@sentry/react@8` avec `@sentry/browser@10` ; `socket.io-client` inutilisé (le backend utilise un WebSocket natif) ; jsdom, vitest et testing-library en `dependencies` ; `craco.config.js` et `main.js` hérités de CRA.
- Build : `vite build` réussit (25 s), les pages sont bien chargées à la demande. Le bundle d'entrée pèse 200 kB (61 kB gzip), alourdi par les traductions embarquées, et le paquet d'icônes Phosphor 233 kB.
- `LocaleContext.jsx` = 2 221 lignes de traductions dans un composant → à découper en fichiers JSON chargés à la demande.

---

## 6. Ce qui est bien fait

- Mots de passe en bcrypt, tokens de reset hachés, réponses neutres anti-énumération sur « mot de passe oublié ».
- Invalidation de session via `token_invalidated_at`, rotation des refresh tokens avec liste noire JTI.
- Webhook Stripe signé et idempotent ; confirmation MoMo idempotente ; décrément de stock atomique.
- Index Mongo complets, agrégations à la place des N+1, pagination par curseur, cache Redis avec dégradation propre.
- Anonymisation centralisée et localisée ; journal d'actions admin avec TTL ; Sentry sans PII ; docs OpenAPI coupées en prod.

---

## 7. Plan de correction recommandé

**Sprint 0 — bloquants (1 à 2 jours)**
1. C1 `db = get_db()` + test d'intégration Stripe (mock).
2. C2 contrôle des parties et des rôles sur `PUT /orders/{id}/status`.
3. C5 suppression de `/api/seed` HTTP, défaut `environment="production"`.
4. C4 `/otp/send` sans `target` client, `purpose` en liste fermée.
5. H1 vérification `type == "access"`.
6. H3/H4 chemins et extensions des uploads admin.

**Sprint 1 — argent & confiance (3 à 5 jours)**
7. C3 commandes créées uniquement depuis le snapshot payé (Stripe + MoMo).
8. C6 RBAC réellement appliqué.
9. H2 documents KYC privés.
10. H7 séquestre atomique + scheduler unique.
11. M1, M2, M3, M4 : Trade Assurance, paiement des commandes RFQ, frais de livraison avant paiement, remboursement en cas de rupture.

**Sprint 2 — robustesse (1 semaine)**
12. H8/H9 mises à jour des dépendances.
13. H5 cookies httpOnly seuls.
14. M12/M13 rate limiting réel (Redis, IP réelle derrière proxy) + WebSocket via Redis pub/sub.
15. M9/M10 refonte du filtre anti-contournement : couverture de tous les champs texte, moins de faux positifs.
16. M14 caches, plus une CI avec Mongo/Redis en conteneurs.

**Ensuite** : points 🔵, i18n, PWA, nettoyage des dépendances.
