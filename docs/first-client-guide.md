# Guide du premier client pilote

Pour l'exploitant qui accompagne un premier marchand, de la demande d'accès au premier résultat fiable. Comptez **une séance de 45 à 60 minutes** en visio ou sur place.

## 1. Avant la séance

1. Relisez la demande d'accès : `python -m app.cli list-leads --state NEW`. Elle contient la société, le nom et l'email du contact, le volume approximatif, le message éventuel et le consentement.
2. Créez le compte : `python -m app.cli create-pilot-user --email <email>`. Générez un mot de passe aléatoire et transmettez-le par un canal séparé de l'email d'invitation. Il n'y a pas encore de changement de mot de passe en libre-service : l'exploitant le change sur demande (tableau de bord Supabase).
3. Demandez au marchand de préparer, **sur une période de 30 jours déjà clôturée** (commandes livrées ou refusées depuis plus de 10 jours) :
   - l'export des commandes de sa boutique (une ligne par article) ;
   - la liste de ses coûts d'achat par SKU ;
   - l'export de son ou ses transporteurs (statuts, frais, montants encaissés) ;
   - ses dépenses publicitaires journalières (Meta, TikTok, Google…) ;
   - optionnel : les versements reçus des transporteurs et leur détail par commande.
4. Rappelez-lui de **retirer les colonnes nom, téléphone et adresse** des clients. L'outil les ignore de toute façon, mais moins il y a de données personnelles en circulation, mieux c'est.

## 2. Pendant la séance

1. **Démo (5 min)** : faites-lui manipuler l'espace de démonstration (Onboarding → « Créer l'espace de démonstration »). Il peut tout modifier puis remettre à zéro.
2. **Boutique réelle (5 min)** : Onboarding → « Créer ma boutique ». Saisissez avec lui les **tarifs par défaut** qu'il connaît (emballage, commission, autres frais variables). Un champ laissé vide reste « inconnu », jamais zéro.
3. **Imports (20 min)**, dans l'ordre : commandes → coûts produits → livraison → publicité → versements.
   - Vérifiez le **séparateur décimal** (options avancées) : « . » par défaut. Un mauvais choix est refusé, jamais réinterprété.
   - Lisez l'aperçu ensemble : statuts à associer, lignes rejetées (rapport CSV téléchargeable), doublons.
   - Après l'import des coûts, appliquez-les aux commandes existantes depuis la fiche produit (« Voir l'impact », puis confirmer).
4. **Complétude (5 min)** : sur le tableau de bord, confirmez que les dépenses publicitaires de la période sont complètes **seulement si c'est vrai**. Sinon, le résultat après publicité reste « partiel ».
5. **Lecture du résultat (10 min)** : contribution avant et après publicité, produits perdants, commandes incomplètes (lien « Données à compléter »), trésorerie due par transporteur.
6. **Vérification croisée** : prenez trois commandes au hasard et recalculez-les à la main avec lui (prix − coût produit − frais). C'est ce qui crée la confiance.

## 3. Après la séance

- Notez les écarts de format rencontrés (colonnes non reconnues, statuts exotiques) : ce sont les prochaines améliorations des modèles d'import.
- Fixez un point à J+7 avec les données de la semaine suivante (réimport : aucun doublon n'est créé).
- Notez le suivi de la demande d'accès. Il n'existe pas encore de commande pour changer son état (`CONTACTED`, `CONVERTED`) : faites-le par requête SQL avec le rôle propriétaire, ou dans votre outil de suivi.

## Points d'attention

- **Résultat ≠ trésorerie** : un bon résultat avec beaucoup d'argent dû par les transporteurs reste un risque de trésorerie. Montrez les deux.
- **Commandes non clôturées** : les résultats des 10 derniers jours évoluent encore ; l'outil l'indique.
- **Corrections manuelles** : elles sont protégées contre l'écrasement par les imports et tracées (motif, date).
- **Suppression** : le marchand peut supprimer sa boutique (Paramètres), avec une confirmation saisie. Proposez-lui d'exporter ses données avant.
