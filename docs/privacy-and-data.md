# Confidentialité et données

## Ce qui est conservé

| Donnée | Conservée | Détail |
|---|---|---|
| Commandes, lignes, statuts, frais, versements | Oui | Identifiants de commande et de suivi, montants, dates, canal, campagne. |
| Nom, téléphone, adresse des clients finaux | **Non** | Colonnes détectées à l'analyse et ignorées ; jamais mappables. |
| Fichier CSV importé | **Non** | Lu en mémoire ; seul un brouillon normalisé (sans colonnes personnelles) est gardé jusqu'à la validation ou 1 h. |
| Historique d'audit | Oui | Champs modifiés et valeurs métier ; jamais de donnée personnelle. |
| Demandes d'accès pilote | Oui | Entreprise, nom et email professionnels, boutique, volume, message facultatif, date de consentement. |

## Demandes d'accès pilote

- Collecte limitée aux coordonnées professionnelles nécessaires, avec consentement explicite à être recontacté.
- Aucun email automatique : la demande est enregistrée, l'exploitant la consulte avec `python -m app.cli list-leads` (rôle propriétaire de la base). L'API ne peut pas relire les demandes.
- Conservation proposée : 12 mois après le dernier échange, puis suppression manuelle (à valider par l'exploitant).

## Démonstration

- `/demo` et l'espace de démonstration privé n'utilisent que le jeu fictif de `fixtures/demo` (aucune personne, boutique ou société de transport réelle).
- L'espace démo privé est un espace de travail distinct : aucune donnée ne passe vers la boutique réelle.

## Export et suppression

- Exports CSV : Rapport (commandes, produits), Trésorerie (rapprochement, versements), Publicité.
- Paramètres → « Supprimer la boutique » (propriétaire, nom saisi en confirmation). La suppression est transactionnelle et immédiate : commandes et dépendances, produits, transporteurs, imports, erreurs d'import, dépenses, couverture, versements, corrections, audit, puis la boutique, son espace et les appartenances.
- Les sauvegardes de la base (si configurées en production) conservent les données jusqu'à leur expiration ; cette durée doit être fixée et annoncée au déploiement.
