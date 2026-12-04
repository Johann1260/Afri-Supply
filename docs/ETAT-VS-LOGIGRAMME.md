# AfriSupply — état actuel face au logigramme cible

Comparaison du site en production (version du 4 décembre 2026, commit en cours) avec *AfriSupply — Logigramme du parcours utilisateur cible* (23 flux, 181 étapes dont 21 clics universels).

**Méthode.** Chaque étape reçoit 1 si elle est en place, 0,5 si elle l'est en partie, 0 si elle manque. Les étapes écartées du lancement (abonnements, mise en avant payante, comptes multi-utilisateurs, listes d'achat, référentiel produit) sont « reportées » : elles comptent dans le taux **cible complète**, pas dans le taux **lancement**. La colonne *avant* reprend le relevé précédent (commit `727541f`).

## Mise à jour du 5 décembre 2026 — étapes partielles terminées

30 étapes 🟡 passent à ✅ (migration `0016_flowchart_partials`). Le tableau ci-dessous reprend le relevé du 4 décembre.
Le même jour, les 4 dernières étapes partielles ont été terminées : **aucune étape partielle** ne reste sur le périmètre de lancement.

- C1.1 : vignettes de 400 px (environ 35 Ko au lieu de 220 Ko par photo), chargement différé, préconnexion au serveur d'images. Les produits et leurs photos s'affichaient avec plusieurs secondes de retard.
- U.11 : bouton « Annuler » sur les fiches produit (création, modification) et sur la demande par lots.
- U.16 : export CSV des commandes et des utilisateurs côté admin, en plus des exports acheteur, fournisseur et finances.
- U.19 : bouton « Signaler » sur les avis, modéré dans l'onglet Signalements.

Ce qui a changé :

- **Panier.** Prix réservé 24 h. Panier groupé par fournisseur, avec HT, TVA et livraison par ville.
- **Catalogue et fiches.** Filtres par norme et par attribut. Fil d'Ariane, TVA détaillée et variantes sur la fiche produit.
- **Revue et promotions.** Une fiche dont le contenu change repasse en revue ; prix, stock et promotion n'y repassent pas. Une promotion après une hausse de prix se compare au prix d'avant la hausse (30 jours).
- **Fournisseurs.** NIU contrôlé à l'inscription (format, déjà inscrit). Liste de contrôle KYC obligatoire pour approuver. Capacité renseignée dès l'onboarding.
- **Demandes de devis.** Brouillon gardé sans compte. Désignations proposées depuis le catalogue. Nuance et certificats par lot. Plans relus par l'équipe avant d'être visibles des fournisseurs.
- **Messagerie.** Fil rattaché à la commande ou à la demande. Bouton « Signaler » sur les messages ; modération dans l'onglet Signalements.
- **Admin.**
  - Fiche de revue produit (score, doublons) et attributs par famille.
  - Fiche de besoin modifiable, découpage en lots, notes de l'équipe sur les devis (visibles de l'acheteur).
  - Virements Mobile Money par l'API Notch Pay, onglet Remboursements, nouveaux indicateurs (revenu, volume sur 30 jours, liquidité des demandes de devis).
- **Partout.** Recherche globale (produits, demandes, commandes) et bouton WhatsApp qui cite la page consultée.

## En bref

| | Étapes | Cible complète | Lancement (avant → maintenant) |
|---|---:|---:|---:|
| I Entrer | 17 | 82 % | 88 % → **88 %** (=) |
| II Acheter | 56 | 79 % | 88 % → **91 %** (+3) |
| III Vendre | 45 | 84 % | 95 % → **95 %** (=) |
| IV Administrer | 42 | 87 % | 89 % → **89 %** (=) |
| Clics universels | 21 | 81 % | 81 % → **81 %** (=) |
| **Total** | **181** | **83 %** | 89 % → **90 %** (+1) |

## Ce qui a changé depuis le dernier relevé

