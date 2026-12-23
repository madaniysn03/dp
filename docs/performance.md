# Mesures de performance

Mesure du 2026-12-23 — `RUN_PERF=1 .venv/bin/pytest tests/test_perf.py -s`.

## Environnement

- Machine : arm64, Darwin 24.6.0, Python 3.12.12
- PostgreSQL 17 (Docker local), API appelée en processus (TestClient, sans réseau), rôle applicatif + RLS
- Une seule requête à la fois (pas de test de charge concurrente)

## Jeu de données

Jeu fictif du générateur de démo, volume pilote : **9958 commandes** sur 60 jours (11430 lignes de commande), 9054 événements de livraison, 180 dépenses, 14 versements, 5274 allocations.

## Imports (aperçu + validation, pipeline réel)

| Fichier | Lignes | Durée |
|---|---:|---:|
| PRODUCTS | 8 | 0.0 s |
| ORDERS | 11430 | 5.1 s |
| DELIVERY | 9054 | 11.2 s |
| AD_SPEND | 180 | 0.0 s |
| SETTLEMENTS | 14 | 0.0 s |
| SETTLEMENT_ALLOCATIONS | 5274 | 4.1 s |

## Lectures (15 mesures après échauffement)

| Requête | Médiane | p95 |
|---|---:|---:|
| Tableau de bord, 30 jours | 1102 ms | 1560 ms |
| Tableau de bord, 60 jours (~10 000 commandes) | 1332 ms | 1399 ms |
| Commandes, tri par contribution (page 1/50) | 888 ms | 1052 ms |
| Produits | 1140 ms | 1261 ms |
| Livraison : transporteurs | 922 ms | 980 ms |
| Livraison : file à traiter | 856 ms | 864 ms |
| Trésorerie | 1106 ms | 1142 ms |
| Export CSV commandes | 926 ms | 1061 ms |

Objectif CDC : tableau de bord p95 < 2 s sur 10 000 commandes ; import de 10 000 lignes < 60 s.

Les calculs sont faits à la volée à chaque requête (aucun agrégat stocké). Au-delà de ce volume par période, prévoir des agrégats matérialisés avec invalidation à l'import.
