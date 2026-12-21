# Modèles CSV (contractuels)

Données **synthétiques**. Séparateur `;`, décimales `,`, encodage UTF-8. Les en-têtes de ces modèles sont
reconnus automatiquement ; d'autres en-têtes peuvent être associés dans l'assistant d'import.

| Fichier | Type d'import | Clé d'idempotence |
|---|---|---|
| `commandes.csv` | Commandes (une ligne par article) | source + order_id ; ligne : order_line_id (sinon `sku:<SKU>`) |
| `couts_produits.csv` | Catalogue / coûts | sku |
| `livraison.csv` | Livraison | source + order_id, ou tracking_id unique |
| `depenses_publicitaires.csv` | Dépenses publicitaires | date + canal + campagne + sku + référence |
| `versements.csv` | Versements transporteur | transporteur + référence |
| `allocations_versements.csv` | Allocations de versements | versement + référence d'allocation (sinon `source:order_id`) |

Ordre recommandé : commandes → coûts produits → livraison → publicité → versements → allocations.
Aucune colonne de nom, téléphone ou adresse client : ces colonnes sont refusées.
