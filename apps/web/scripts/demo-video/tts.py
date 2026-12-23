"""Génère la voix off (ElevenLabs) : une piste MP3 par phrase de narration.json, avec cache par texte.

La clé est lue dans la variable d'environnement ELEVENLABS_API_KEY (fichier .env racine, jamais committé).
Seul le texte de la narration est envoyé : aucune donnée de marchand ni de client.
Usage : python3 tts.py <dossier de sortie>
"""
import hashlib, json, os, sys, urllib.request
from pathlib import Path

here = Path(__file__).parent
cfg = json.loads((here / "narration.json").read_text(encoding="utf-8"))
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
key = os.environ.get("ELEVENLABS_API_KEY")
if not key:
    sys.exit("ELEVENLABS_API_KEY absente : chargez le .env racine (set -a; . ../../../../.env; set +a).")
voice, model = cfg["voice"]["id"], cfg["voice"]["model"]
used = 0
for line in cfg["lines"]:
    digest = hashlib.sha256(f"{voice}|{model}|{line['text']}".encode()).hexdigest()[:12]
    mp3 = out / f"{line['id']}.mp3"
    stamp = out / f"{line['id']}.sha"
    if mp3.exists() and stamp.exists() and stamp.read_text() == digest:
        continue  # déjà généré pour ce texte : pas de consommation
    body = json.dumps({"text": line["text"], "model_id": model,
                       "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}}).encode()
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
                                 data=body, method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    with urllib.request.urlopen(req, timeout=120) as r:
        mp3.write_bytes(r.read())
    stamp.write_text(digest)
    used += len(line["text"])
    print("généré", line["id"])
print(f"{used} caractères consommés")
