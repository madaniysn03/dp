# Vidéo de démonstration

| Fichier | Contenu |
|---|---|
| `demo-cod-profit-tracker.mp4` | 98 s, 1280×720, H.264 30 i/s, **voix off française** (AAC), sans sous-titres incrustés |
| `demo-cod-profit-tracker.fr.srt` | Le texte de la voix off, synchronisé (sous-titres facultatifs, accessibilité) |

**Toutes les données sont fictives** : il s'agit de la démo publique (`/demo`), générée par `seed-public-demo`. Aucune donnée de marchand ni de client n'apparaît.

**Voix** : synthèse vocale ElevenLabs, voix prédéfinie « Matilda », modèle `eleven_multilingual_v2`. Avant toute diffusion publique ou commerciale, vérifiez que l'offre ElevenLabs utilisée l'autorise. L'offre gratuite impose notamment une mention d'attribution.

Déroulé (texte : `apps/web/scripts/demo-video/narration.json`) :
1. Titre.
2. Le problème du COD.
3. Tableau de bord.
4. Commandes refusées.
5. Produits.
6. Livraison.
7. Trésorerie.
8. Appel à l'accès pilote.
9. Fin.

## Régénérer

Prérequis : environnement local lancé (Docker, API, web), démo publique chargée, Chrome et Swift (macOS), et `ELEVENLABS_API_KEY` dans le `.env` racine (jamais committé).

```bash
cd apps/web
set -a && . ../../.env && set +a
npm run demo:voice     # voix off : une piste par phrase, en cache (seul un texte modifié est regénéré)
npm run demo:video     # enregistrement calé sur la durée des phrases, encodage, ajout de la voix, .srt
```

Fonctionnement :
- `tts.py` envoie uniquement le texte de `narration.json` à ElevenLabs. La narration actuelle fait environ 1 400 caractères.
- `record.spec.ts` joue le scénario sur la démo et laisse à chaque scène au moins la durée de sa phrase, plus 0,5 s.
- `encode.swift` et `mux.swift` assemblent la vidéo et la voix avec AVFoundation.

Sans voix (`voice/durations.json` absent, ou `DEMO_SUBTITLES=1`), les sous-titres sont incrustés à la place. Aucun outil n'est téléchargé.
