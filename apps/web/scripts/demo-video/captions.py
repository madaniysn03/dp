"""Écrit les sous-titres SRT à partir de out/captions.json. Usage : python3 captions.py <out> <fichier.srt>"""
import json, sys

def ts(s: float) -> str:
    ms = int(round(s * 1000)); h, ms = divmod(ms, 3_600_000); m, ms = divmod(ms, 60_000); sec, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{sec:02},{ms:03}"

caps = json.load(open(f"{sys.argv[1]}/captions.json", encoding="utf-8"))
with open(sys.argv[2], "w", encoding="utf-8") as f:
    for i, c in enumerate(caps, 1):
        f.write(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n\n")
print(f"{len(caps)} sous-titres")
