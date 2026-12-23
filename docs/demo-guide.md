# Guide de démonstration (60–90 secondes)

Support : la **démo publique** (`/demo`), entièrement fictive et en lecture seule, ou l'**espace de démonstration privé** d'un compte pilote, modifiable puis remis à zéro depuis Paramètres. N'utilisez jamais les données d'un vrai marchand en démonstration.

Avant de commencer, ouvrez `/demo` dans un onglet et vérifiez que la bannière « Démonstration — … entièrement fictifs » est visible. Les montants dépendent de la date de génération (`seed-public-demo`) : citez ceux qui s'affichent, pas ceux de ce guide.

Une version enregistrée avec voix off (98 s) est disponible dans [media/](media/README.md).

## Script

| Temps | Écran | Ce que vous dites |
|---|---|---|
| 0–10 s | Accueil `/` | « Vous vendez en paiement à la livraison. Votre chiffre d'affaires ne dit pas si vous gagnez de l'argent : refus, retours, transport et publicité le mangent. » |
| 10–30 s | `/demo`, tableau de bord | « Voici une boutique fictive sur 60 jours. En haut, le **CA réellement livré**, puis la **contribution avant et après publicité**. C'est le résultat opérationnel, séparé de l'argent réellement reçu. » Montrez la ligne « Données à compléter » : « Quand une information manque, l'outil le dit ; il ne la remplace jamais par zéro. » |
| 30–45 s | Commandes → une commande refusée | « Chaque commande a son détail : prix, coût produit, transport aller et retour, emballage, commission. Une commande refusée coûte de l'argent, et on voit combien. » |
| 45–60 s | Produits | « Par produit : ce qui rapporte, ce qui perd une fois les refus comptés. Le produit le plus vendu n'est pas toujours le plus rentable. » |
| 60–75 s | Trésorerie | « Ici, l'argent : ce que les transporteurs ont encaissé, ce qu'ils vous ont versé, ce qui reste dû. Une commande livrée mais pas encore versée est visible. » |
| 75–90 s | Accueil, formulaire « Accès pilote » | « Pour vos propres chiffres : vous importez vos exports CSV (boutique, transporteur, publicité). Demandez un accès pilote ici. » |

## Questions fréquentes pendant la démo

- **« Il faut tout ressaisir ? »** Non : import des fichiers CSV existants, avec un aperçu avant validation et un rapport d'erreurs ligne par ligne. Les modèles sont téléchargeables.
- **« Vous voyez mes clients ? »** Non. Les noms, téléphones et adresses ne sont pas importés (voir [privacy-and-data.md](privacy-and-data.md)).
- **« Connexion directe à Shopify / au transporteur ? »** Pas dans cette version : import CSV seulement.
- **« Combien ça coûte ? »** Les tarifs pilotes affichés sur l'accueil sont **indicatifs** ; rien n'est facturé pendant le pilote sans accord écrit.

## À ne pas faire

- Promettre une précision ou un gain chiffré (« +20 % de marge ») : l'outil mesure, il ne garantit rien.
- Présenter la démo comme les données d'un vrai marchand.
- Évoquer une conformité réglementaire ou une certification : aucune n'a été obtenue.
