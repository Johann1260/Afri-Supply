# Audit de sécurité et tests de bout en bout — 4 décembre 2026

Périmètre : API FastAPI, base Supabase (projet de production), frontend React sur Vercel,
dépendances Python et npm. Tests menés en local (Postgres local, API sur 127.0.0.1:8000,
frontend sur localhost:3000) avec des comptes de démonstration ; la production a seulement été
lue (en-têtes HTTP, droits et politiques de la base, avis Supabase).

## 1. Données et comptes de test

| Compte (local uniquement) | Rôle |
|---|---|
| demo.admin@example.com | administrateur |
| demo.fournisseur@example.com | fournisseur |
| demo.fournisseur2@example.com | fournisseur (Mbarga Agro SARL) |
| demo.acheteur@example.com | acheteur |
| demo.acheteur2@example.com | acheteur |

Mot de passe : constante `DEMO_PASSWORD` de `backend/scripts/seed_demo.py`. Catalogue : 5
catégories, 12 produits, grille de livraison Douala / Yaoundé / reste du pays.

## 2. Tests

| Suite | Résultat |
|---|---|
| Tests automatisés backend (`pytest`) | **149 / 149** (147 existants + 2 nouveaux de sécurité) |
| Parcours complet par HTTP (119 contrôles) | **118 / 119**. Le seul échec vient de la relance du script : l'acheteur avait déjà une adresse par défaut, et l'API garde bien une seule adresse par défaut. |
| Écrans vérifiés dans le navigateur | prix livré, carnet d'adresses, préférences de notification, paiement avec créneau, commande « préparée » et certificat |
| Build frontend (`vite build`) | OK |

Le parcours HTTP couvre :

- **Comptes**
- **Catalogue et prix livré**
- **Achat** : adresses, panier, Mobile Money, confirmation par l'administrateur
- **Exécution fournisseur** : acceptation, préparation, documents, expédition, code de livraison, réception, facture, avis, finance, performance
- **Litige** : médiation à trois
- **Appel d'offres par lots** : invitations, questions, devis, certificats, comparaison, PDF, prolongation, attribution
- **Messagerie** : masquage des coordonnées, XSS, pièces jointes, HTML déguisé en PNG
- **Préférences et profil**
- **Accès administrateur**
- **Attaques simulées** : sans jeton, `alg=none`, jeton forgé, inscription en administrateur, IDOR, injection SQL dans la recherche et le tri, CORS, en-têtes de sécurité, erreurs sans trace interne, force brute (429 puis verrouillage)

## 3. Constats et corrections

| # | Gravité | Constat | Correction | État |
|---|---|---|---|---|
| 1 | **Critique** | `/api/realtime/config` donne à tout utilisateur connecté un jeton Supabase (rôle `authenticated`). Ce rôle avait `SELECT` sur `orders`, `messages`, `notifications` et `order_tracking`. Un fournisseur pouvait donc lire dans PostgREST le **code de livraison** de ses commandes, réservé à l'acheteur, puis valider la livraison sans lui et déclencher la libération du séquestre. Les commissions étaient aussi visibles. | Migration `0014` : retrait des droits et des 4 politiques de lecture. Le navigateur n'utilise que Broadcast (`realtime.messages`), qui garde sa propre politique. `schema.sql` est aligné. Un test vérifie qu'`anon` et `authenticated` n'ont plus aucun droit. | Corrigé en local, **à appliquer en production** |
| 2 | Élevée | Dépendances Python de production vulnérables : starlette 0.37.2 (7 avis), python-multipart 0.0.12 (7), python-jose 3.3.0 (4), cryptography 46.0.5. | python-jose remplacé par **PyJWT 2.15.1** dans 5 fichiers. Montées de version : fastapi 0.165.1, starlette 1.10.0, python-multipart 0.0.34, cryptography 51.0.1, Pillow 13.0.0, aiohttp 3.14.5, requests 2.34.2, pymongo/motor, outils de dev. | Corrigé, déploiement à faire |
| 3 | Élevée | Frontend : 20 vulnérabilités npm (axios, react-router, vite, ws, undici, follow-redirects, form-data, nanoid, postcss, socket.io, zod…). | Mises à jour dans les plages compatibles. socket.io-client et zod retirés : ils n'étaient importés nulle part. vitest passé en 4.1.12. **`npm audit` : 0 vulnérabilité.** | Corrigé, déploiement à faire |
| 4 | Moyenne | Le limiteur de débit (slowapi) compte en mémoire, donc par instance sur Vercel. La limite de 10 connexions par minute est contournable en répartissant les requêtes. Le verrouillage après 5 échecs, stocké en base, limite le risque. | `services/rate_limit.py` : la variable `RATE_LIMIT_STORAGE_URI` (ex. `redis://…`) rend les quotas communs à toutes les instances, avec repli en mémoire si le stockage tombe. | Code prêt ; reste à définir la variable sur Vercel |
| 5 | Faible | Redirection ouverte : les adresses de retour Stripe reprenaient `origin_url`, fourni par le client. | `_return_base()` n'accepte que les origines CORS autorisées et `FRONTEND_URL`. Un test le vérifie. | Corrigé |
| 6 | Faible | Avis Supabase : `set_updated_at` avec un `search_path` modifiable. | Fixé à `public, pg_temp` (migration 0014 et `schema.sql`). | Corrigé en local, à appliquer en production |
| 7 | Info | Extensions `pg_trgm` et `citext` dans le schéma `public` (avis Supabase). | Les déplacer touche aux index existants. | Accepté |
| 8 | Info | Si un cookie de session est présent, l'API le lit avant l'en-tête `Authorization`. | Comportement voulu pour le navigateur ; documenté. | Accepté |
| 9 | Info | `frontend/vitest.config.js` contient par erreur le contenu de `setup.js` : `vitest run` échoue au chargement. | Hors sécurité, à séparer en deux fichiers. | À faire |

## 4. Points vérifiés sans défaut

- **Session** : cookies `HttpOnly`, `SameSite=Lax` et `Secure` en production. Jetons `alg=none` et jetons signés d'une autre clé refusés. Verrouillage du compte après échecs répétés.
- **Tâches planifiées** : `/api/cron/*` exige `CRON_SECRET`, comparé en temps constant.
- **Paiements** : signature des webhooks Stripe et Notch Pay vérifiée ; l'état Notch Pay est relu chez le prestataire.
- **IDOR** : aucune route à identifiant sans contrôle de propriétaire. Les seules exceptions sont publiques ou des redirections 308 historiques.
- **Fiches publiques anonymisées** (Partenaire-XXXX, sans email ni téléphone).
- **Assignation de masse** refusée à l'inscription et sur le profil.
- **Fichiers envoyés** : type réel contrôlé (HTML déguisé en image refusé).
- **Stockage** : bucket `company-documents` privé, lu par URL signée.
- **Production** : CORS sur liste blanche. En-têtes HSTS (preload), CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy` et `Permissions-Policy` présents.
- **Secrets** : aucun secret réel dans l'historique git (seuls des exemples `sk_test_…` et `sk_live_...` dans la documentation).

## 5. Actions restantes

1. **Appliquer la migration 0014 en production. C'est urgent : la fuite du code de livraison y est active.**
2. Déployer l'API (nouvelles dépendances, PyJWT, retour Stripe) et le frontend (dépendances corrigées).
3. Définir `RATE_LIMIT_STORAGE_URI` sur Vercel avec une base Redis partagée.
4. Corriger `frontend/vitest.config.js`.
