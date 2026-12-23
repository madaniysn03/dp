# Sécurité — état du P0

Ce document décrit ce qui est **réellement en place** et testé, puis ce qui reste à faire avant une exploitation en production. Il ne revendique aucune conformité réglementaire (loi 09-08, RGPD, ISO…) : aucun audit n'a été mené.

## Authentification et isolation

| Mesure | Où | Test |
|---|---|---|
| Jetons JWT vérifiés (signature, `iss`, `aud`, expiration) ; l'identité ne vient jamais d'un en-tête ou d'un paramètre | `app/core/auth.py` | `test_auth.py`, `test_security.py::test_identity_never_from_headers` |
| Inscription publique désactivée : comptes pilotes créés par l'exploitant | `docker-compose.yml` (`GOTRUE_DISABLE_SIGNUP`) | `test_auth.py` (live) |
| Row-Level Security PostgreSQL sur toutes les tables métier ; l'API tourne avec le rôle `cod_app` sans `BYPASSRLS` | migrations Alembic | `test_stores_isolation.py`, accès croisés dans `test_*` |
| Contrôle d'appartenance applicatif en plus de la RLS (défense en profondeur) | `app/api/deps.py` | accès croisé → 404 sur toutes les familles de ressources |
| Démo publique : 12 routes GET seulement, sur la seule boutique `is_public_demo` | `app/api/v1/public.py` | `test_commercial.py`, parcours E2E 7 |
| Suppression d'une boutique : confirmation par saisie du nom, purge complète, aucune donnée accessible ensuite | `app/services/lifecycle.py` | `test_commercial.py`, parcours E2E 9 |

## Entrées et sorties

| Mesure | Valeur | Test |
|---|---|---|
| Taille du corps JSON | 1 Mo → 413 `PAYLOAD_TOO_LARGE` (y compris envoi par blocs, sans `Content-Length`) | `test_security.py::test_json_body_size_limit` |
| Taille d'un fichier importé | 20 Mo (corps ≤ 21 Mo), 50 000 lignes | `test_security.py::test_upload_size_and_type`, `test_imports.py` |
| Type de fichier | CSV seulement (extension, type, contenu texte décodable) | `test_imports.py`, `test_security.py` |
| Injection CSV (`= + - @`, tabulation, retour chariot) | Préfixe `'` dans tous les exports, sauf montants et nombres reconnus | `test_operations.py`, `test_security.py::test_hostile_inputs_are_inert` |
| Injection SQL | Requêtes paramétrées SQLAlchemy uniquement ; recherche par préfixe avec échappement de `%` et `_` | `test_security.py::test_hostile_inputs_are_inert` |
| XSS | Données stockées telles quelles, échappées au rendu par React ; aucun `dangerouslySetInnerHTML` | revue + test ci-dessus |
| Montants | Décimaux exacts, jamais de flottant ; lecture CSV stricte des séparateurs (aucune réinterprétation ×100) | `tests/domain/test_money_parsing.py` |

## Limitation de débit (API)

| Flux | Limite | Clé |
|---|---|---|
| Demandes d'accès pilote (`POST /public/leads`) | 5 / heure | IP |
| Démo publique (lecture) | 300 / minute | IP |
| Imports (analyse, aperçu, validation) | 60 / 10 min | utilisateur |
| Exports CSV | 60 / 10 min | utilisateur |

Dépassement → 429 `RATE_LIMITED`, avec le délai d'attente indiqué dans le message. Testé dans `test_security.py` et `test_commercial.py`.

**Authentification** : les limites de connexion, de rafraîchissement de jeton et de réinitialisation de mot de passe sont celles du service d'authentification (GoTrue / Supabase Auth). En local, `GOTRUE_RATE_LIMIT_TOKEN_REFRESH` est fixé dans `docker-compose.yml`. En production, vérifiez et ajustez les limites dans la configuration Supabase (Auth → Rate Limits) : elles ne sont pas gérées par l'API.

**Limite connue** : les compteurs sont en mémoire, par processus. Avec plusieurs instances de l'API, chaque instance compte séparément. Il faut alors un stockage partagé (Redis, par exemple) ou une limite au niveau du proxy. Derrière un proxy, lancez uvicorn avec `--proxy-headers --forwarded-allow-ips=<IP du proxy>`, sinon toutes les requêtes semblent venir de la même IP.

## En-têtes HTTP

**API** (toutes les réponses) :
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`
- `Permissions-Policy`
- `Cache-Control: no-store` sur `/api/`, sauf `GET /public/demo` (informations publiques fictives, cache de 60 s)
- `Strict-Transport-Security` en production
- `X-Request-Id` (corrélation des journaux)

**Web** (`apps/web/next.config.ts`) :
- CSP `default-src 'self'` ; `connect-src` limité à l'API et au service d'authentification ; `frame-ancestors 'none'`, `object-src 'none'`, `form-action 'self'`
- `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`
- HSTS en production
- en-tête `X-Powered-By` retiré

**Limite connue** : la CSP web autorise `'unsafe-inline'` pour les scripts, car Next.js injecte des scripts d'hydratation en ligne. Passer à une CSP à nonce demande un rendu dynamique par requête : c'est prévu après le P0.

**CORS** : seules les origines de `CORS_ORIGINS` sont autorisées, sans cookies (`allow_credentials` désactivé, jeton Bearer). En production, les origines HTTP sont refusées au démarrage. Testé dans `test_security.py::test_cors_only_configured_origin`.

## Données personnelles

Voir [privacy-and-data.md](privacy-and-data.md). Les imports ignorent toute colonne nom, téléphone ou adresse des clients finaux. Les demandes d'accès pilote contiennent les coordonnées professionnelles du marchand (société, nom et email du contact, volume, message, consentement) ; elles sont lisibles uniquement par l'exploitant via la CLI.

## À faire avant la production

1. Secrets générés aléatoirement et stockés dans le gestionnaire de secrets de l'hébergeur ; aucune valeur de `.env.example` réutilisée.
2. Limites d'authentification Supabase revues ; MFA des comptes administrateurs Supabase et hébergeur.
3. Limitation de débit partagée si plusieurs instances ; `--proxy-headers` configuré.
4. Sauvegardes réellement configurées **et** restauration testée (voir [deployment.md](deployment.md)). Aucune sauvegarde n'est garantie tant que ce test n'a pas eu lieu.
5. Analyse des dépendances (`pip-audit`, `npm audit`) intégrée à la CI.
6. Test d'intrusion externe avant d'ouvrir l'accès au-delà des pilotes.
