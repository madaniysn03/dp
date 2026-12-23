# Jeu E2E — DONNÉES FICTIVES

Petit jeu calculé à la main pour les parcours Playwright. Tarifs par défaut de la boutique : emballage 5,00, commission 10,00, autres frais 0,00 (transport et retour : non renseignés).

| Commande | Statut | CA réalisé | Coût produit | Aller | Retour | Emb. | Comm. | Autres | Contribution |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E2E-1 | Livrée | 300,00 | 100,00 | 30,00 | 0,00 | 5,00 | 10,00 | 0,00 | **155,00** |
| E2E-2 | Refusée (marchandise récupérée) | 0,00 | 0,00 | 30,00 | 10,00 | 5,00 | n/a 0 | 0,00 | **−45,00** |
| E2E-3 | Livrée (2 × 250) | 500,00 | 200,00 | 30,00 | 0,00 | 5,00 | 10,00 | 0,00 | **255,00** |

- Contribution avant publicité : 155 − 45 + 255 = **365,00 DH** ; publicité 50,00 ⇒ après publicité **315,00 DH**.
- Correction (parcours 4) : E2E-2 marchandise perdue (quantité perdue 1) ⇒ coût produit 100 ⇒ −145,00 ; total **265,00** / **215,00**.
- Versement 270,00 alloué à E2E-1 (attendu 300 − 30 = 270) ⇒ E2E-1 « Rapproché », contribution inchangée.
- `commandes_invalide.csv` : date impossible (32/12/2026), refusée à l'aperçu.
