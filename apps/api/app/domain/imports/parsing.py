"""Lecture sûre de fichiers CSV (CDC §7.1, §7.4).

- UTF-8 ou UTF-8 avec BOM ; autre encodage uniquement sur choix explicite.
- Séparateur virgule ou point-virgule (détection sur l'en-tête, ou choix explicite).
- Refus des contenus binaires, archives, exécutables ; limites de taille et de lignes.
Le fichier brut n'est jamais stocké : seules les colonnes mappées sont conservées ensuite.
"""

import csv
import io
from dataclasses import dataclass

MAX_BYTES_DEFAULT = 20 * 1024 * 1024
MAX_ROWS_DEFAULT = 50_000
ALLOWED_ENCODINGS = {"utf-8", "utf-8-sig", "windows-1252", "iso-8859-1"}

_BINARY_MAGIC = (b"PK\x03\x04", b"\x7fELF", b"MZ", b"%PDF", b"\xd0\xcf\x11\xe0", b"\x1f\x8b")


class CsvFileError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ParsedCsv:
    headers: list[str]
    rows: list[list[str]]  # lignes de données (sans l'en-tête)
    encoding: str
    delimiter: str

    @property
    def row_count(self) -> int:
        return len(self.rows)


def decode(data: bytes, encoding: str | None = None) -> tuple[str, str]:
    if any(data.startswith(m) for m in _BINARY_MAGIC):
        raise CsvFileError("INVALID_FILE", "Ce fichier n'est pas un CSV (archive, document ou exécutable refusé).")
    if b"\x00" in data[:8192]:
        raise CsvFileError("INVALID_FILE", "Contenu binaire détecté : fournissez un fichier CSV texte.")
    if encoding:
        enc = encoding.lower()
        if enc not in ALLOWED_ENCODINGS:
            raise CsvFileError("INVALID_ENCODING", "Encodage non pris en charge.")
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError as exc:
            raise CsvFileError("INVALID_ENCODING", f"Le fichier n'est pas lisible en {enc}.") from exc
    try:
        if data.startswith(b"\xef\xbb\xbf"):
            return data.decode("utf-8-sig"), "utf-8-sig"
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError as exc:
        raise CsvFileError(
            "INVALID_ENCODING",
            "Le fichier n'est pas en UTF-8. Réenregistrez-le en « CSV UTF-8 » ou choisissez son encodage.",
        ) from exc


def detect_delimiter(header_line: str) -> str:
    semi, comma = header_line.count(";"), header_line.count(",")
    if semi == 0 and comma == 0:
        return ","
    return ";" if semi > comma else ","


def parse_csv(
    data: bytes,
    *,
    encoding: str | None = None,
    delimiter: str | None = None,
    max_bytes: int = MAX_BYTES_DEFAULT,
    max_rows: int = MAX_ROWS_DEFAULT,
) -> ParsedCsv:
    if len(data) == 0:
        raise CsvFileError("EMPTY_FILE", "Le fichier est vide.")
    if len(data) > max_bytes:
        raise CsvFileError("FILE_TOO_LARGE",
                           f"Fichier trop volumineux (max {max_bytes // (1024 * 1024)} Mo). Découpez-le par période.")
    text, enc = decode(data, encoding)
    first_line = text.split("\n", 1)[0]
    delim = delimiter or detect_delimiter(first_line)
    if delim not in (",", ";"):
        raise CsvFileError("INVALID_DELIMITER", "Séparateur non pris en charge (virgule ou point-virgule).")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim, quotechar='"', strict=False)
    try:
        headers = next(reader)
    except StopIteration as exc:
        raise CsvFileError("EMPTY_FILE", "Le fichier est vide.") from exc
    headers = [h.strip() for h in headers]
    if not any(headers):
        raise CsvFileError("MISSING_HEADER", "La première ligne doit contenir les noms de colonnes.")
    seen: set[str] = set()
    for h in headers:
        if h and h.lower() in seen:
            raise CsvFileError("DUPLICATE_HEADER", f"Colonne en double : « {h[:60]} ».")
        seen.add(h.lower())
    rows: list[list[str]] = []
    try:
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue  # ligne vide
            if len(rows) >= max_rows:
                raise CsvFileError("TOO_MANY_ROWS", f"Trop de lignes (max {max_rows}). Découpez le fichier par période.")
            rows.append(row)
    except csv.Error as exc:
        raise CsvFileError("MALFORMED_CSV", "CSV mal formé (guillemets non fermés ?).") from exc
    if not rows:
        raise CsvFileError("NO_ROWS", "Aucune ligne de données après l'en-tête.")
    return ParsedCsv(headers=headers, rows=rows, encoding=enc, delimiter=delim)
