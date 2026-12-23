# Guide utilisateur — COD Profit Tracker

Pour le marchand qui vend en paiement à la livraison (COD) au Maroc. Montants en dirhams (MAD), dates au fuseau Africa/Casablanca.

## L'essentiel en 4 idées

1. **Résultat ≠ trésorerie.** Le *résultat* dit si vos commandes rapportent : ventes livrées moins tous les coûts. La *trésorerie* dit où est votre argent : encaissé par le transporteur, versé, encore dû. L'outil les montre séparément.
2. **Inconnu n'est jamais zéro.** Un coût manquant n'est pas compté comme gratuit. L'indicateur affiche alors « — » avec un chiffre *provisoire partiel* et la raison.
3. **Vos fichiers, sans ressaisie.** Vous importez vos exports CSV (boutique, transporteur, publicité). Chaque import passe par un aperçu avant d'être validé. Le réimport ne crée pas de doublon.
4. **Aucune donnée de vos clients.** Noms, téléphones et adresses sont ignorés à l'import.

## Démarrer

### Se connecter
Les comptes sont ouverts par l'équipe pilote (demande d'accès sur la page d'accueil). Connectez-vous avec votre email professionnel. En cas d'oubli du mot de passe, contactez l'équipe qui vous a ouvert l'accès.

### Choisir son espace
À la première connexion, deux espaces vous sont proposés. Ils sont séparés, et rien ne passe de l'un à l'autre.
- **Boutique de démonstration** : environ 350 commandes fictives sur 60 jours. Vous pouvez tout essayer, puis la remettre à zéro (Paramètres → Espace de démonstration). Un bandeau jaune rappelle en permanence que vous y êtes.
- **Ma boutique** : vos vraies données. Indiquez le nom de la boutique et, si vous les connaissez, vos **tarifs par défaut** : transport aller, supplément retour ou refus, emballage, commission, autres frais variables. Laissés vides, ces frais restent « inconnus » tant qu'un import ne les fournit pas.

Quand vous avez les deux, le sélecteur en haut de l'écran permet de passer de l'une à l'autre.

## Importer ses données

Menu **Imports**. La destination (votre boutique ou la démo) est affichée en haut de la page.

Ordre conseillé :

| # | Type | Fichier | Contenu minimal |
|---|---|---|---|
| 1 | Commandes | export de la boutique, une ligne par article | n° de commande, date, statut, SKU, quantité, prix unitaire |
| 2 | Coûts produits | votre liste d'achats | SKU, coût unitaire |
| 3 | Livraison | export du transporteur | n° de commande, statut, frais aller et retour, montant encaissé |
| 4 | Dépenses publicitaires | export Meta, TikTok, Google… | date, canal, montant |
| 5 | Versements | virements reçus du transporteur | transporteur, référence, date, montant |
| 6 | Allocations de versements | détail d'un versement par commande | référence du versement, n° de commande, montant |

Pour chaque import :
1. Choisissez le type. Le lien « Télécharger le modèle CSV » donne le format attendu.
2. Déposez le fichier (CSV, 20 Mo et 50 000 lignes au maximum), puis **Lire le fichier**.
3. Vérifiez la **correspondance des colonnes** proposée et corrigez-la si besoin.
4. Lisez l'**aperçu** :
   - nombre de créations, mises à jour et lignes inchangées ;
   - **statuts à associer** : un statut inconnu de votre transporteur se range dans un statut standard ;
   - **lignes rejetées**, avec leur motif ; le rapport d'erreurs est téléchargeable en CSV.
5. **Valider l'import.** Si des lignes sont rejetées, corrigez le fichier, ou cochez l'import partiel en connaissance de cause.

**Options du fichier** (bloc « Format du fichier ») : séparateur décimal (`.` par défaut, `,` pour `249,50`), format des dates, encodage. Un mauvais séparateur est **refusé avec un message**, jamais réinterprété : `300.00` lu avec la virgule n'est pas pris pour 30 000.

Détail des colonnes et des erreurs : [import-guide.md](import-guide.md).

### Après l'import des coûts
Un coût produit s'applique aux **nouvelles** commandes. Pour les commandes déjà importées, ouvrez la fiche du produit → « Appliquer un coût aux commandes existantes » → **Voir l'impact** → **Confirmer l'application**. Les lignes corrigées à la main ne sont jamais touchées.

De même, après avoir renseigné des tarifs par défaut, **Paramètres → Commandes déjà importées** permet de les figer sur l'historique, avec un aperçu préalable.

## Lire ses chiffres

