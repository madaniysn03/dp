"""Normalisation des lignes CSV en groupes canoniques (sans PII), avec erreurs par ligne / groupe.

Seules les colonnes explicitement mappées sont lues ; toutes les autres sont ignorées dès ici.
Un groupe = une entité métier (commande, produit, dépense, versement…). Un groupe portant une
erreur bloquante est rejeté en entier, jamais interprété partiellement.
Les montants sont sérialisés en chaînes décimales, les dates en ISO 8601 UTC.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.domain.enums import ImportType as T
from app.domain.enums import OrderStatus as S
from app.domain.imports.fields import SPECS, FieldSpec, looks_personal
from app.domain.imports.parsing import ParsedCsv
from app.domain.imports.statuses import normalize_channel, normalize_status
from app.domain.imports.values import (
    ValueParseError,
    clean_identifier,
    fold,
    is_blank,
    parse_bool,
    parse_date,
    parse_datetime,
    parse_int,
    parse_money,
    parse_non_negative_money,
)


@dataclass
class ImportOptions:
    decimal_separator: str = "."
    date_format: str = "auto"
    default_source: str = "boutique"
    status_map: dict[str, str] = field(default_factory=dict)
    fees_combined: bool = False  # frais aller + retour facturés en un seul montant
    timezone: str = "Africa/Casablanca"


@dataclass
class RowIssue:
    line_index: int | None  # numéro de ligne dans le fichier (en-tête = 1)
    group_key: str | None
    code: str
    field: str | None
    message: str
    severity: str = "ERROR"


@dataclass
class Group:
    key: str
    lines: list[int]
    payload: dict[str, Any]


@dataclass
class NormalizedFile:
    groups: list[Group]
    issues: list[RowIssue]
    rows_total: int
    rejected_groups: list[str]
    unknown_statuses: dict[str, int]  # libellés de statut non reconnus → occurrences


class MappingError(ValueError):
    def __init__(self, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.field = field


def validate_mapping(import_type: T, headers: list[str], mapping: dict[str, str], options: ImportOptions) -> None:
    specs = {s.name: s for s in SPECS[import_type]}
    hdrs = set(headers)
    used: dict[str, str] = {}
    for fname, header in mapping.items():
        if fname not in specs:
            raise MappingError("UNKNOWN_FIELD", f"Champ cible inconnu : {fname}.", fname)
        if header not in hdrs:
            raise MappingError("UNKNOWN_COLUMN", f"Colonne absente du fichier : « {header[:60]} ».", fname)
        if header in used:
            raise MappingError("COLUMN_REUSED", f"La colonne « {header[:60]} » est associée à deux champs.", fname)
        used[header] = fname
        spec = specs[fname]
        if looks_personal(header):
            raise MappingError(
                "PERSONAL_DATA_COLUMN",
                f"La colonne « {header[:60]} » semble contenir des données personnelles de clients : non importée.",
                fname,
            )
        del spec
    for s in SPECS[import_type]:
        if s.required and s.name not in mapping:
            raise MappingError("MISSING_REQUIRED_MAPPING", f"Champ obligatoire non associé : {s.label}.", s.name)
    if import_type == T.DELIVERY and "order_id" not in mapping and "tracking_id" not in mapping:
        raise MappingError("MISSING_REQUIRED_MAPPING", "Associez l'ID commande ou le n° de suivi.", "order_id")


# ── Lecture typée d'une ligne ──────────────────────────────────────────────────


# Champs de niveau entité : souvent renseignés sur la seule première ligne d'une commande
# multi-lignes (exports de boutique). Leur présence est contrôlée au niveau du groupe.
GROUP_LEVEL_REQUIRED = {"created_at", "raw_status"}


def _read_row(specs: tuple[FieldSpec, ...], mapping: dict[str, str], header_index: dict[str, int],
              row: list[str], opts: ImportOptions, line_no: int, issues: list[RowIssue],
              group_level: set[str]) -> tuple[dict[str, Any], bool]:
    out: dict[str, Any] = {}
    ok = True
    for spec in specs:
        header = mapping.get(spec.name)
        if header is None:
            continue
        idx = header_index[header]
        raw = row[idx] if idx < len(row) else ""
        if is_blank(raw):
            if spec.required and spec.name not in group_level:
                issues.append(RowIssue(line_no, None, "MISSING_REQUIRED", spec.name,
                                       f"Champ obligatoire manquant : {spec.label}."))
                ok = False
            continue
        try:
            out[spec.name] = _convert(spec, raw, opts)
        except ValueParseError as e:
            issues.append(RowIssue(line_no, None, e.code, spec.name, f"{spec.label} : {e}"))
            ok = False
    return out, ok


def _convert(spec: FieldSpec, raw: str, opts: ImportOptions) -> Any:
    k = spec.kind
    if k == "money":
        return parse_non_negative_money(raw, opts.decimal_separator)
    if k == "money_signed":
        return parse_money(raw, opts.decimal_separator)
    if k == "int":
        return parse_int(raw, positive=spec.name == "quantity")
    if k == "datetime":
        return parse_datetime(raw, opts.timezone, opts.date_format)
    if k == "date":
        return parse_date(raw, opts.timezone, opts.date_format)
    if k == "bool":
        return parse_bool(raw)
    if k == "id":
        return clean_identifier(raw)
    if k == "channel":
        ch = normalize_channel(raw)
        if ch is None:
            raise ValueParseError("INVALID_CHANNEL", "Canal inconnu (Meta, TikTok, Google ou Autre).")
        return ch.value
    if k == "status":
        return raw.strip()[:120]
    value = raw.strip()
    if spec.name == "currency":
        if fold(value) not in ("mad", "dh", "dhs", "dirham", "dirhams"):
            raise ValueParseError("INVALID_CURRENCY", "Seule la devise MAD est prise en charge.")
        return "MAD"
    return value[:200]


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


class Row(dict):
    """Valeurs typées d'une ligne ; `ok` = False si une cellule mappée est invalide."""

    ok: bool = True


