# Guide d'import CSV

## Principes
- **Aperçu avant validation.** Chaque fichier produit un brouillon (valable 1 h) avec le nombre de créations, mises à jour, lignes inchangées et rejets. Rien n'est écrit avant « Valider l'import ».
- **Réimport sans doublon.** Les clés métier (voir `fixtures/csv_templates/README.md`) rendent tout réimport idempotent : un fichier identique ne change rien.
- **Vide ≠ zéro.** Une cellule vide ou une colonne non associée ne modifie jamais une valeur existante. Un remboursement vide reste *inconnu*.
- **Pas de données personnelles.** Les colonnes de nom, téléphone, adresse ou e-mail sont détectées, ignorées et ne peuvent pas être associées. Un identifiant qui ressemble à un téléphone est refusé.
- **Entité entière ou rien.** Une ligne invalide rejette toute sa commande (toutes ses lignes). Avec des erreurs, la validation est bloquée sauf si vous cochez « importer uniquement les entités valides ».

## Formats acceptés
- CSV UTF-8 (avec ou sans BOM) ; Windows-1252 / ISO-8859-1 sur choix explicite.
- Séparateur `;` ou `,` (détecté sur l'en-tête). 20 Mo et 50 000 lignes maximum.
- Montants en MAD : `249.50`, `1,249.50` (séparateur « . », par défaut), `249,50` et `1.249,50` (option virgule), `1 249,50 DH`. Toute autre devise est refusée.
  Un séparateur de milliers n'est accepté qu'entre des groupes de 3 chiffres : `300.00` lu avec l'option virgule est **refusé** (« Point décimal détecté »), jamais réinterprété en 30 000.
- Dates `AAAA-MM-JJ[ HH:MM]` ou `JJ/MM/AAAA[ HH:MM]`, heure locale de la boutique (Africa/Casablanca). Le format MM/JJ n'est jamais deviné.

## Statuts
Les libellés non ambigus (livrée, refusée, annulée, expédiée…) sont reconnus. Les autres (dont « retourné », qui peut signifier refus ou retour après livraison) sont signalés à l'aperçu : associez-les explicitement, sinon la commande est importée au statut **inconnu**.
Un statut plus ancien que celui enregistré (date d'événement) est ignoré ; sans date, un statut incompatible est signalé et non appliqué.

## Ordre conseillé
1. Commandes — 2. Coûts produits — 3. Livraison — 4. Publicité — 5. Versements — 6. Allocations.
Les coûts produits s'appliquent aux **nouvelles** commandes ; les commandes existantes gardent leur coût figé (application rétroactive avec aperçu : étape 4).

## Codes d'erreur fréquents
| Code | Signification | Action |
|---|---|---|
| `INVALID_DATE` / `INVALID_MONEY` / `INVALID_QUANTITY` | Valeur illisible | Corriger la cellule ou l'option de format |
| `INVALID_CURRENCY` | Montant dans une autre devise | Convertir en MAD avant import |
| `DUPLICATE_CONFLICT` | Même entité avec des valeurs contradictoires | Dédoublonner le fichier |
| `UNMATCHED_ORDER` / `AMBIGUOUS_TRACKING` | Commande introuvable ou n° de suivi partagé | Importer les commandes d'abord, ou fournir l'ID commande |
| `STALE_EVENT` / `STATUS_CONFLICT` | Statut plus ancien ou incompatible | Vérifier l'export ; fournir la date de statut |
| `MANUAL_OVERRIDE_CONFLICT` | Valeur corrigée à la main | Conserver, ou cocher le remplacement |
| `AGGREGATE_DETAIL_OVERLAP` | Total campagne et détail SKU le même jour | Garder un seul niveau |
| `ALLOCATION_EXCEEDS_SETTLEMENT` | Allocations > montant reçu | Corriger les montants |

Le rapport complet est téléchargeable en CSV (cellules protégées contre l'injection de formules).
