# COD Profit Tracker — Plan de réalisation (MVP P0)

Statut : **étapes 1–7 livrées (P0 complet en local, non déployé)**
Date : 21 décembre 2026
Source : cahier des charges v1.0 du 21/12/2026

## 1. État initial constaté

| Élément | Constat |
|---|---|
| Dépôt | Dossier `dp/` vide, pas de dépôt Git |
| Node.js | v20.13.1, npm 10.5 (pnpm via corepack non initialisé) |
| Python | 3.14.6 (pip 26), pas de `uv` |
| Docker | 29.1 installé, **démon arrêté** |
| PostgreSQL | Non installé localement (`psql` absent) |
| Supabase CLI | Absent |

Conséquence : PostgreSQL et l'authentification locale passeront par Docker (démon à démarrer).

## 2. Décisions d'architecture (proposées)

1. **Monorepo simple** `apps/web` (Next.js App Router, TypeScript, Tailwind, composants accessibles style shadcn/ui, Recharts, Lucide) + `apps/api` (FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, psycopg 3). Pas de microservices, pas de Redis/Celery, pas d'IA.
2. **Moteur de calcul pur** dans `apps/api/app/domain/profitability` : fonctions sans I/O, `Decimal` partout, `ROUND_HALF_UP` au centime, `None` = inconnu (jamais converti en 0). Le frontend n'effectue aucun calcul financier : il affiche les chaînes décimales de l'API.
3. **PostgreSQL** `NUMERIC(16,2)` pour les montants, UUID, timestamps UTC, regroupement par jour en `Africa/Casablanca`. KPI calculés à la demande depuis les données canoniques (pas de table d'agrégats).
4. **Auth** : JWT vérifiés côté API (signature, issuer, audience, expiration) + contrôle d'appartenance workspace/boutique à chaque requête. Fournisseur : Supabase Auth (voir décision D1). Pas de bypass utilisable en production.
5. **Isolation tenant** : chaque requête repository filtre par `store_id` issu de l'appartenance vérifiée ; tests négatifs cross-tenant sur toutes les familles de ressources. RLS Postgres en complément avec un rôle applicatif minimal (voir D3).
6. **Imports** : CSV UTF-8/BOM, `,` ou `;`, mapping guidé, brouillon d'import tokenisé et expirant, commit transactionnel par lot/groupe, idempotence par clés métier + checksum. Fichier brut supprimé après aperçu/commit. Traitement synchrone par lots ; job asynchrone persistant simple (table + thread worker) uniquement si les mesures montrent que 10 000 lignes dépassent ~60 s.
7. **Démo publique** : boutique `is_demo` figée, servie en lecture seule par `/public/demo/*`, chargée par un script de seed depuis `fixtures/demo`. Espace démo privé par utilisateur (onboarding) distinct et réinitialisable.
8. **Leads** : table minimale, validation serveur, rate limiting en mémoire par IP (suffisant pour une instance unique, limite documentée), pas d'envoi d'email simulé.
9. **Exports** : CSV avec neutralisation des formules (`=`, `+`, `-`, `@`, tab, CR) sur les cellules texte uniquement.
10. **Tests** : Pytest (unitaires moteur + intégration sur Postgres Docker), Vitest pour utilitaires front, Playwright pour les 10 parcours E2E.

## 3. Points de décision (validés le 21/12/2026 : options par défaut D1–D6)

| # | Question | Option proposée par défaut | Impact |
|---|---|---|---|
| D1 | Auth en local : Supabase CLI local (Docker, ~10 conteneurs) ou GoTrue seul dans docker-compose ? | **GoTrue (image Supabase Auth) seul dans docker-compose** : même API et mêmes JWT que Supabase en production, beaucoup plus léger. En production : projet Supabase. | Sécurité, simplicité locale |
| D2 | Comptes pilotes : création par l'exploitant uniquement (inscription publique désactivée) ? | **Oui** : script `create-pilot-user` + inscription désactivée | Accès contrôlé |
| D3 | RLS Postgres dès P0 ? | **Rôle DB applicatif sans superuser + filtrage systématique côté repositories + tests négatifs** ; RLS activée sur les tables métier avec `SET LOCAL app.store_id` par transaction | Sécurité, complexité modérée |
| D4 | Python 3.14 local vs 3.12 en production (Render) | **Python 3.12** (venv local `python3.12`), code compatible 3.12+ | Reproductibilité |
| D7 | Node 20 local | **Node 22** requis (`@supabase/auth-js` ≥ 2.121 exige Node 22) ; `.nvmrc` = 22 | Outillage |
| D5 | Démarrer le démon Docker | Nécessaire pour Postgres et l'auth locale | Bloquant pour l'intégration |
| D6 | Déploiement (Vercel / Render / Supabase) | **Non activé** : configs et guide préparés, aucun compte créé, aucune dépense | Coûts |

## 4. Étapes de réalisation

Chaque étape se termine par : tests exécutés, vérification desktop/mobile si UI, mise à jour de ce fichier.

### Étape 1 — Fondations ✅
- Init Git, `.gitignore`, `.env.example`, `docker-compose.yml` (postgres, auth, api, web).
- FastAPI squelette, config, logs structurés avec request_id, erreurs structurées, health check.
- Modèle de données complet (§8 du CDC) + migration Alembic initiale, contraintes CHECK, index.
- Vérification JWT + dépendance `current_member(store_id)`.
- Next.js squelette, design tokens (palette #F6F8FA / #172033 / #177C85, Inter, chiffres tabulaires).
- **Validation** : `docker compose up` démarre, migration reproductible, test d'isolation minimal.

### Étape 2 — Moteur de calcul ✅
- `domain/profitability` : statuts, revenus, coûts consommés, contribution, complétude, allocation au prorata (plus grands restes, départage par ID de ligne), indicateurs, simulateur seuil.
- `domain/reconciliation` : attendu COD, allocations, soldes, états.
- Tous les tests unitaires §13.1, dont le cas de référence 100 commandes → 3 680,00 DH.
- **Validation** : 100 % des cas contractuels au centime.

### Étape 3 — Imports
- Parsing CSV (encodage, séparateur, virgule décimale), mapping guidé, exclusion PII, dictionnaire de statuts.
- Commandes multi-lignes, catalogue/coûts, livraison, publicité, versements, allocations.
- Aperçu → commit transactionnel, idempotence, événements périmés, corrections manuelles protégées, rapport d'erreurs CSV.
- Modèles CSV dans `fixtures/csv_templates`, jeux de test et résultats attendus dans `fixtures/expected`.
- **Validation** : tests d'intégration §13.2 (import, réimport, conflits, limites).

### Étape 4 — API et UI cœur
- Endpoints dashboard, commandes, produits (dont apply-cost aperçu/confirmation), paramètres.
- Écrans : layout (sidebar, header période/état des données), dashboard, commandes + détail, produits + détail, assistant d'import.
- États chargement/vide/erreur/incomplet, filtres dans l'URL.
- **Validation** : valeurs du dashboard = valeurs moteur, rendu 360/768/1280/1440.

### Étape 5 — Opérations ✅
- Publicité (CRUD, couverture confirmée), livraison (KPI transporteurs, file de résolution), versements (allocations, soldes), rapports et exports CSV, page rapport imprimable.
- **Validation** : versement reçu → contribution inchangée ; pas de double compte.

### Étape 6 — Commercial ✅
- Landing, démo publique lecture seule, formulaire lead, login, onboarding (démo isolée / données réelles + checklist), paramètres, suppression de boutique.

### Étape 7 — Durcissement ✅
- Playwright (10 parcours), accessibilité (clavier, focus, contrastes), sécurité (CORS, rate limits, tailles, CSV injection), mesure de performance (10 000 commandes), documentation (`README`, `docs/*`, guides démo et premier client, rapport de tests, guide de déploiement).

## 5. Hypothèses retenues (option la plus simple)

- Une boutique active par espace ; rôle OWNER seul exposé dans l'UI.
- Cohorte = date de création source de la commande ; KPI = état courant.
- Frais transporteur combinés aller+retour : rangés dans `outbound_fee`, `return_fee = 0` explicitement, convention affichée au mapping.
- Clé de ligne dérivée pour une commande mono-ligne sans line_id : `{order_id}:1` ; multi-lignes sans line_id stable → rejet.
- Délai par défaut des colis non clôturés : 10 jours (paramétrable).
- Tarifs pilote (490 / 990 DH) uniquement dans le contenu de la landing, jamais dans la logique d'accès.

## 6. Hors périmètre P0 (rappel)

XLSX, connecteurs API (Shopify, YouCan, Meta, TikTok, transporteurs), invitations/rôles, multi-boutiques, PDF stylé, checkout/abonnement, IA, AR/EN, multi-devises, dark mode.

## 7. Journal

| Date | Étape | Résultat |
|---|---|---|
| 2026-12-21 | Inspection + plan | Dossier vide ; Docker arrêté ; plan rédigé, décisions D1–D6 en attente |
| 2026-12-21 | Étape 1 | Voir détail ci-dessous |
| 2026-12-21 | Étape 2 | Moteur pur + 54 tests de domaine ; voir détail ci-dessous |
| 2026-12-21 | Étape 3 | Imports CSV des 6 types, aperçu/validation idempotents, assistant web ; 102 tests |
| 2026-12-21 | Étape 4 | Tableau de bord, commandes, produits, paramètres (API + écrans) ; 114 tests |
| 2026-12-21 | Étape 5 | Publicité, livraison, trésorerie, exports CSV, rapport imprimable ; 121 tests |
| 2026-12-23 | Étape 6 | Landing, démo publique, leads, onboarding, espace démo privé, suppression de boutique ; 130 tests |
| 2026-12-23 | Étape 7 | Sécurité, performance, 10 parcours Playwright, accessibilité axe, documentation ; 157 tests API + 19 E2E ; 1 défaut financier critique corrigé |

### Étape 1 — détail

Livré :
- Git, `.gitignore`, `.env.example`, `docker-compose.yml` (PostgreSQL 17.12, GoTrue v2.199.0, inscription publique désactivée).
- Rôles DB : `cod_owner` (migrations), `cod_app` (runtime, DML seul, NOBYPASSRLS), bases `cod`, `cod_test`, `authdb`.
- 19 tables (§8) avec contraintes CHECK, clés métier uniques (dont `NULLS NOT DISTINCT` pour ad_spend), clés étrangères composites (parent_id, store_id) sur toutes les tables enfants.
- Migration RLS : politiques par boutique courante + appartenance ; démo publique lecture seule ; leads en écriture seule.
- API FastAPI : config validée, logs JSON avec request_id sans query string, erreurs structurées, health checks, vérification JWT HS256 + JWKS (ES256/RS256), `/me`, `GET/POST /stores`, `GET /stores/{id}`.
- CLI exploitant `create-pilot-user`.
- Web Next.js 16 : design tokens, connexion réelle, garde de session, shell responsive (sidebar + tiroir mobile), création de boutique, formatage MAD sans flottant (ROUND_HALF_UP).

Vérifié :
- `alembic upgrade → downgrade base → upgrade` reproductible ; `alembic check` sans dérive.
- Pytest : 27 tests (JWT expiré / mauvaise signature / alg none / mauvais aud, iss, rôle ; en-tête d'identité ignoré ; 404 inter-espaces ; RLS lecture, écriture, insertion, absence de contexte ; impossibilité de rejoindre un espace tiers ; DDL refusé ; leads illisibles ; démo publique non modifiable ; FK composite inter-boutiques ; contraintes monétaires ; parcours réel GoTrue).
- Vitest : 6 tests de formatage. ESLint et `tsc` propres.
- Navigateur : mauvais mot de passe refusé, connexion, validation du formulaire, création de boutique, rechargement avec session persistée ; 1280 px et 360 px sans débordement horizontal.

Limites connues à ce stade :
- Session stockée dans le localStorage (jeton Bearer, pas de cookie donc pas de CSRF) : exposée en cas de XSS. Mitigation prévue : CSP stricte à l'étape 7.
- Réinitialisation de mot de passe : pas de SMTP en local ; procédure exploitant à fournir (commande CLI) à l'étape 6.
- La page `/` est provisoire ; la landing commerciale arrive à l'étape 6.
- Pas encore de rate limiting (étape 6/7) ni de conteneur pour l'API et le web (exécution native en local).

### Étape 2 — détail

Livré (`apps/api/app/domain`, sans I/O) :
- `money.py` : Decimal, ROUND_HALF_UP, inconnu ≠ 0, ratios à 4 décimales, division par zéro → None.
- `period.py` : bornes inclusives et jour local Africa/Casablanca, décalage lu dans la base tz.
- `profitability/order.py` : CA potentiel et réalisé, coût produit consommé, frais par statut, contribution, complétude, anomalies.
- `profitability/allocation.py` et `lines.py` : répartition au centime par plus grands restes, déterministe.
- `profitability/summary.py` : agrégats boutique (§6.6), produits avec réconciliation, série quotidienne, segment sans publicité.
- `profitability/simulator.py` : seuil de rentabilité indicatif.
- `reconciliation/cod.py` : attendu, solde, états, contrôle des allocations.
- `docs/business-rules.md` et `fixtures/expected/reference_100_orders.json`.

Vérifié : 81 tests pytest (54 de domaine dont le cas des 100 commandes au centime, et tous les cas §13.1).

Décisions prises (à valider avec les pilotes) :
- **Applicabilité des frais par statut** : un frais non renseigné vaut 0 si le statut ne permet pas qu'il ait été engagé, et reste inconnu sinon. Voir `docs/business-rules.md` §4.
- **Remboursement des commandes livrées** : un remboursement absent rend le CA incomplet, comme l'exige le CDC. L'assistant d'import (étape 3) proposera une option **explicite et visible** « aucun remboursement si la colonne est vide », sans l'activer à l'insu de l'utilisateur.

Constat : la base tz du système (2026f) donne pour Africa/Casablanca UTC+0 en décembre 2026 et UTC+1 au printemps. Aucun décalage n'est codé en dur ; le paquet `tzdata` est ajouté en secours pour les serveurs.

### Étape 3 — détail

Livré :
- `app/domain/imports/` (pur) : lecture CSV (UTF-8/BOM, Windows-1252/ISO-8859-1 sur choix explicite, `;` ou `,`, 20 Mo / 50 000 lignes, fichiers binaires refusés), valeurs (montants MAD, virgule décimale sur option, autres devises refusées, dates ISO ou JJ/MM/AAAA — jamais MM/JJ), dictionnaire de statuts sans ambiguïté (« retourné » volontairement non associé), mapping guidé avec refus des colonnes personnelles, normalisation des 6 types par entité (une ligne invalide rejette toute la commande, jamais d'import partiel d'une commande).
- `app/services/imports/` : brouillon stocké sans PII (`import_staged_groups`, expiration 1 h), aperçu (créations / mises à jour / inchangés / rejets / avertissements), validation transactionnelle, idempotence par clés métier, événements de statut périmés ignorés, conflits de statut sans date signalés, corrections manuelles protégées (remplacement sur option explicite), cellule vide ou colonne absente ≠ effacement, invalidation des couvertures publicitaires confirmées, contrôle des allocations sous verrou.
- API : `analyze`, `preview`, `commit`, `cancel`, historique, détail, `errors.csv` (protégé contre l'injection de formules), modèles `GET /import-templates/{type}.csv` (`fixtures/csv_templates`).
- Web : page `/app/imports` — assistant en 4 étapes (fichier, colonnes, aperçu avec association des statuts inconnus et import partiel explicite, résultat) et historique avec rapport d'erreurs.
- `docs/import-guide.md`.

Vérifié :
- Pytest : 102 tests (dont 19 d'intégration import : parcours complet avec les modèles, réimport à l'identique sans aucun changement, frais de niveau commande comptés une fois en multi-lignes, événement périmé, conflit de statut, colonne manquante, correction manuelle, erreurs bloquantes et import partiel, encodages, virgule décimale, PII, fichiers invalides et trop gros, livraison introuvable/ambiguë, frais combinés, chevauchement publicité, versements en double, allocation excédentaire, accès inter-boutiques, brouillon expiré, staging sans colonnes non associées).
- Performance locale : 10 000 commandes importées en 5,7 s, réimport à l'identique en 7,5 s.
- Navigateur : import du modèle « commandes » de bout en bout ; 1280 px et 375 px sans débordement horizontal.

Limites connues :
- Option « aucun remboursement si la colonne est vide » : reportée à l'étape 4 sous forme de **paramètre de boutique explicite** (appliqué au calcul, pas à l'import) ; d'ici là, un remboursement vide reste inconnu.
- Livraisons/retours partiels non pris en charge (signalés `PARTIAL_FULFILLMENT_UNSUPPORTED`).
- Les coûts produits ne sont pas appliqués rétroactivement (avertissement `COST_NOT_RETROACTIVE`) ; l'application rétroactive avec aperçu arrive à l'étape 4.
- Le fichier est relu à l'étape d'analyse puis à l'aperçu ; la validation n'utilise que le brouillon serveur. Pas de limitation de débit sur les imports avant l'étape 7.

### Étape 4 — détail

Livré :
- Adaptateur base → moteur (`app/services/analytics/loader.py`) : tarifs par défaut figés appliqués selon le statut, corrections manuelles, remboursement « 0 présumé » sur paramètre explicite, couverture publicitaire jour par jour.
- API : `GET /dashboard` (agrégats, période précédente, série quotidienne, seuil indicatif, produits extrêmes, état des données), `GET /orders` (filtres statut / transporteur / recherche / incomplètes, tri, pagination), `GET|PATCH /orders/{id}` (détail avec provenance de chaque valeur, corrections protégées et auditées), `GET /products`, `GET|PATCH /products/{id}`, `apply-cost/preview|confirm`, `PATCH /stores/{id}`, `apply-defaults/preview|confirm`, `POST /ad-coverage` et invalidation, `GET /carriers`.
- Web : vue d'ensemble (alertes de données, confirmation des dépenses publicitaires, indicateurs avec « résultat complet indisponible » + provisoire partiel, graphique quotidien avec vue tableau, coûts, statuts, seuil), commandes + détail + correction, produits + détail + application de coût avec aperçu, paramètres + figer les tarifs. Période et filtres dans l'URL.

Vérifié :
- Pytest : 114 tests, dont 12 d'intégration étape 4 sur un jeu calculé à la main (contribution 400,00 → 320,00 DH après publicité, taux 0,3975), segment sans attribution publicitaire, rapprochement produits = boutique, corrections (validation, protection au réimport, audit), application de coût (empreinte périmée refusée, portée par période), tarifs figés non rétroactifs, remboursement présumé, couverture partielle, accès inter-boutiques (404), validation des périodes.
- Performance locale : tableau de bord sur 10 000 commandes en 1,2 s, liste triée en 0,8 s.
- Navigateur : parcours tableau de bord → produit → application de coût → paramètres → figer les tarifs → commande incomplète → correction ; 1024 px et 375 px sans débordement horizontal ; contribution affichée identique au calcul manuel (−45,00 DH pour le refus).

Limites connues :
- Calculs à la volée sur chaque requête (pas de cache) : suffisant jusqu'à ~10 000 commandes par période ; au-delà, agrégats matérialisés à prévoir.
- Les tarifs par défaut des transporteurs (table `carriers`) ne sont pas encore utilisés ; seuls ceux de la boutique s'appliquent.
- Pas de correction manuelle du statut d'une commande ni du coût unitaire d'une ligne isolée (passer par l'import ou l'application de coût).
- Comparaison avec la période précédente : valeur précédente affichée seulement si les deux périodes sont complètes, sans pourcentage de variation.

### Étape 5 — détail

Livré :
- API (`app/api/v1/ops.py`, services `app/services/ops/*`) :
  - publicité : `GET|POST /ad-spend`, `PATCH|DELETE /ad-spend/{id}` (saisie manuelle, SKU inconnu refusé, doublon et chevauchement agrégat/détail refusés, invalidation automatique de la couverture des jours touchés, audit) ;
  - livraison : `GET /delivery/carriers` (par transporteur, y compris « Sans transporteur » : statuts, en transit, expéditions sans nouvelles, taux de livraison/refus sur clôturées, frais aller moyen connu, frais transport, coût des refus/retours) et `GET /delivery/queue` (motifs : expédition sans nouvelles, statut inconnu, récupération inconnue, frais inconnus, remboursement inconnu, coût produit manquant) ;
  - trésorerie : `GET /cash` (attendu / reçu alloué / reste à recevoir par commande, états, versements de la période, non alloué total), `POST /settlements`, `GET /settlements/{id}`, `POST /settlements/{id}/allocations` (verrou sur le versement, plafond du disponible, correction négative avec note obligatoire, commande d'une autre boutique introuvable) ;
  - exports : `GET /exports/{orders|products|cash|settlements|ad-spend}.csv` (BOM UTF-8, « ; », préambule boutique/période, cellule vide = inconnu, protection contre l'injection de formules, aucune donnée client).
- Web : écrans Publicité (totaux par canal, confirmation/annulation de couverture avec historique, saisie, modification en ligne, suppression confirmée), Livraison (tableau transporteurs + file « À traiter » filtrable), Trésorerie (indicateurs séparés du résultat, saisie de versement, allocations dépliables, rapprochement filtré par état), Rapport (synthèse imprimable / PDF via le navigateur, exports CSV).

Vérifié :
- Pytest : 121 tests, dont 7 d'intégration étape 5 : **versement reçu puis alloué → CA, coûts et contribution strictement identiques**, états de rapprochement (COLLECTED vs ESTIMATED, PARTIEL après allocation), règles d'allocation, CRUD publicitaire et invalidation de couverture, KPI transporteurs et file, exports (injection neutralisée), isolation inter-boutiques.
- Navigateur : versement synthétique saisi, dépassement refusé, allocation → état « Partiel » ; rapport affichant la même contribution qu'avant le versement ; 1280 px et 375 px sans débordement horizontal (correctif appliqué au rapport).

Limites connues :
- Pas d'import de relevé de versements par l'écran Trésorerie autre que l'assistant d'import existant ; pas de rapprochement automatique (proposition de correspondances) : allocation manuelle commande par commande.
- Pas de suppression d'une allocation : on corrige par une allocation négative documentée (historique conservé).
- Listes plafonnées (1 000 dépenses, 500 rapprochements, 200 commandes dans la file) : l'export CSV donne la totalité.
- Le rapport imprimable s'appuie sur l'impression du navigateur (pas de génération PDF serveur).

### Étape 6 — détail

Livré :
- Jeu de démonstration **fictif et déterministe** (`app/services/demo/generator.py`) : 8 produits, 2 transporteurs fictifs, ~350 commandes sur 60 jours, livraisons, publicité, versements et allocations. Aucune donnée client. Chargé par le pipeline d'import réel (aperçu → validation), donc identique au comportement produit. Fichiers dans `fixtures/demo/`.
- Démo publique : `GET /public/demo` et `GET /public/demo/stores/{id}/…` (tableau de bord, commandes, produits, publicité, livraison, trésorerie). Ce sont les mêmes fonctions de route que l'espace connecté, avec un accès qui n'autorise que l'unique boutique `is_public_demo`, en lecture seule ; aucune route d'écriture n'existe. Débit limité (300 requêtes/min par adresse). La boutique est créée par `python -m app.cli seed-public-demo` (rôle propriétaire), jamais par l'API.
- Leads : `POST /public/leads`. Validation serveur, consentement obligatoire, champ piège anti-robot, 5 demandes/heure par adresse. Stockage minimal en insertion seule (le rôle applicatif ne peut pas relire). Aucun email simulé. Consultation par `python -m app.cli list-leads`.
- Espace démo privé : `POST /demo-store` crée un espace de travail et une boutique distincts de la boutique réelle, chargés du jeu fictif. `POST /stores/{id}/demo/reset` le remet à zéro.
- Suppression : `DELETE /stores/{id}` (propriétaire, nom saisi en confirmation). Elle est transactionnelle et efface les données métier, l'audit, la boutique, l'espace et les appartenances. La boutique démo publique ne peut pas être supprimée par l'API.
- Web :
  - landing (`/`) : accroche, aperçu calculé en direct sur la démo fictive, 3 étapes, bénéfices, offre pilote (tarifs indicatifs, contenu seulement), FAQ, formulaire de demande ;
  - `/demo` : bandeau permanent « fictif », période du jeu par défaut, vues partagées en lecture seule, liens vers les sections absentes neutralisés ;
  - `/onboarding` : démo ou données réelles, création de boutique avec tarifs par défaut facultatifs ;
  - sélecteur boutique réelle / démo et bandeau permanent dans l'espace démo ;
  - liste de démarrage de 5 imports avec modèles CSV sur le tableau de bord ;
  - paramètres : remise à zéro de la démo, confidentialité, suppression confirmée.

Vérifié :
- Pytest : 130 tests, dont 9 d'intégration étape 6 :
  - jeu fictif complet et déterministe ;
  - démo publique en lecture seule, sans accès à une boutique privée ;
  - démo indisponible (503) sans chargement ;
  - espace démo isolé de la boutique réelle et remise à zéro à l'identique ;
  - suppression sans orphelin dans 16 tables, confirmation obligatoire, refus pour un tiers ;
  - leads (validation, consentement, piège, débit limité, illisibles par le rôle applicatif).
- Vitest : 11 tests, dont la réécriture des liens de la démo.
- Navigateur, en 1280 px et 375 px sans débordement :
  - landing avec aperçu, `/demo` (vue d'ensemble, commandes, commande, produit, livraison, trésorerie) sans aucune action d'écriture ;
  - onboarding → espace démo → bandeau → remise à zéro (mêmes chiffres, résultat après publicité calculé) → retour à la boutique réelle (liste de démarrage) ;
  - demande d'accès (erreurs affichées, puis enregistrement lu par la CLI) ;
  - suppression de l'espace démo de test.

Limites connues :
- Limitation de débit en mémoire : valable pour une seule instance ; derrière un proxy, l'adresse cliente doit venir d'un proxy de confiance (`--proxy-headers`).
- Le jeu fictif de la démo publique est figé à sa date de chargement : relancer `seed-public-demo` pour le rafraîchir (tâche planifiée à prévoir en production).
- Pas d'interface d'administration des leads (CLI seulement) ni de changement d'état depuis l'application.
- La suppression est définitive et immédiate (pas de corbeille ni de délai de rétractation) ; les sauvegardes éventuelles de la base suivent leur propre durée de conservation, à documenter au déploiement.

### Étape 7 — détail

Livré :
- Sécurité API (`app/core/limits.py`, `app/core/rate_limit.py`) :
  - corps limités à 1 Mo (JSON) et 21 Mo (imports), y compris sans `Content-Length` ;
  - en-têtes de sécurité, `no-store` sur l'API, HSTS en production ;
  - débits limités sur les imports et exports (60 par 10 min et par utilisateur), en plus des leads et de la démo.
- Sécurité web : CSP, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS en production, `X-Powered-By` retiré.
- Pagination portée à 200 lignes au maximum (CDC).
- Performance : `tests/test_perf.py` (`RUN_PERF=1`) charge ~10 000 commandes fictives par le vrai pipeline d'import et écrit [docs/performance.md](docs/performance.md). Tableau de bord p95 1,4 s, import des commandes 5,1 s.
- Playwright (`apps/web/e2e`) :
  - les 10 parcours du CDC sur un compte local éphémère, avec un jeu fictif calculé à la main (recoupé par `test_e2e_dataset.py`) ;
  - audits axe-core WCAG 2.x A/AA sur 16 pages à 360, 768, 1280 et 1440 px ;
  - test clavier (lien d'évitement, focus visible, critère 2.5.8).
- Accessibilité : lien « Aller au contenu », contraste de l'accent, tableaux défilants focalisables, noms accessibles, liens dans le texte soulignés, cibles d'au moins 24 px, focus des champs date.
- Documentation : `docs/security.md`, `docs/deployment.md` (sauvegardes, incident), `docs/api.md`, `docs/demo-guide.md`, `docs/first-client-guide.md`, `docs/test-report.md`, README.

Défauts trouvés et corrigés :
- **Critique, financier** : avec le séparateur « , », un montant « 300.00 » était lu 30 000. La lecture des séparateurs est désormais stricte (sinon rejet explicite) et le défaut de l'assistant est « . », comme les modèles. Données locales vérifiées, aucune touchée.
- La page Imports visait toujours la boutique réelle, même avec la démo affichée : elle suit maintenant la boutique affichée et nomme la destination.
- Compte neuf : la création de la démo ramenait à l'onboarding (profil périmé conservé par Next.js) ; la redirection attend un profil rechargé.
- Démo privée : la comparaison « période précédente 0,00 » trompeuse est désactivée.

Vérifié :
- Pytest 157 (+1 mesure de performance à part).
- Vitest 11, tsc et ESLint sans erreur.
- Playwright 19/19.
- Détail : [docs/test-report.md](docs/test-report.md).

## 8. Limites connues du P0 (liste finale)

Produit :
- Import CSV seulement : pas de XLSX ni de connecteur (Shopify, YouCan, Meta, TikTok, transporteurs).
- Une boutique réelle par compte, rôle propriétaire seul, pas d'invitation.
- Pas de changement de mot de passe en libre-service ni d'interface d'administration des leads (CLI).
- Résultats calculés à la volée : au-delà d'environ 10 000 commandes par période, prévoir des agrégats matérialisés.
- La comparaison avec la période précédente affiche 0 quand aucune donnée n'a été importée pour cette période (boutique réelle) : l'absence d'import n'est pas distinguée d'une absence de ventes.
- Applicabilité des frais par statut et délai de clôture de 10 jours : conventions à valider avec les pilotes.

Sécurité et exploitation :
- Rien n'est déployé ; aucune sauvegarde n'est configurée, donc aucune n'est garantie tant qu'une restauration n'a pas été testée.
- Limitation de débit en mémoire, valable pour une seule instance.
- CSP web avec `'unsafe-inline'` pour les scripts (Next.js sans nonce).
- Limites de débit de l'authentification déléguées à Supabase, à revoir avant l'ouverture.
- Aucun audit de sécurité externe ; aucune conformité réglementaire revendiquée.

Tests :
- E2E sur Chrome seulement ; pas de test de charge concurrente.
- Accessibilité vérifiée par axe-core et le clavier ; pas d'audit avec lecteur d'écran ni de zoom à 400 %.
- Mesures de performance sur poste local, à refaire sur l'infrastructure cible.
