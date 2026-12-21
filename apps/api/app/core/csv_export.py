"""Écriture CSV sûre pour tableurs (CDC §5.8).

Neutralise l'injection de formules : une cellule TEXTE commençant par = + - @ ou par un
caractère de contrôle (tab, CR, LF) est préfixée d'une apostrophe. Les valeurs numériques
intentionnelles (Decimal, int) ne sont jamais altérées, y compris les négatifs.
"""

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import Decimal

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r", "\n")


def safe_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "oui" if value else "non"
    if isinstance(value, (Decimal, int)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    text = str(value)
    if text.startswith(_DANGEROUS):
        return "'" + text
    return text


def to_csv(header: Sequence[str], rows: Iterable[Sequence[object]], *, preamble: Sequence[Sequence[str]] = ()) -> str:
    """CSV UTF-8 avec BOM (ouverture correcte dans Excel), séparateur point-virgule (usage FR)."""
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    for line in preamble:
        w.writerow([safe_cell(c) for c in line])
    w.writerow([safe_cell(h) for h in header])
    for r in rows:
        w.writerow([safe_cell(c) for c in r])
    return buf.getvalue()