### Vue d'ensemble
- **Période** : 7, 30 ou 90 derniers jours, ce mois-ci, mois dernier, ou dates personnalisées (bornes incluses). Une commande est rattachée à sa **date de création** ; on affiche son statut actuel.
- **CA net réalisé** : ventes livrées, moins remises et remboursements.
- **Contribution avant publicité** : CA réalisé moins les coûts directs (produit consommé, transport aller et retour, emballage, commission, autres frais).
- **Dépenses publicitaires** et **Contribution après publicité** : la seconde n'est complète que si vous avez confirmé que les dépenses de la période sont complètes (« Oui, elles sont complètes »). Ne le confirmez que si c'est vrai.
- **Indicateurs** : taux de contribution, taux de livraison et de refus (sur les commandes clôturées), panier moyen, publicité par commande livrée, CA par dirham de publicité.
- **Données à compléter** : liens directs vers les commandes incomplètes, les produits sans coût et les colis sans nouvelles depuis plus de 10 jours.
- **Seuil de rentabilité indicatif** : le budget publicitaire maximal qui laisserait un résultat nul sur la période.

Un chiffre **« — »** avec « Provisoire partiel : X » veut dire que des éléments manquent : X est la partie connue, pas le total.

### Commandes
Liste filtrable : recherche par n° de commande ou de suivi, statut, commandes incomplètes, tri par contribution. La fiche d'une commande détaille ses lignes, ses coûts, sa contribution et l'historique de ses statuts.

**Corriger** permet de saisir un remboursement, un frais ou des unités perdues, avec un motif. Un champ vide signifie « inconnu » ; saisissez `0` pour un montant nul confirmé. Les corrections sont listées sur la fiche, datées, et **protégées** : un import ne les écrase pas sans votre accord.

### Produits
Rentabilité par produit sur la période : unités vendues et perdues, CA, coûts, contribution. La fiche produit permet de modifier le coût courant et de l'appliquer à l'historique.

### Publicité
Dépenses par jour, canal et campagne. Vous pouvez les saisir ou les corriger à la main. Le bloc **Exhaustivité de la période** sert à confirmer, ou à retirer, la complétude des dépenses.

### Livraison
- **Transporteurs** : volumes, taux de livraison et de refus, frais par transporteur.
- **À traiter** : colis expédiés sans nouvelles depuis plus de 10 jours, à relancer.

### Trésorerie
- **Versements reçus** sur la période, avec leur total.
- **Rapprochement par commande** : montant attendu (encaissé moins retenues), versé, solde. États possibles : *Rapproché*, *Partiel*, *Non rapproché*, *Écart*, *Inconnu*.
- Saisie manuelle d'un versement et de son allocation. Une allocation supérieure au montant restant est refusée.

Cette page ne modifie **jamais** le résultat : un versement en retard ne change pas la rentabilité, seulement votre argent disponible.

### Rapport
Synthèse imprimable de la période (bouton « Imprimer / PDF ») et **exports CSV** : commandes, produits, trésorerie, versements, publicité. Ils s'ouvrent dans Excel ou Google Sheets ; les cellules dangereuses (formules) sont neutralisées.

## Paramètres
- **Boutique** : nom et tarifs par défaut. Les modifier ne change pas les commandes existantes ; utilisez « Commandes déjà importées » pour les y appliquer.
- **Espace de démonstration** : remettre la démo à zéro.
- **Données et suppression** : exportez d'abord vos données (Rapport), puis supprimez la boutique en saisissant son nom. La suppression est **définitive et immédiate**.

## Questions fréquentes

**Pourquoi mon résultat après publicité est « — » ?** Soit les dépenses de la période ne sont pas confirmées complètes, soit des commandes sont incomplètes. Le message sous le chiffre indique la raison.

**Une commande refusée coûte-t-elle quelque chose ?** Oui : le transport aller, le supplément retour, l'emballage, et le produit s'il est perdu. Elle apparaît avec une contribution négative.

**Les chiffres des derniers jours bougent ?** Normal : les commandes récentes ne sont pas encore clôturées (livrées, refusées ou retournées). L'outil le signale.

**J'ai importé deux fois le même fichier.** Aucun doublon : le second import indique « Aucune modification ».

**Mes clients sont-ils visibles ?** Non. Voir [privacy-and-data.md](privacy-and-data.md).

## Glossaire

| Terme | Sens |
|---|---|
| COD | Paiement à la livraison : le transporteur encaisse, puis vous reverse |
| Clôturée | Commande dans un état final : livrée, refusée ou retournée (les taux de livraison et de refus ne comptent qu'elles) |
| Contribution | Ce que rapporte une commande après ses coûts directs |
| Coût figé | Coût d'achat enregistré sur la ligne de commande au moment où il est appliqué |
| Complétude publicitaire | Votre confirmation que toutes les dépenses de la période sont importées |
| Rapprochement | Comparaison entre ce que le transporteur doit et ce qu'il a versé |
| Provisoire partiel | Somme des éléments connus quand le total ne peut pas être calculé |
