"""Conversion des cellules CSV en valeurs typées. Aucune conversion silencieuse."""

import re
import unicodedata
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from app.domain.money import money


class ValueParseError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def is_blank(raw: str | None) -> bool:
    return raw is None or raw.strip() == ""


def fold(text: str) -> str:
    """Minuscules, sans accents, espaces normalisés (comparaison de libellés)."""
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[\s_\-]+", " ", t.lower()).strip()


_FOREIGN_CURRENCY = re.compile(r"(€|\$|£|\beur\b|\busd\b|\bgbp\b)", re.I)
_MAD_MARKERS = re.compile(r"\b(mad|dhs?|dirhams?)\b|د\.?م", re.I)


def parse_money(raw: str, decimal_separator: str = ".") -> Decimal:
    s = raw.strip()
    if _FOREIGN_CURRENCY.search(s):
        raise ValueParseError("INVALID_CURRENCY", "Montant dans une autre devise que le MAD.")
    s = _MAD_MARKERS.sub("", s)
    s = s.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    # Un séparateur de milliers n'est accepté que s'il découpe la partie entière en groupes de 3 chiffres :
    # « 300.00 » lu avec la virgule décimale serait sinon pris pour 30 000 (erreur ×100 silencieuse).
    if decimal_separator == ",":
        if "." in s:
            if re.fullmatch(r"-?\d+\.\d{1,2}", s):
                raise ValueParseError("INVALID_MONEY",
                                      "Point décimal détecté : choisissez le séparateur décimal « . ».")
            if not re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
                raise ValueParseError("INVALID_MONEY", "Montant illisible.")
        if s.count(",") > 1:
            raise ValueParseError("INVALID_MONEY", "Montant illisible.")
        s = s.replace(".", "").replace(",", ".")  # 1.234,50 → 1234.50
    else:
        if "," in s:
            if "." not in s and re.fullmatch(r"-?\d+,\d{1,2}", s):
                raise ValueParseError("INVALID_MONEY",
                                      "Virgule décimale détectée : choisissez le séparateur décimal « , ».")
            if not re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
                raise ValueParseError("INVALID_MONEY", "Montant illisible.")
        s = s.replace(",", "")  # 1,234.50 → 1234.50
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        raise ValueParseError("INVALID_MONEY", "Montant illisible.")
    try:
        d = Decimal(s)
    except InvalidOperation as exc:
        raise ValueParseError("INVALID_MONEY", "Montant illisible.") from exc
    if d.as_tuple().exponent < -2:  # type: ignore[operator]
        raise ValueParseError("INVALID_MONEY", "Plus de deux décimales : précision non prise en charge.")
    if abs(d) >= Decimal("1e14"):
        raise ValueParseError("INVALID_MONEY", "Montant hors limites.")
    return money(d)


def parse_non_negative_money(raw: str, decimal_separator: str = ".") -> Decimal:
    d = parse_money(raw, decimal_separator)
    if d < 0:
        raise ValueParseError("INVALID_MONEY", "Montant négatif non autorisé.")
    return d


def parse_int(raw: str, *, positive: bool = False) -> int:
    s = raw.strip().replace("\u00a0", "").replace(" ", "")
    if re.fullmatch(r"-?\d+([.,]0+)?", s) is None:
        raise ValueParseError("INVALID_QUANTITY", "Quantité entière attendue.")
    n = int(re.split(r"[.,]", s)[0])
    if positive and n <= 0:
        raise ValueParseError("INVALID_QUANTITY", "La quantité doit être strictement positive.")
    if n < 0:
        raise ValueParseError("INVALID_QUANTITY", "Quantité négative.")
    return n


_TRUE = {"oui", "yes", "true", "1", "o", "y", "vrai"}
_FALSE = {"non", "no", "false", "0", "n", "faux"}


def parse_bool(raw: str) -> bool:
    v = fold(raw)
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    raise ValueParseError("INVALID_BOOLEAN", "Valeur oui/non attendue.")


_DMY = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$")
_YMD = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def parse_datetime(raw: str, tz: str, date_format: str = "auto") -> datetime:
    """ISO 8601 (avec ou sans heure/fuseau) ou JJ/MM/AAAA [HH:MM[:SS]].

    Un horodatage sans fuseau est interprété dans le fuseau de la boutique.
    Le format américain MM/JJ n'est jamais deviné.
    """
    s = raw.strip()
    zone = ZoneInfo(tz)
    if date_format in ("auto", "iso"):
        try:
            iso = s.replace("Z", "+00:00") if s.endswith("Z") else s
            dt = datetime.fromisoformat(iso)
            return (dt if dt.tzinfo else dt.replace(tzinfo=zone)).astimezone(UTC)
        except ValueError:
            if date_format == "iso":
                raise ValueParseError("INVALID_DATE", "Date ISO attendue (AAAA-MM-JJ).") from None
    if date_format in ("auto", "dmy"):
        m = _DMY.match(s)
        if m:
            d, mo, y, hh, mm, ss = m.groups()
            try:
                dt = datetime(int(y), int(mo), int(d), int(hh or 0), int(mm or 0), int(ss or 0), tzinfo=zone)
            except ValueError as exc:
                raise ValueParseError("INVALID_DATE", "Date impossible.") from exc
            return dt.astimezone(UTC)
    raise ValueParseError("INVALID_DATE", "Date illisible (formats acceptés : AAAA-MM-JJ, JJ/MM/AAAA).")


def parse_date(raw: str, tz: str, date_format: str = "auto") -> date:
    s = raw.strip()
    m = _YMD.match(s)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError as exc:
            raise ValueParseError("INVALID_DATE", "Date impossible.") from exc
    dt = parse_datetime(s, tz, date_format)
    return dt.astimezone(ZoneInfo(tz)).date()


def local_midnight(d: date, tz: str) -> datetime:
    return datetime.combine(d, time.min, tzinfo=ZoneInfo(tz)).astimezone(UTC)


_PHONE = re.compile(r"^(\+?212|00212|0)[5-7]\d{8}$")


def looks_like_phone(value: str) -> bool:
    return bool(_PHONE.match(re.sub(r"[\s.\-()]", "", value)))


def clean_identifier(raw: str, max_len: int = 120) -> str:
    s = raw.strip()
    if s.startswith("#"):
        s = s[1:].strip() if len(s) > 1 else s
    if len(s) > max_len:
        raise ValueParseError("INVALID_IDENTIFIER", f"Identifiant trop long (max {max_len}).")
    if looks_like_phone(s):
        raise ValueParseError("PII_IN_IDENTIFIER",
                              "Cet identifiant ressemble à un numéro de téléphone : utilisez un identifiant de commande.")
    return s