- **B7.5 Onglet Factures filtrable** — page Factures : toutes les commandes payées (plus seulement les 20 dernières), périodes prêtes (mois, trimestre, année) ou libres, achats / ventes, totaux HT, TVA, TTC (fait)
- **B7.6 Export comptable CSV / Excel** — export CSV (« ; », UTF-8, s'ouvre dans Excel) : vendeur, acheteur, NIU, RCCM, HT, TVA, TTC, remboursé (fait)
- **B7.7 NIU / RCCM sur les factures** — NIU et RCCM du vendeur affichés sur chaque facture de la liste et dans l'export (fait)

## Règle absolue : coordonnées

Acheteur et fournisseur n'échangent **jamais** leurs coordonnées, même après des milliers de commandes :
- messages contenant un téléphone, un e-mail, un lien ou une invitation à sortir de la plateforme : bloqués, toujours ;
- textes libres (fiche produit, boutique, RFQ, devis, avis, adresse et notes de commande, suivi, litiges) : téléphones, e-mails et liens remplacés par « [coordonnées masquées] » à l'écriture, quel que soit le chemin (API, admin, script) ;
- identités anonymes (« Partenaire-XXXXXX ») dans la boutique, les fiches et le PDF produit ;
- pièces jointes : seulement avec l'équipe AfriSupply ;
- la facture garde les mentions légales obligatoires (raison sociale, ville, NIU, RCCM), sans téléphone, e-mail ni adresse ; l'adresse de livraison reste visible du fournisseur pour livrer, numéros masqués.

## Par flux

| Flux | Étapes | Cible complète | Lancement | Évolution | |
|---|---:|---:|---:|---:|---|
| C1 Découvrir et s'orienter | 7 | 79 % | 79 % | = | ████████░░ |
| C2 Créer un compte | 5 | 70 % | 88 % | = | █████████░ |
| C3 Se connecter | 5 | 100 % | 100 % | = | ██████████ |
| B1 Rechercher et explorer | 9 | 94 % | 94 % | = | █████████░ |
| B2 Fiche produit | 7 | 79 % | 79 % | = | ████████░░ |
| B3 Panier et paiement protégé | 7 | 64 % | 90 % | = | █████████░ |
| B4 Suivre, réceptionner, évaluer | 7 | 100 % | 100 % | = | ██████████ |
| B5 Décrire un besoin | 7 | 64 % | 75 % | = | ████████░░ |
| B6 Comparer et attribuer | 8 | 100 % | 100 % | = | ██████████ |
| B7 Compte entreprise | 7 | 43 % | 100 % | +50 | ██████████ |
| B8 Messagerie | 4 | 88 % | 88 % | = | █████████░ |
| F1 Onboarding fournisseur | 7 | 93 % | 93 % | = | █████████░ |
| F2 Publier ses produits | 10 | 80 % | 89 % | = | █████████░ |
| F3 Promotions et visibilité | 7 | 36 % | 83 % | = | ████████░░ |
| F4 Répondre aux devis | 6 | 100 % | 100 % | = | ██████████ |
| F5 Exécuter une commande | 7 | 100 % | 100 % | = | ██████████ |
| F6 Finances et boutique | 8 | 100 % | 100 % | = | ██████████ |
| A1 Vérifier les fournisseurs | 7 | 93 % | 93 % | = | █████████░ |
| A2 Modérer le catalogue | 6 | 75 % | 90 % | = | █████████░ |
| A3 Traiter un sourcing | 10 | 85 % | 85 % | = | ████████░░ |
| A4 Paiements et séquestre | 7 | 86 % | 86 % | = | █████████░ |
| A5 Arbitrer un litige | 4 | 100 % | 100 % | = | ██████████ |
| A6 Piloter et paramétrer | 8 | 88 % | 88 % | = | █████████░ |
| U Clics universels | 21 | 81 % | 81 % | = | ████████░░ |

## Flux les plus en retard (lancement)

- **B5 Décrire un besoin** — 75 %. Manque : étapes partielles seulement.
- **C1 Découvrir et s'orienter** — 79 %. Manque : étapes partielles seulement.
- **B2 Fiche produit** — 79 %. Manque : étapes partielles seulement.
- **U Clics universels** — 81 %. Manque : étapes partielles seulement.
- **F3 Promotions et visibilité** — 83 %. Manque : étapes partielles seulement.
- **A3 Traiter un sourcing** — 85 %. Manque : étapes partielles seulement.

## Détail des étapes

✅ fait · 🟡 partiel · ❌ manquant · ⏸ reporté · 🆕 nouveau depuis le dernier relevé

### C1 Découvrir et s'orienter

- ✅ C1.1 Accueil rapide (< 2 s en 3G)
- ✅ C1.2 Recherche avec autocomplétion
- ✅ C1.3 Choisir une famille
- ✅ C1.4 « Décrire mon besoin » (brouillon sans compte)
- ✅ C1.5 Page « Vendre sur AfriSupply »
- ✅ C1.6 Bouton WhatsApp prérempli selon la page
- ✅ C1.7 Bascule FR / EN

### C2 Créer un compte

- ✅ C2.1 Rôle unique acheteur ou fournisseur
- ✅ C2.2 Entreprise, nom, e-mail, téléphone
- ✅ C2.3 Création + détection NIU déjà inscrit
- ✅ C2.4 Code SMS
- ⏸ C2.5 « Rejoindre mon entreprise »

### C3 Se connecter

- ✅ C3.1 Connexion e-mail ou téléphone
- ✅ C3.2 Mot de passe
- ✅ C3.3 Verrouillage après échecs
- ✅ C3.4 Retour à la dernière page visitée
- ✅ C3.5 Mot de passe oublié par SMS ou e-mail

### B1 Rechercher et explorer

- ✅ B1.1 Ville de livraison → prix livré
- ✅ B1.2 Filtre famille
- ✅ B1.3 Filtres techniques (norme, dimension)
- ✅ B1.4 Tri pertinence / prix livré / délai / note
- ✅ B1.5 Liste de résultats
- ✅ B1.6 Cocher « Comparer »
- ✅ B1.7 Comparateur flottant
- ✅ B1.8 Favori
- ✅ B1.9 Onglet « Promotions »

### B2 Fiche produit

- ✅ B2.1 Galerie photos
- ✅ B2.2 Palier de prix, MOQ, stock, HT/TVA
- ✅ B2.3 Norme, fiche technique, variantes
- ✅ B2.4 Contacter le fournisseur (fil masqué)
- ✅ B2.5 Ajouter au panier, prix réservé 24 h
- ✅ B2.6 Demander un devis prérempli
- ✅ B2.7 Voir la boutique du fournisseur

### B3 Panier et paiement protégé

- ✅ B3.1 Panier par fournisseur, HT, TVA, livraison
- ✅ B3.2 « Commander » (contrôle livraison)
- ✅ B3.3 Carnet d'adresses et créneau
- ✅ B3.4 Mobile Money (Notch Pay)
- ✅ B3.5 Virement au-delà de 500 000 FCFA
- ⏸ B3.6 Validation interne d'achat
- ⏸ B3.7 Approbation par le valideur

### B4 Suivre, réceptionner, évaluer

- ✅ B4.1 Frise de suivi
- ✅ B4.2 Contacter le fournisseur
- ✅ B4.3 Réceptionner : conforme / partiel / non conforme
- ✅ B4.4 Facture PDF
- ✅ B4.5 Note sur 4 critères
- ✅ B4.6 Recommander
- ✅ B4.7 Signaler un problème (fonds bloqués)

### B5 Décrire un besoin

- ✅ B5.1 Désignation guidée par un référentiel
- ✅ B5.2 Plusieurs lignes / lots
- ✅ B5.3 Unités, nuances, certificats exigés
- ✅ B5.4 Ville, date limite, date de livraison
- ✅ B5.5 Plans et pièces jointes
- ✅ B5.6 Envoi ciblé à 5–8 fournisseurs
- ⏸ B5.7 Formule « Express » payante

### B6 Comparer et attribuer

- ✅ B6.1 Ouvrir la demande
- ✅ B6.2 Questions-réponses visibles de tous
- ✅ B6.3 Comparatif normalisé par lot
- ✅ B6.4 Pondération prix / délai / note
- ✅ B6.5 Attribuer par lot
- ✅ B6.6 Détail d'un devis
- ✅ B6.7 Export PDF pour le comité d'achat
- ✅ B6.8 Prolonger la date limite

### B7 Compte entreprise

- ⏸ B7.1 Inviter un collaborateur
- ⏸ B7.2 Plafonds et valideurs
- ⏸ B7.3 Listes d'achat
- ⏸ B7.4 Commander une liste
- ✅ B7.5 Onglet Factures filtrable 🆕
- ✅ B7.6 Export comptable CSV / Excel 🆕
- ✅ B7.7 NIU / RCCM sur les factures 🆕

### B8 Messagerie

- ✅ B8.1 Fil rattaché au produit / devis / commande
- ✅ B8.2 Envoi avec détection des coordonnées
- ✅ B8.3 Pièces jointes (avec l'équipe AfriSupply uniquement : un fichier peut porter des coordonnées)
- ✅ B8.4 Marquer comme résolu

### F1 Onboarding fournisseur

- ✅ F1.1 Profil entreprise
- ✅ F1.2 Pièces justificatives
- ✅ F1.3 Familles et capacités
- ✅ F1.4 Zones de livraison
- ✅ F1.5 Coordonnées de versement
- ✅ F1.6 Premier produit
- ✅ F1.7 « En vérification » + liste d'étapes

### F2 Publier ses produits

- ⏸ F2.1 Partir du référentiel produit
- ✅ F2.2 Norme et attributs
- ✅ F2.3 Prix HT, paliers, MOQ
- ✅ F2.4 Stock et délai
- ✅ F2.5 Photos
- ✅ F2.6 Fiches techniques PDF
- ✅ F2.7 Soumettre à la revue
- ✅ F2.8 Modifier stock / prix sans nouvelle revue
- ✅ F2.9 Liste « Mes produits »
- ✅ F2.10 Statuts honnêtes (en revue, refusé + motif)

### F3 Promotions et visibilité

- ✅ F3.1 Créer une promotion
- ✅ F3.2 Prix promo + dates (contrôle du prix d'origine)
- ✅ F3.3 Publier aux dates
- ⏸ F3.4 Mise en avant payante
- ⏸ F3.5 Paiement de l'emplacement
- ⏸ F3.6 Changer d'abonnement
- ⏸ F3.7 Souscrire

### F4 Répondre aux devis

- ✅ F4.1 Ouvrir la demande
- ✅ F4.2 Poser une question
- ✅ F4.3 Répondre par lot
- ✅ F4.4 Déclarer la conformité
- ✅ F4.5 Joindre les certificats
- ✅ F4.6 Envoyer / décliner avec motif

### F5 Exécuter une commande

- ✅ F5.1 Ouvrir la commande
- ✅ F5.2 Accepter (délai engagé)
- ✅ F5.3 Rupture partielle + remboursement auto
- ✅ F5.4 « Préparée » + certificats
- ✅ F5.5 Expédier (transporteur, suivi)
- ✅ F5.6 Livré avec code de réception
- ✅ F5.7 Alerte de retard

### F6 Finances et boutique

- ✅ F6.1 Onglet Finances (séquestré, à verser, versé)
- ✅ F6.2 Relevé mensuel PDF
- ✅ F6.3 Coordonnées de versement
- ✅ F6.4 Onglet Performance (vues, taux de gain)
- ✅ F6.5 Répondre aux avis
- ✅ F6.6 Personnaliser la boutique
- ✅ F6.7 Publier la boutique
- ✅ F6.8 Badges

### A1 Vérifier les fournisseurs

- ✅ A1.1 Ouvrir un dossier
- ✅ A1.2 Documents en lien sécurisé
- ✅ A1.3 Liste de contrôle RCCM / NIU
- ✅ A1.4 Approuver (« Vérifié »)
- ✅ A1.5 Refuser avec motif
- ✅ A1.6 Demander un complément
- ✅ A1.7 Fournisseur notifié

### A2 Modérer le catalogue

- ✅ A2.1 Fiche en revue (score, doublons)
- ✅ A2.2 Approuver
- ✅ A2.3 Rejeter avec motif
- ⏸ A2.4 Rattacher au référentiel
- ✅ A2.5 Onglet Signalements
- ✅ A2.6 Masquer un produit

### A3 Traiter un sourcing

- ✅ A3.1 Prendre en charge
- ✅ A3.2 Planifier un appel
- ✅ A3.3 Compléter la fiche besoin
- ✅ A3.4 Découper en lots
- ✅ A3.5 Sélectionner 5–8 fournisseurs
- ✅ A3.6 Consulter
- ✅ A3.7 Relancer à J+2
- ✅ A3.8 Normaliser et annoter le comparatif
- ✅ A3.9 Rédiger la recommandation
- ✅ A3.10 Publier à l'acheteur

### A4 Paiements et séquestre

- ✅ A4.1 Écarts de rapprochement
- ✅ A4.2 Résoudre un écart
- ✅ A4.3 Commandes payées / séquestre
- ✅ A4.4 Préparer un lot de reversement
- ✅ A4.5 1re signature
- ✅ A4.6 2e signature + ordres par API
- ✅ A4.7 Onglet remboursements

### A5 Arbitrer un litige

- ✅ A5.1 Ouvrir le litige
- ✅ A5.2 Médiation à trois
- ✅ A5.3 Décision motivée
- ✅ A5.4 Exécuter (remboursement / versement)

### A6 Piloter et paramétrer

- ✅ A6.1 Indicateurs (volume, revenu, liquidité RFQ)
- ✅ A6.2 Détail par famille / ville / période
- ✅ A6.3 Commission par famille
- ✅ A6.4 Publier la grille (préavis 30 j)
- ✅ A6.5 Familles et attributs
- ✅ A6.6 Alertes de contournement
- ✅ A6.7 Suspendre un utilisateur
- ✅ A6.8 Journal des actions admin

### U Clics universels

- ✅ U.1 Logo → accueil
- ✅ U.2 Recherche globale (produits, RFQ, commandes)
- ✅ U.3 Cloche notifications
- ✅ U.4 Tout marquer comme lu
- ✅ U.5 Messages
- ✅ U.6 Panier
- ✅ U.7 Menu profil
- ✅ U.8 FR / EN
- ✅ U.9 WhatsApp prérempli
- ✅ U.10 Retour / fil d'Ariane
- ✅ U.11 Annuler
- ✅ U.12 Enregistrer le brouillon
- ✅ U.13 Fermer
- ✅ U.14 Effacer les filtres
- ✅ U.15 Pagination
- ✅ U.16 Exporter
- ✅ U.17 Télécharger PDF
- ✅ U.18 Partager le lien
- ✅ U.19 Signaler (produit, message, avis)
- ✅ U.20 CGU / confidentialité / tarifs
- ✅ U.21 Choix des canaux de notification
