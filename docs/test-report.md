# Rapport de tests — étape 7

Exécution du 2026-12-23, poste de développement local : macOS arm64, PostgreSQL 17 et GoTrue en Docker, Node 22, Python 3.12, Chrome installé.

## Résultats

| Suite | Commande | Résultat |
|---|---|---|
| API : domaine, imports, analyses, opérations, isolation, sécurité, démo | `cd apps/api && .venv/bin/pytest` | **157 réussis**, 1 ignoré (mesure de performance, lancée à part) |
| Mesure de performance (~10 000 commandes) | `RUN_PERF=1 .venv/bin/pytest tests/test_perf.py -s` | réussie : tableau de bord p95 **1,4 s** (objectif < 2 s), import de 11 430 lignes en **5,1 s** (objectif < 60 s). Détail : [performance.md](performance.md) |
| Web : tests unitaires | `cd apps/web && npm test` | **11 réussis** |
| Web : typage, lint | `npm run typecheck && npm run lint` | 0 erreur |
| Parcours E2E et accessibilité (Playwright, Chrome) | `npm run e2e` | **19 réussis** : 10 parcours + 8 audits axe + 1 test clavier |

## Parcours E2E (CDC §13.3)

Ils s'exécutent sur un compte de test éphémère, créé dans le GoTrue local puis supprimé avec ses boutiques. Le jeu de données est fictif et calculé à la main (`apps/web/e2e/fixtures/README.md`) ; un test API (`test_e2e_dataset.py`) recoupe les mêmes montants.

| # | Parcours | Vérifié |
|---|---|---|
| 1 | Pilote → onboarding → données démo | Bannière démo, tableau de bord chiffré |
| 2 | Boutique vierge → commandes → coûts, publicité → livraison → complétude → résultat exact | Contribution 365,00 DH avant publicité, 315,00 DH après (calcul manuel) |
| 3 | Filtrer période et produit → KPI, table, export | KPI d'un jour (110,00), commandes du produit, filtre statut, contenu du CSV exporté, aucune coordonnée client |
| 4 | Corriger une anomalie → mise à jour et audit | Unité perdue → −145,00 sur la commande, totaux 265,00 / 215,00, correction listée avec son motif |
| 5 | Versements → solde, résultat inchangé | Commande « Rapproché », 270,00 versés, contribution inchangée |
| 6 | Recharger, se déconnecter, se reconnecter | Données identiques ; après déconnexion, `/app` renvoie vers la connexion |
| 7 | Démo publique sans donnée privée | Seulement des appels `/public/demo` ; aucun nom de boutique ni commande privée ; aucun bouton de modification ; un identifiant privé renvoie 404 (public) ou 401 (privé) |
| 8 | Mobile, clavier, erreurs | Mauvais mot de passe → alerte ; 375 px sans débordement sur 8 pages ; menu mobile au clavier ; panne réseau → « Réessayer » |
| 9 | Supprimer une boutique → aucune donnée orpheline accessible | Bouton désactivé avant la saisie du nom ; ensuite 404 sur toutes les familles de ressources, y compris l'export |
| 10 | Fichier invalide → correction → succès | Date impossible bloquante, validation désactivée, puis 3 commandes créées |

## Accessibilité

- **axe-core** (règles WCAG 2.0, 2.1 et 2.2, niveaux A et AA) sur 16 pages (7 publiques, 9 connectées), à 360, 768, 1280 et 1440 px : **0 violation**. Le test vérifie aussi l'absence de débordement horizontal et la présence d'un seul `h1` par page.
- **Clavier** : lien « Aller au contenu » en premier, contour de focus visible (≥ 2 px) sur 25 éléments consécutifs, cibles conformes au critère 2.5.8 (24 px, ou espacement suffisant, ou lien intégré au texte), navigation principale sans souris.
- Défauts trouvés et corrigés à cette étape :
  - contraste de l'accent (4,34:1, porté à ≥ 5,3:1) ;
  - nom accessible différent du texte visible (logo de la démo, boutons de montant) ;
  - tableaux défilants non focalisables ;
  - liens dans le texte signalés seulement par la couleur ;
  - cibles de moins de 24 px (`summary`, liens de statut) ;
  - focus des champs date ;
  - lien d'évitement absent.
- **Non couvert** : test avec lecteur d'écran (VoiceOver, NVDA), zoom à 200 % et 400 %, préférences de mouvement réduit. Un audit manuel reste nécessaire avant de revendiquer la conformité WCAG 2.2 AA.

## Défauts trouvés par les tests de cette étape

| Gravité | Défaut | Correction |
|---|---|---|
| **Critique (financier)** | Avec le séparateur décimal « , », « 300.00 » était lu comme 30 000 (erreur ×100 silencieuse). Le défaut de l'assistant était « , », alors que les modèles CSV utilisent « . » | Séparateurs de milliers stricts (groupes de 3 chiffres), sinon rejet avec un message qui indique le bon réglage ; défaut aligné sur « . » ; 19 cas testés (`tests/domain/test_money_parsing.py`). Données locales vérifiées : aucune touchée |
| Élevée (séparation des données) | La page Imports visait toujours la boutique réelle, même avec la démo affichée | La page importe dans la boutique affichée et nomme la destination |
| Moyenne | Compte neuf : après création de la démo, retour à l'onboarding (profil en mémoire périmé) | Redirection seulement après rechargement du profil |
| Faible | Démo privée : « Période précédente 0,00 DH » trompeur (aucune donnée avant la période) | Comparaison désactivée pour les boutiques de démonstration |
| Faible | Pagination plafonnée à 100 lignes au lieu de 200 (CDC) | Plafond porté à 200 |

## Non couvert par ces tests

- Navigateurs autres que Chrome (Safari, Firefox) et appareils mobiles réels.
- Charge concurrente : les mesures sont faites requête par requête.
- Infrastructure de production (latence réseau, base managée) : à remesurer après le déploiement.
- Restauration de sauvegarde : rien n'est configuré (voir [deployment.md](deployment.md)).
