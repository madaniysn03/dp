# Règles de calcul — COD Profit Tracker

Ce document décrit les règles **implémentées** dans `apps/api/app/domain` (fonctions pures, testées
dans `apps/api/tests/domain`). Le frontend n'effectue aucun calcul financier.

> Résultat opérationnel estimé **avant charges fixes et fiscalité**. Ce n'est ni un bénéfice comptable
> ni une marge fiscale.

## 1. Conventions

| Sujet | Règle |
|---|---|
| Devise | MAD uniquement (P0) |
| Montants | `NUMERIC(16,2)` / `Decimal`, arrondi au centime **ROUND_HALF_UP**. Les `float` sont refusés |
| Ratios | `Decimal` à 4 décimales, ROUND_HALF_UP (`0.2111` = 21,11 %) |
| Inconnu | `None` / `null`, affiché « — ». Jamais converti en 0 |
| Nul confirmé | `0` : coût connu égal à zéro ou explicitement non applicable |
| Division par zéro | résultat `null` avec la raison `ZERO_OR_EMPTY_DENOMINATOR`. Jamais Infinity ni NaN |
| API | montants et ratios en chaînes décimales |
| Dates | stockées en UTC ; jours calculés dans le fuseau de la boutique (`Africa/Casablanca`) |
| Période | début et fin inclusifs dans l'interface ; `[début 00:00 local, lendemain de la fin 00:00 local[` côté backend |
| Décalage UTC | jamais codé en dur : il est lu dans la base tz (le Maroc change de décalage pendant le Ramadan) |

## 2. Statuts

| Statut | CA reconnu | Coût produit consommé |
|---|---|---|
| NEW, CONFIRMED, SHIPPED, CANCELLED | 0 | 0, sauf perte documentée (`lost_quantity × coût`) |
| DELIVERED | montant dû − remboursement connu | `quantité × coût snapshot` |
| REFUSED | 0 | `lost_quantity × coût` ; `lost_quantity` inconnue ⇒ incomplet |
| RETURNED | montant dû − remboursement connu | `lost_quantity × coût` ; inconnue ⇒ incomplet |
| UNKNOWN | indéterminé (anomalie `UNKNOWN_STATUS`) | indéterminé |

- Un statut inconnu n'est jamais traité comme un refus.
- `0 × coût inconnu = 0 connu` : un colis refusé entièrement revendable a un coût produit nul, même si le coût unitaire est absent.

## 3. Revenus

```
line_gross       = quantity × unit_sale_price
line_net         = line_gross − line_discount
potential_amount = Σ line_net − order_discount + customer_shipping_charge
realized_net     = potential_amount − refund_amount   (DELIVERED / RETURNED, remboursement connu, 0 inclus)
```

- Pour DELIVERED et RETURNED, un remboursement **inconnu** rend le CA réalisé incomplet : il n'est jamais supposé nul.
- Un remboursement supérieur au montant dû donne l'anomalie `REFUND_EXCEEDS_DUE` et un CA indéterminé.
- Un CA potentiel négatif (remise de commande trop élevée) est rejeté (`INVALID_MONEY`).

## 4. Coûts directs et contribution

```
order_direct_cost = product_cost_consumed + outbound_fee + return_fee
                  + packaging_fee + commission + other_variable_cost
contribution_before_ads = realized_net − order_direct_cost
store_contribution_after_ads = Σ contribution_before_ads − Σ ad_spend(période)
```

### Applicabilité des frais par statut (convention à valider avec les pilotes)

Un frais **non renseigné** vaut :
- **inconnu**, si le statut est l'un de ceux où il peut avoir été engagé ;
- **0, non applicable**, sinon.

Une valeur renseignée est toujours prise en compte, quel que soit le statut.

| Frais | Peut être engagé pour |
|---|---|
| outbound_fee (aller) | SHIPPED, DELIVERED, REFUSED, RETURNED, UNKNOWN |
| return_fee (supplément refus/retour) | REFUSED, RETURNED, UNKNOWN |
| packaging_fee | SHIPPED, DELIVERED, REFUSED, RETURNED, UNKNOWN |
| commission (COD) | DELIVERED, RETURNED, UNKNOWN |
| other_variable_cost | SHIPPED, DELIVERED, REFUSED, RETURNED, UNKNOWN |

