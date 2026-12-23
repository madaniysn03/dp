# COD Profit Tracker

Outil de pilotage de la rentabilité COD (paiement à la livraison) pour e-commerçants marocains.
**Statut : P0 complet en local (étapes 1 à 7), non déployé.** Voir [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) et le [rapport de tests](docs/test-report.md).

## Architecture

| Dossier | Rôle |
|---|---|
| `apps/api` | FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL. Règles métier pures dans `app/domain` |
| `apps/web` | Next.js 16 (App Router) · TypeScript · Tailwind v4 |
| `infra/postgres` | Initialisation des rôles et bases locales |
| `fixtures/` | Modèles CSV, jeux de démonstration synthétiques, résultats attendus |
| `docs/` | Règles de calcul, API, imports, déploiement, confidentialité |

- **Auth** : Supabase Auth (GoTrue). En local, seul le conteneur GoTrue tourne. L'API vérifie la signature, l'expiration, l'émetteur et l'audience de chaque JWT.
- **Isolation** : l'API utilise le rôle PostgreSQL `cod_app` (sans droits DDL) soumis à la RLS. Chaque requête est limitée à la boutique dont l'utilisateur est membre. Les clés étrangères composites empêchent toute référence entre boutiques.
- **Montants** : `NUMERIC(16,2)` en base, `Decimal` en Python, chaînes décimales dans l'API. Inconnu = `null`, jamais 0.

## Prérequis

- Docker Desktop (démarré)
- Python 3.12 (`python3.12`)
- Node.js 22 (voir `.nvmrc`)

## Installation locale

```bash
cp .env.example .env        # puis remplacer chaque valeur change-me (voir commentaires)
docker compose up -d        # PostgreSQL 17 + Supabase Auth (GoTrue)
```

API :

```bash
cd apps/api
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --port 8000 --reload
```

Web :

```bash
cd apps/web
cp .env.example .env.local
npm ci
npm run dev                  # http://localhost:3000
```

Documentation OpenAPI interactive (hors production) : http://localhost:8000/docs

## Créer un compte pilote

L'inscription publique est désactivée. L'exploitant crée chaque compte (mot de passe saisi masqué) :

```bash
cd apps/api && .venv/bin/python -m app.cli create-pilot-user --email pilote@exemple.ma
```

En production Supabase : définir `AUTH_ADMIN_URL=https://<projet>.supabase.co/auth/v1` et `AUTH_SERVICE_ROLE_KEY` (clé secrète, uniquement sur le poste de l'exploitant).

## Démonstration publique et demandes d'accès

La démo publique (`/demo`, sans connexion, lecture seule) lit l'unique boutique `is_public_demo`, chargée avec un jeu **entièrement fictif** par le pipeline d'import réel :

```bash
cd apps/api && .venv/bin/python -m app.cli seed-public-demo          # 60 jours avant aujourd'hui
cd apps/api && .venv/bin/python -m app.cli seed-public-demo --anchor 2026-12-21
```

Relancer la commande recharge la démo (mêmes données pour une même date). Les fichiers du jeu fictif sont dans `fixtures/demo/` (`python -m app.cli write-demo-fixtures`).

Les demandes d'accès pilote de la landing sont seulement enregistrées (aucun email n'est envoyé). Le rôle applicatif ne peut pas les relire ; l'exploitant les consulte avec le rôle propriétaire :

```bash
cd apps/api && .venv/bin/python -m app.cli list-leads --state NEW > leads.csv
```

Ces deux commandes exigent `DATABASE_OWNER_URL` ; elles ne passent jamais par l'API.

## Tests

```bash
cd apps/api && .venv/bin/pytest      # base cod_test du conteneur, rôle applicatif + RLS
cd apps/web && npm test && npm run lint && npm run typecheck
```

Les tests API recréent le schéma de `cod_test` (downgrade/upgrade Alembic) et vident les tables après chaque test.
Le test `live_auth` utilise le vrai GoTrue local ; il est ignoré si le service est arrêté.

Parcours de bout en bout et accessibilité (Playwright, avec le Chrome installé sur le poste, sans téléchargement de navigateur) :

```bash
cd apps/web && npm run e2e          # démarre API et web si besoin ; rapport HTML dans playwright-report/
```

La suite crée un compte de test éphémère dans le GoTrue **local** (refus si `AUTH_ADMIN_URL` n'est pas local), puis le supprime avec ses boutiques.

Mesure de performance (~10 000 commandes fictives, environ 3 minutes), qui réécrit `docs/performance.md` :

```bash
cd apps/api && RUN_PERF=1 .venv/bin/pytest tests/test_perf.py -s
```

## Documentation

| Document | Contenu |
|---|---|
| [docs/README.md](docs/README.md) | **Index de la documentation** |
| [docs/user-guide.md](docs/user-guide.md) | Guide utilisateur du marchand |
| [docs/business-rules.md](docs/business-rules.md) | Règles de calcul (résultat, trésorerie, complétude) |
| [docs/import-guide.md](docs/import-guide.md) | Formats d'import, colonnes, erreurs |
| [docs/api.md](docs/api.md) | Conventions et routes de l'API |
| [docs/security.md](docs/security.md) | Mesures en place, limites, reste à faire |
| [docs/privacy-and-data.md](docs/privacy-and-data.md) | Données collectées ou non, conservation |
| [docs/deployment.md](docs/deployment.md) | Déploiement, sauvegardes, incident |
| [docs/performance.md](docs/performance.md) | Mesures sur ~10 000 commandes |
| [docs/test-report.md](docs/test-report.md) | Résultats des tests, défauts trouvés |
| [docs/demo-guide.md](docs/demo-guide.md) | Script de démonstration (60–90 s) |
| [docs/first-client-guide.md](docs/first-client-guide.md) | Accompagnement du premier pilote |

## Limites actuelles

Voir la section « Journal » et « Limites connues » de [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
