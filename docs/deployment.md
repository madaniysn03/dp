# Guide de déploiement

> **Rien n'est déployé à ce jour.** Ce guide décrit la cible et les étapes, sans supposer d'hébergeur. Créer des comptes chez un hébergeur ou chez Supabase, ou souscrire une offre payante, demande l'accord explicite du responsable du projet. Ce guide ne lance rien de tel.

## Architecture cible

| Composant | Rôle | Exigences |
|---|---|---|
| PostgreSQL 15+ (Supabase ou autre) | Données métier, RLS | Deux rôles : `cod_owner` (migrations, CLI) et `cod_app` (exécution, `NOBYPASSRLS`). TLS obligatoire. Sauvegardes (voir plus bas). |
| Supabase Auth (GoTrue) | Comptes pilotes, jetons JWT | Inscription publique **désactivée**. Confirmation email. Limites de débit revues. |
| API FastAPI (conteneur) | Calculs, imports, exports | Python 3.12, `APP_ENV=production`, HTTPS derrière un proxy, `--proxy-headers`. |
| Web Next.js | Interface | Node 22, `npm run build && npm start`, ou un hébergeur Next.js. |

Région : choisissez-la avec le responsable du traitement des données (voir [privacy-and-data.md](privacy-and-data.md)). Aucune donnée client final nominative n'est stockée, mais les données commerciales des marchands sont confidentielles.

## Variables d'environnement

Toutes sont documentées dans `.env.example`. En production :

- **Secrets** : `DB_*_PASSWORD`, `AUTH_JWT_SECRET` (si HS256), la clé `service_role`. Ils vont dans le gestionnaire de secrets de l'hébergeur, jamais dans le dépôt ni dans une image.
- `DATABASE_URL` : rôle `cod_app`, `sslmode=require`. `DATABASE_OWNER_URL` sert uniquement aux migrations et à la CLI, jamais au processus web.
- `AUTH_JWT_ISSUER` / `AUTH_JWT_AUDIENCE` / `AUTH_JWKS_URL` : ceux du projet Supabase.
- `CORS_ORIGINS` : l'origine HTTPS exacte du site web. L'API refuse de démarrer en production avec une origine HTTP.
- `APP_ENV=production` : active HSTS et désactive `/docs` et `/openapi.json`.
- Web : `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_AUTH_URL`, `NEXT_PUBLIC_AUTH_ANON_KEY`. Ces valeurs sont publiques par nature et finissent dans le navigateur.

## Première mise en place

1. **Base** : créez les rôles et les droits comme dans `infra/postgres/00-init.sh` : `REVOKE ALL ON SCHEMA public FROM PUBLIC`, `cod_app` sans `CREATE`. Sur Supabase, créez `cod_owner` et `cod_app` dans une base ou un schéma dédié ; ne réutilisez pas les rôles `postgres` ou `authenticated` pour l'API.
2. **Migrations** (avec le rôle propriétaire) :
   ```bash
   cd apps/api && DATABASE_OWNER_URL=... .venv/bin/alembic upgrade head
   ```
   Les migrations créent les politiques RLS et les droits de `cod_app` (dont l'accès INSERT seul à `leads`).
3. **API** :
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=<IP du proxy>
   ```
   Contrôles : `GET /health` (processus) et `GET /health/ready` (base joignable).
4. **Web** : `npm ci && npm run build && npm start`, avec les variables `NEXT_PUBLIC_*` fournies **au moment du build**.
5. **Démo publique** (facultatif) :
   ```bash
   python -m app.cli seed-public-demo
   ```
   Elle est entièrement fictive ; relancez la commande pour la rafraîchir.
6. **Comptes pilotes** :
   ```bash
   python -m app.cli create-pilot-user --email <email>
   ```
   Le mot de passe est saisi dans l'invite, ou lu sur l'entrée standard avec `--password-stdin`. Il n'est jamais passé en argument. Vous pouvez aussi créer le compte depuis le tableau de bord Supabase.

## Mise à jour

1. Sauvegarde manuelle (ou point de restauration) de la base.
2. `alembic upgrade head` avec le rôle propriétaire. Chaque migration a un `downgrade` testé par la suite de tests, qui recrée le schéma à chaque exécution.
3. Déploiement de l'API, puis du web. L'API reste compatible avec le web précédent pendant la bascule tant que les migrations ne font qu'ajouter.

## Sauvegardes et restauration

**Aucune sauvegarde n'est configurée aujourd'hui.** Elle n'est garantie qu'une fois réellement configurée **et** une restauration testée. Exigences à remplir avant d'accueillir un pilote réel :

- sauvegarde quotidienne automatique, conservée au moins 7 jours : PITR Supabase selon l'offre, ou `pg_dump` planifié vers un stockage distinct et chiffré ;
- **test de restauration** sur une base vierge, puis `alembic current` et un contrôle des totaux du tableau de bord d'une boutique de test. Notez la date du test et la durée de restauration ;
- la base d'authentification est sauvegardée avec la même politique.

Commande de secours manuelle (format personnalisé, compressé) :

```bash
pg_dump --format=custom --no-owner "$DATABASE_OWNER_URL" > cod-$(date +%F).dump
pg_restore --no-owner --dbname "$TARGET_URL" cod-AAAA-MM-JJ.dump
```

## Procédure d'incident

1. **Constater** : heure, symptôme, boutiques touchées. Les journaux API sont en JSON avec `request_id`, renvoyé à l'utilisateur dans `X-Request-Id`.
2. **Contenir** : en cas de suspicion de fuite, faites tourner les secrets (mot de passe `cod_app`, clé JWT ou `service_role`), révoquez les sessions Supabase et coupez la démo publique si elle est en cause.
3. **Corriger** puis **vérifier** avec la suite de tests et les parcours E2E sur un environnement de préproduction.
4. **Informer** les pilotes concernés, avec ce qui s'est passé, les données touchées et les actions faites. Selon la nature des données, une notification à l'autorité compétente (CNDP au Maroc) peut être requise : à faire valider par un juriste, ce document ne tranche pas.
5. **Tracer** : consignez l'incident et la correction dans le journal de `IMPLEMENTATION_PLAN.md` ou dans l'outil de suivi.

## Avant d'ouvrir aux pilotes

- [ ] Secrets uniques, hors dépôt ; `.env` absent des images.
- [ ] `APP_ENV=production`, HTTPS partout, `CORS_ORIGINS` exact.
- [ ] Inscription Supabase désactivée ; limites de débit d'authentification revues.
- [ ] Sauvegarde configurée **et** restauration testée (date notée).
- [ ] `pytest` et `npm run e2e` verts sur la préproduction.
- [ ] Mesure de performance relancée sur l'infrastructure cible (`RUN_PERF=1`, voir [performance.md](performance.md)).
- [ ] Points restants de [security.md](security.md) traités ou acceptés par écrit.
