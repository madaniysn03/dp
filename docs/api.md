# API — conventions et routes

Base : `/api/v1`. Le schéma OpenAPI complet est servi hors production sur `http://localhost:8000/docs`.

## Conventions

- **Authentification** : `Authorization: Bearer <jeton Supabase>` sur toutes les routes, sauf `/public/*`, `/import-templates/*` et `/health*`.
- **Isolation** : `{store_id}` doit appartenir à l'utilisateur. Sinon la réponse est **404**, jamais 403, pour ne pas révéler l'existence de la boutique. La base l'impose aussi par RLS.
- **Montants** : chaînes décimales en MAD, toujours à 2 décimales (`"1234.50"`), jamais de nombres flottants. Les ratios sont aussi des chaînes.
- **Indicateurs** : `{"value": "…" | null, "complete": bool, "known_subtotal": "…" | null, "reason": "…" | null}`. Une valeur `null` signifie « inconnu », jamais zéro ; `known_subtotal` donne le partiel connu.
- **Périodes** : `start` et `end` au format `AAAA-MM-JJ`, bornes incluses, fuseau de la boutique (Africa/Casablanca).
- **Pagination** : `page` (à partir de 1) et `page_size`, 50 par défaut et 200 au maximum.
- **Erreurs** : `{"error": {"code", "message", "field_errors", "request_id"}}`. Messages en français, sans trace technique.

| Code HTTP | Codes fréquents |
|---|---|
| 401 | `UNAUTHENTICATED` (jeton absent, invalide ou expiré) |
| 404 | `NOT_FOUND` (y compris une ressource d'une autre boutique) |
| 409 | `NOT_DEMO`, `PREVIEW_STALE` (données modifiées depuis l'aperçu) |
| 410 | `DRAFT_EXPIRED` (aperçu d'import de plus d'une heure) |
| 413 | `PAYLOAD_TOO_LARGE` |
| 422 | `VALIDATION_ERROR`, `INVALID_FILE`, `CONFIRMATION_MISMATCH`, `CONSENT_REQUIRED` |
| 429 | `RATE_LIMITED` |

## Routes

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/me` | Profil et boutiques accessibles |
| GET, POST | `/stores` | Lister les boutiques ; créer la boutique réelle (une seule par compte) |
| GET, PATCH, DELETE | `/stores/{id}` | Lire ; modifier les paramètres et les tarifs par défaut ; supprimer (corps `{"confirm_name"}`) |
| POST | `/demo-store`, `/stores/{id}/demo/reset` | Espace de démonstration privé : créer, remettre à zéro |
| GET | `/import-templates/{type}.csv` | Modèle CSV (public) |
| POST | `/stores/{id}/imports/analyze` · `/preview` | Lecture du fichier et correspondance des colonnes ; aperçu sans écriture |
| POST | `/stores/{id}/imports/{batch}/commit` · `/cancel` | Valider ou abandonner l'aperçu |
| GET | `/stores/{id}/imports[/{batch}][/errors.csv]` | Historique, détail, rapport d'erreurs |
| GET | `/stores/{id}/dashboard` | Indicateurs de la période (`compare=false` pour ne pas comparer) |
| GET, PATCH | `/stores/{id}/orders[/{order}]` | Liste filtrable (`q`, `status`, `incomplete`, `sort`) ; détail ; correction manuelle tracée |
| GET, PATCH | `/stores/{id}/products[/{product}]` | Rentabilité par produit ; coût unitaire courant |
| POST | `/stores/{id}/products/{p}/apply-cost/preview` · `/confirm` | Appliquer un coût aux commandes existantes (empreinte anti-concurrence) |
| POST | `/stores/{id}/apply-defaults/preview` · `/confirm` | Figer les tarifs par défaut sur les commandes déjà importées |
| POST | `/stores/{id}/ad-coverage[/{c}/invalidate]` | Confirmer ou invalider la complétude des dépenses publicitaires |
| GET, POST, PATCH, DELETE | `/stores/{id}/ad-spend[/{s}]` | Dépenses publicitaires |
| GET | `/stores/{id}/carriers`, `/delivery/carriers`, `/delivery/queue` | Transporteurs, performance, colis à relancer |
| GET | `/stores/{id}/cash` | Encaissé, versé, dû par commande et par transporteur |
| POST, GET | `/stores/{id}/settlements[/{s}][/allocations]` | Versements et allocations (une allocation excédentaire est refusée) |
| GET | `/stores/{id}/exports/{kind}.csv` | Exports CSV : `orders`, `products`, `cash`, `settlements`, `ad-spend` (protégés contre l'injection CSV) |
| GET | `/public/demo`, `/public/demo/stores/{id}/…` | Démo publique fictive, lecture seule (12 routes GET) |
| POST | `/public/leads` | Demande d'accès pilote (consentement obligatoire, 5 par heure et par IP) |
| GET | `/health`, `/health/ready` | Vivacité, base joignable |

Limites de débit et de taille : voir [security.md](security.md).