Exemples :
- Une commande livrée n'a pas besoin d'un supplément retour saisi.
- Une commande annulée avant expédition sans frais documentés coûte 0.

**Frais combinés** : si le transporteur facture un seul montant pour l'aller et le retour, ce montant est rangé une seule fois dans `outbound_fee`, et `return_fee` vaut 0 explicitement.

### Complétude

- Un élément critique manquant (CA, statut, coût) rend la contribution de la commande `null`. `missing` liste les champs en cause et `known_direct_cost` donne la somme des coûts connus.
- Agrégat : la valeur totale est `null` dès qu'une commande est incomplète. Sont alors fournis le `known_subtotal` (chiffre provisoire **partiel**), le nombre de commandes incomplètes et la raison `INCOMPLETE_ORDERS`.

### Valeurs par défaut et corrections (adaptateur base → moteur)

Ordre de résolution d'un frais, du plus fort au plus faible :
1. valeur présente sur la commande : import transporteur ou **correction manuelle** (protégée contre l'écrasement par un import) ;
2. **tarif par défaut de la boutique figé à la création de la commande** (`order_costs.provenance.defaults`), appliqué seulement si le statut permet que le frais ait été engagé ; jamais pour un statut inconnu ;
3. sinon la règle d'applicabilité ci-dessus : 0 « non applicable » ou inconnu.

- Modifier les tarifs de la boutique ne change **aucune** commande existante. L'action « Figer les tarifs sur les commandes déjà importées » (aperçu puis confirmation) complète uniquement les tarifs absents ; elle ne remplace jamais une valeur connue ni un tarif déjà figé.
- Les 5 frais ont un tarif par défaut possible, dont « autres frais variables » (sinon toute commande expédiée resterait incomplète).
- Corriger un frais à « vide » le rend explicitement inconnu, même si un tarif par défaut était figé.
- **Remboursement d'une commande livrée laissé vide** : inconnu par défaut. Le paramètre de boutique `assume_no_refund_when_blank` (désactivé par défaut, choix explicite) le traite comme 0 ; la valeur est alors affichée « 0 présumé ». Les commandes retournées ne sont jamais concernées.
- **Coût produit** : le coût courant d'un produit s'applique aux nouvelles commandes. L'application aux commandes existantes est une action explicite avec aperçu de l'impact et empreinte anti-concurrence (`PREVIEW_STALE` si les données ont changé) ; elle ignore les coûts de ligne corrigés à la main.

## 5. Publicité

| Couverture de la période | Effet |
|---|---|
| `CONFIRMED_COMPLETE` | dépenses importées = total de la période |
| `CONFIRMED_NONE` | aucune dépense, confirmé (des dépenses > 0 ⇒ avertissement `AD_COVERAGE_CONFLICT`, résultat incomplet) |
| `UNCONFIRMED` | résultat après publicité incomplet, **même si 0 est importé** (`AD_COVERAGE_UNCONFIRMED`) |

- Une dépense sans SKU est « non allouée ». Elle est comptée une seule fois, au niveau boutique.
- Segment filtré par statut ou transporteur : les indicateurs après publicité sont masqués (`SEGMENT_WITHOUT_AD_ATTRIBUTION`). Toute la publicité n'est jamais soustraite à un segment.
- Aucune répartition automatique de la publicité par ratio. Aucun CAC.
- Une période n'est confirmée que si **chaque jour** est couvert par une confirmation valide. Un import qui modifie des dépenses d'une période confirmée invalide la confirmation. « Aucune dépense » est refusé s'il existe des dépenses sur la période.

- Toute création, modification ou suppression d'une dépense invalide la confirmation d'exhaustivité des jours concernés ; il faut reconfirmer.
- Une dépense saisie avec un SKU doit viser un produit existant ; une même campagne ne peut pas avoir à la fois une ligne agrégée et des lignes par SKU le même jour.

## 6. Répartition par produit

- Remise de commande, livraison facturée, remboursement et frais directs communs sont répartis au prorata des montants nets de ligne. Si tous les nets sont nuls, on utilise les quantités ; sinon la commande est rejetée.
- Arrondi au centime par la méthode des **plus grands restes**. À reste égal, l'identifiant de ligne croissant l'emporte. La somme répartie est exacte.
- Le coût produit est propre à chaque ligne et n'est pas réparti.
- La publicité rattachée à un SKU n'est soustraite qu'à ce SKU.
- Contrôle : `Σ contributions produits après publicité affectée − publicité non allouée = contribution boutique` (si tout est complet et sans filtre produit).
- Taux de livraison par SKU : commandes contenant le SKU. Une commande multi-SKU compte pour chacun de ses SKU.

## 7. Indicateurs

| Indicateur | Calcul |
|---|---|
| Commandes créées | nombre de commandes de la cohorte |
| CA potentiel | Σ montants dus, hors CANCELLED |
| CA réalisé net | Σ CA reconnus (pas les encaissements) |
| Taux de contribution | contribution après publicité / CA réalisé |
| Taux de livraison clôturé | (DELIVERED + RETURNED) / (DELIVERED + RETURNED + REFUSED) |
| Taux de refus clôturé | REFUSED / même dénominateur |
| Taux de retour après livraison | RETURNED / (DELIVERED + RETURNED) |
| Taux de livraison net conservé | DELIVERED / (DELIVERED + RETURNED + REFUSED) |
| Panier moyen réalisé | CA réalisé / (DELIVERED + RETURNED) |
| Coût publicitaire / commande livrée | dépenses / (DELIVERED + RETURNED) — blended, indicatif |
| Ratio CA / pub | CA réalisé / dépenses — indicatif, non attribué |
| Coût des refus et retours | Σ coûts directs des REFUSED et RETURNED, ventilés |

- Les commandes en cours (NEW, CONFIRMED, SHIPPED) sont exclues des taux clôturés. L'avertissement `OPEN_ORDERS_IN_COHORT` signale une cohorte encore immature.
- Les dépenses publicitaires du jour sont affichées séparément dans la série quotidienne.

## 8. Seuil de rentabilité (simulateur)

À volume, prix, coûts et taux de livraison constants :
- budget publicitaire maximal théorique = contribution avant publicité ;
- si cette contribution est ≤ 0 : « Aucun budget publicitaire positif ne permet l'équilibre dans ce scénario » ;
- ratio minimal CA / pub = CA réalisé / budget maximal ;
- non calculable si des revenus ou des coûts sont incomplets.

Il n'y a aucune recommandation automatique de dépense.

## 9. Trésorerie COD (séparée du résultat)

| Base de l'attendu | Calcul |
|---|---|
| `OVERRIDE` | montant attendu saisi explicitement |
| `COLLECTED` | montant collecté connu − frais retenus − autres retenues documentées |
| `ESTIMATED` | montant dû d'une commande livrée ou retournée, et/ou frais retenus inconnus (signalé) |
| `UNKNOWN` | statut inconnu sans collecte connue |

- `solde = attendu − reçu alloué`.
- États : `NON_RAPPROCHE` (rien reçu), `PARTIEL`, `RAPPROCHE` (solde nul), `ECART` (solde négatif : à investiguer, jamais effacé), `INCONNU`.
- Les frais retenus par le transporteur réduisent l'attendu mais ne sont **pas** une seconde charge de résultat.
- Un remboursement versé séparément au client n'est pas déduit de l'attendu sans preuve d'une retenue.
- Une allocation ne peut pas dépasser le montant disponible du versement. Un montant négatif n'est admis que comme correction documentée.
- Recevoir un versement ne modifie jamais la contribution.
- Une allocation n'est jamais supprimée : une erreur se corrige par une allocation négative marquée « correction » avec une note.
- Le transporteur d'un versement est reconnu sans tenir compte de la casse ; un nouveau nom crée un transporteur.
- Les exports CSV laissent vide une valeur inconnue (jamais 0) et préfixent d'une apostrophe toute cellule commençant par `=`, `+`, `-`, `@`, tabulation ou retour chariot.

## 10. Cas de référence

`fixtures/expected/reference_100_orders.json` : 100 commandes de 249 DH → contribution après publicité **3 680,00 DH**, taux de contribution 21,11 %, taux de livraison clôturé 70 %, ratio CA / pub 4,36×.