def _rows(parsed: ParsedCsv, import_type: T, mapping: dict[str, str], opts: ImportOptions,
          issues: list[RowIssue]) -> list[tuple[int, Row]]:
    specs = SPECS[import_type]
    header_index = {h: i for i, h in enumerate(parsed.headers)}
    group_level = GROUP_LEVEL_REQUIRED if import_type == T.ORDERS else set()
    out = []
    for i, row in enumerate(parsed.rows):
        line_no = i + 2
        values, ok = _read_row(specs, mapping, header_index, row, opts, line_no, issues, group_level)
        r = Row(values)
        r.ok = ok
        out.append((line_no, r))
    return out


def _merge_consistent(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> tuple[dict[str, Any], list[str]]:
    """Fusionne les champs de niveau entité répétés : valeurs non vides identiques exigées."""
    merged: dict[str, Any] = {}
    conflicts: list[str] = []
    for f in fields:
        vals = {_jsonable(r[f]) for r in rows if f in r}
        if len(vals) > 1:
            conflicts.append(f)
        elif vals:
            merged[f] = next(r[f] for r in rows if f in r)
    return merged, conflicts


def _finish(groups_rows: dict[str, list[tuple[int, Row]]], issues: list[RowIssue],
            build) -> tuple[list[Group], list[str]]:  # type: ignore[no-untyped-def]
    groups, rejected = [], []
    for key, items in groups_rows.items():
        lines = [ln for ln, _ in items]
        line_set = set(lines)
        for iss in issues:
            if iss.group_key is None and iss.line_index in line_set:
                iss.group_key = None if key.startswith("__invalid__") else key
        if any(not v.ok for _, v in items):
            # Une ligne invalide rejette toute l'entité : jamais de commande partielle.
            if not key.startswith("__invalid__"):
                issues.append(RowIssue(items[0][0], key, "GROUP_REJECTED", None,
                                       "Entité rejetée : au moins une de ses lignes est invalide.", "ERROR"))
            rejected.append(key)
            continue
        payload, group_issues = build(key, [(ln, v) for ln, v in items])
        for gi in group_issues:
            gi.group_key = key
        issues.extend(group_issues)
        if payload is None or any(gi.severity == "ERROR" for gi in group_issues):
            rejected.append(key)
            continue
        groups.append(Group(key, lines, {k: _jsonable(v) for k, v in payload.items()}))
    return groups, rejected


def _key_or_issue(line_no: int, values: Row, parts: list[str], issues: list[RowIssue]) -> str:
    """Clé d'entité ; une ligne sans identifiant exploitable forme un groupe invalide isolé."""
    missing = [p for p in parts if p not in values]
    if missing:
        if not any(i.line_index == line_no and i.field == missing[0] for i in issues):
            issues.append(RowIssue(line_no, None, "MISSING_REQUIRED", missing[0], "Identifiant manquant."))
        values.ok = False
        return f"__invalid__:{line_no}"
    return "|".join(str(_jsonable(values[p])) for p in parts)


# ── Commandes ───────────────────────────────────────────────────────────────────

ORDER_LEVEL = ("created_at", "raw_status", "status_event_at", "order_discount", "shipping_charge", "refund_amount",
               "channel", "campaign_key", "tracking_id", "carrier", "currency")
LINE_LEVEL = ("sku", "product_name", "quantity", "unit_sale_price", "line_discount", "lost_quantity")


def normalize_orders(parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    issues: list[RowIssue] = []
    unknown: dict[str, int] = defaultdict(int)
    grouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    for line_no, values in _rows(parsed, T.ORDERS, mapping, opts, issues):
        values.setdefault("source", opts.default_source)
        grouped[_key_or_issue(line_no, values, ["source", "order_id"], issues)].append((line_no, values))

    def build(key: str, items: list[tuple[int, dict[str, Any]]]):  # type: ignore[no-untyped-def]
        gi: list[RowIssue] = []
        rows = [v for _, v in items]
        merged, conflicts = _merge_consistent(rows, ORDER_LEVEL)
        for c in conflicts:
            gi.append(RowIssue(items[0][0], key, "DUPLICATE_CONFLICT", c,
                               "Valeurs contradictoires pour une même commande sur plusieurs lignes."))
        if "created_at" not in merged:
            gi.append(RowIssue(items[0][0], key, "MISSING_REQUIRED", "created_at", "Date de création manquante."))
        if "raw_status" not in merged:
            gi.append(RowIssue(items[0][0], key, "MISSING_REQUIRED", "raw_status", "Statut manquant."))
        lines: dict[str, dict[str, Any]] = {}
        has_line_id = all("order_line_id" in r for r in rows)
        if not has_line_id and any("order_line_id" in r for r in rows):
            gi.append(RowIssue(items[0][0], key, "MISSING_REQUIRED", "order_line_id",
                               "ID de ligne absent sur certaines lignes de la commande."))
        for ln, r in items:
            # Sans ID de ligne natif : clé dérivée stable « sku:<SKU> » (SKU unique dans la commande).
            lid = str(r["order_line_id"]) if has_line_id else f"sku:{r['sku']}"
            line = {k: r[k] for k in LINE_LEVEL if k in r}
            if lid in lines:
                if {k: _jsonable(v) for k, v in lines[lid].items()} == {k: _jsonable(v) for k, v in line.items()}:
                    gi.append(RowIssue(ln, key, "DUPLICATE_ROW", None, "Ligne en double ignorée.", "WARNING"))
                    continue
                gi.append(RowIssue(ln, key, "DUPLICATE_CONFLICT", "order_line_id",
                                   "Deux lignes d'une même commande ont le même identifiant : ajoutez l'ID de ligne."))
                continue
            if line.get("line_discount", Decimal(0)) > line["unit_sale_price"] * line["quantity"]:
                gi.append(RowIssue(ln, key, "INVALID_MONEY", "line_discount", "Remise supérieure au montant de la ligne."))
            if line.get("lost_quantity") is not None and line["lost_quantity"] > line["quantity"]:
                gi.append(RowIssue(ln, key, "PARTIAL_FULFILLMENT_UNSUPPORTED", "lost_quantity",
                                   "Quantité perdue supérieure à la quantité commandée."))
            lines[lid] = {"line_id": lid, **{k: _jsonable(v) for k, v in line.items()}}
        raw_status = merged.get("raw_status")
        status = normalize_status(raw_status, opts.status_map)
        if raw_status and status is None and not conflicts:
            unknown[raw_status] += 1
            gi.append(RowIssue(items[0][0], key, "UNKNOWN_STATUS", "raw_status",
                               "Statut non reconnu : importé comme « inconnu ». Associez ce libellé à un statut.",
                               "WARNING"))
        if status in (S.REFUSED, S.RETURNED) and any(0 < (l.get("lost_quantity") or 0) < l["quantity"]
                                                     for l in lines.values()):
            gi.append(RowIssue(items[0][0], key, "PARTIAL_FULFILLMENT_UNSUPPORTED", "lost_quantity",
                               "Perte partielle d'une ligne non prise en charge (P0)."))
        nets = sum((Decimal(l["unit_sale_price"]) * l["quantity"] - Decimal(l.get("line_discount", "0"))
                    for l in lines.values()), Decimal(0))
        if merged.get("order_discount", Decimal(0)) > nets + merged.get("shipping_charge", Decimal(0)):
            gi.append(RowIssue(items[0][0], key, "INVALID_MONEY", "order_discount",
                               "Remise de commande supérieure au montant dû."))
        payload = {
            "source": rows[0]["source"], "order_id": rows[0]["order_id"],
            **{k: v for k, v in merged.items() if k != "currency"},
            "status": (status or S.UNKNOWN).value,
            "lines": sorted(lines.values(), key=lambda l: l["line_id"]),
        }
        return payload, gi

    groups, rejected = _finish(grouped, issues, build)
    return NormalizedFile(groups, issues, parsed.row_count, rejected, dict(unknown))


# ── Catalogue / coûts ───────────────────────────────────────────────────────────


def normalize_products(parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    issues: list[RowIssue] = []
    grouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    for line_no, values in _rows(parsed, T.PRODUCTS, mapping, opts, issues):
        grouped[_key_or_issue(line_no, values, ["sku"], issues)].append((line_no, values))

    def build(key: str, items):  # type: ignore[no-untyped-def]
        merged, conflicts = _merge_consistent([v for _, v in items], ("sku", "unit_cost", "name", "variant"))
        gi = [RowIssue(items[0][0], key, "DUPLICATE_CONFLICT", c, "Valeurs différentes pour un même SKU.")
              for c in conflicts]
        if len(items) > 1 and not conflicts:
            gi.append(RowIssue(items[1][0], key, "DUPLICATE_ROW", None, "SKU en double ignoré.", "WARNING"))
        return merged, gi

    groups, rejected = _finish(grouped, issues, build)
    return NormalizedFile(groups, issues, parsed.row_count, rejected, {})


# ── Livraison ───────────────────────────────────────────────────────────────────

DELIVERY_VALUES = ("raw_status", "event_at", "carrier", "outbound_fee", "return_fee", "shipped_at", "delivered_at",
                   "returned_at", "collected_amount", "withheld_fees", "goods_recovered", "tracking_id")


def normalize_delivery(parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    issues: list[RowIssue] = []
    unknown: dict[str, int] = defaultdict(int)
    grouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    for line_no, values in _rows(parsed, T.DELIVERY, mapping, opts, issues):
        if "order_id" in values:
            values.setdefault("source", opts.default_source)
            key = f"order|{values['source']}|{values['order_id']}"
        elif "tracking_id" in values:
            key = f"tracking|{values['tracking_id']}"
        else:
            issues.append(RowIssue(line_no, None, "MISSING_REQUIRED", "order_id",
                                   "ID commande ou n° de suivi requis pour rapprocher la ligne."))
            key = f"__invalid__:{line_no}"
            values.ok = False
        grouped[key].append((line_no, values))

    def build(key: str, items):  # type: ignore[no-untyped-def]
        gi: list[RowIssue] = []
        rows = [v for _, v in items]
        if len(rows) > 1:
            # Historique de suivi : on retient l'événement le plus récent ; sans dates, conflit.
            if all("event_at" in r for r in rows):
                rows.sort(key=lambda r: r["event_at"])
            elif len({fold(r["raw_status"]) for r in rows}) > 1:
                gi.append(RowIssue(items[0][0], key, "STALE_EVENT", "event_at",
                                   "Plusieurs statuts pour un même colis sans date d'événement : impossible de "
                                   "savoir lequel est le plus récent."))
        latest = rows[-1]
        status = normalize_status(latest["raw_status"], opts.status_map)
        if status is None:
            unknown[latest["raw_status"]] += 1
            gi.append(RowIssue(items[-1][0], key, "UNKNOWN_STATUS", "raw_status",
                               "Statut transporteur non reconnu : associez ce libellé à un statut.", "WARNING"))
        payload = {k: latest[k] for k in DELIVERY_VALUES if k in latest}
        if opts.fees_combined and "outbound_fee" in payload:
            payload["return_fee"] = Decimal("0")
            payload["fees_combined"] = True
        payload["status"] = (status or S.UNKNOWN).value
        payload["match"] = ({"source": latest["source"], "order_id": latest["order_id"]} if "order_id" in latest
                            else {"tracking_id": latest["tracking_id"]})
        return payload, gi

    groups, rejected = _finish(grouped, issues, build)
    return NormalizedFile(groups, issues, parsed.row_count, rejected, dict(unknown))


# ── Publicité ───────────────────────────────────────────────────────────────────


def normalize_ad_spend(parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    issues: list[RowIssue] = []
    grouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    for line_no, values in _rows(parsed, T.AD_SPEND, mapping, opts, issues):
        values.setdefault("sku", None)
        values.setdefault("source_reference", None)
        grouped[_key_or_issue(line_no, values, ["spend_date", "channel", "campaign_key"], issues)].append(
            (line_no, values))
    # Regroupement par clé canonique complète, puis contrôle agrégat / détail.
    regrouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    level: dict[str, set[bool]] = defaultdict(set)
    for base, items in grouped.items():
        for ln, v in items:
            if base.startswith("__invalid__"):
                regrouped[base].append((ln, v))
                continue
            k = f"{base}|{v['sku'] or ''}|{v['source_reference'] or ''}"
            regrouped[k].append((ln, v))
            level[base].add(v["sku"] is None and v["source_reference"] is None)

    def build(key: str, items):  # type: ignore[no-untyped-def]
        rows = [v for _, v in items]
        merged, conflicts = _merge_consistent(rows, ("spend_date", "channel", "campaign_key", "sku",
                                                     "source_reference", "amount"))
        gi = [RowIssue(items[0][0], key, "DUPLICATE_CONFLICT", c, "Montants différents pour une même dépense.")
              for c in conflicts]
        base = "|".join(key.split("|")[:3])
        if len(level[base]) > 1:
            gi.append(RowIssue(items[0][0], key, "AGGREGATE_DETAIL_OVERLAP", "sku",
                               "Le fichier contient à la fois un total de campagne et son détail pour le même jour : "
                               "importez un seul niveau pour éviter de compter deux fois."))
        if len(items) > 1 and not conflicts:
            gi.append(RowIssue(items[1][0], key, "DUPLICATE_ROW", None, "Dépense en double ignorée.", "WARNING"))
        merged.setdefault("sku", None)
        merged.setdefault("source_reference", None)
        return merged, gi

    groups, rejected = _finish(regrouped, issues, build)
    return NormalizedFile(groups, issues, parsed.row_count, rejected, {})


# ── Versements et allocations ───────────────────────────────────────────────────


def normalize_settlements(parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    issues: list[RowIssue] = []
    grouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    for line_no, values in _rows(parsed, T.SETTLEMENTS, mapping, opts, issues):
        grouped[_key_or_issue(line_no, values, ["carrier", "settlement_ref"], issues)].append((line_no, values))

    def build(key: str, items):  # type: ignore[no-untyped-def]
        merged, conflicts = _merge_consistent([v for _, v in items],
                                              ("carrier", "settlement_ref", "settlement_date", "received_amount",
                                               "note"))
        gi = [RowIssue(items[0][0], key, "DUPLICATE_CONFLICT", c, "Valeurs différentes pour un même versement.")
              for c in conflicts]
        return merged, gi

    groups, rejected = _finish(grouped, issues, build)
    return NormalizedFile(groups, issues, parsed.row_count, rejected, {})


def normalize_allocations(parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    issues: list[RowIssue] = []
    grouped: dict[str, list[tuple[int, Row]]] = defaultdict(list)
    for line_no, values in _rows(parsed, T.SETTLEMENT_ALLOCATIONS, mapping, opts, issues):
        values.setdefault("source", opts.default_source)
        if "order_id" in values:
            values.setdefault("allocation_ref", f"{values['source']}:{values['order_id']}")
        grouped[_key_or_issue(line_no, values, ["carrier", "settlement_ref", "allocation_ref"], issues)].append(
            (line_no, values))

    def build(key: str, items):  # type: ignore[no-untyped-def]
        merged, conflicts = _merge_consistent(
            [v for _, v in items],
            ("carrier", "settlement_ref", "source", "order_id", "allocated_amount", "allocation_ref", "note"))
        gi = [RowIssue(items[0][0], key, "DUPLICATE_CONFLICT", c, "Valeurs différentes pour une même allocation.")
              for c in conflicts]
        amt = merged.get("allocated_amount")
        if amt is not None and amt == 0:
            gi.append(RowIssue(items[0][0], key, "INVALID_MONEY", "allocated_amount", "Montant alloué nul."))
        if amt is not None and amt < 0 and not merged.get("note"):
            gi.append(RowIssue(items[0][0], key, "INVALID_MONEY", "allocated_amount",
                               "Un montant négatif est une correction : une note explicative est obligatoire."))
        return merged, gi

    groups, rejected = _finish(grouped, issues, build)
    return NormalizedFile(groups, issues, parsed.row_count, rejected, {})


NORMALIZERS = {
    T.ORDERS: normalize_orders,
    T.PRODUCTS: normalize_products,
    T.DELIVERY: normalize_delivery,
    T.AD_SPEND: normalize_ad_spend,
    T.SETTLEMENTS: normalize_settlements,
    T.SETTLEMENT_ALLOCATIONS: normalize_allocations,
}


def normalize(import_type: T, parsed: ParsedCsv, mapping: dict[str, str], opts: ImportOptions) -> NormalizedFile:
    validate_mapping(import_type, parsed.headers, mapping, opts)
    return NORMALIZERS[import_type](parsed, mapping, opts)
