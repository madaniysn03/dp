"""Champs cibles par type d'import, suggestions de mapping et exclusion des données personnelles."""

import re
from dataclasses import dataclass

from app.domain.enums import ImportType as T
from app.domain.imports.values import fold


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    kind: str  # text | id | money | money_signed | int | date | datetime | bool | status | channel
    required: bool = False
    synonyms: tuple[str, ...] = ()
    help: str | None = None


F = FieldSpec
ORDER_FIELDS = (
    F("source", "Source (boutique)", "text", synonyms=("source", "plateforme", "platform", "boutique", "store"),
      help="Facultatif si une source par défaut est choisie."),
    F("order_id", "ID commande", "id", True, ("order id", "order", "id commande", "commande", "numero commande",
                                                 "order number", "name", "order name", "reference", "ref")),
    F("order_line_id", "ID ligne", "id", synonyms=("line id", "line item id", "id ligne", "lineitem id")),
    F("created_at", "Date de création", "datetime", True, ("created at", "date", "date commande", "order date",
                                                            "date de creation", "created")),
    F("raw_status", "Statut", "status", True, ("status", "statut", "etat", "fulfillment status", "order status")),
    F("status_event_at", "Date du statut", "datetime", synonyms=("status date", "date statut", "updated at")),
    F("sku", "SKU", "id", True, ("sku", "lineitem sku", "reference produit", "code produit", "product sku")),
    F("product_name", "Nom du produit", "text", synonyms=("product", "produit", "lineitem name", "product name",
                                                          "nom produit", "title")),
    F("quantity", "Quantité", "int", True, ("quantity", "quantite", "qty", "lineitem quantity", "qte")),
    F("unit_sale_price", "Prix unitaire de vente", "money", True, ("price", "prix", "unit price", "lineitem price",
                                                                   "prix unitaire", "prix de vente")),
    F("line_discount", "Remise de ligne", "money", synonyms=("lineitem discount", "remise ligne", "line discount")),
    F("order_discount", "Remise de commande", "money", synonyms=("discount amount", "remise", "discount",
                                                                 "remise commande")),
    F("shipping_charge", "Livraison facturée au client", "money", synonyms=("shipping", "frais livraison client",
                                                                            "livraison", "shipping charge")),
    F("refund_amount", "Remboursement", "money", synonyms=("refunded amount", "remboursement", "refund")),
    F("lost_quantity", "Quantité perdue", "int", synonyms=("lost quantity", "quantite perdue"),
      help="Unités non récupérables (refus/retour)."),
    F("channel", "Canal", "channel", synonyms=("channel", "canal", "utm source")),
    F("campaign_key", "Campagne", "text", synonyms=("campaign", "campagne", "utm campaign")),
    F("tracking_id", "N° de suivi", "id", synonyms=("tracking", "tracking number", "numero suivi", "code suivi")),
    F("carrier", "Transporteur", "text", synonyms=("carrier", "transporteur", "livreur", "shipping company")),
    F("currency", "Devise", "text", synonyms=("currency", "devise")),
)

PRODUCT_FIELDS = (
    F("sku", "SKU", "id", True, ("sku", "reference", "code produit", "reference produit")),
    F("unit_cost", "Coût unitaire d'achat", "money", True, ("unit cost", "cout", "cout unitaire", "prix achat",
                                                            "cost", "cost per item", "cout d achat")),
    F("name", "Nom", "text", synonyms=("name", "nom", "produit", "title", "product")),
    F("variant", "Variante", "text", synonyms=("variant", "variante", "option")),
)

DELIVERY_FIELDS = (
    F("source", "Source (boutique)", "text", synonyms=("source", "plateforme", "boutique")),
    F("order_id", "ID commande", "id", synonyms=("order id", "id commande", "commande", "reference commande",
                                                 "ref commande", "order")),
    F("tracking_id", "N° de suivi", "id", synonyms=("tracking", "tracking number", "numero suivi", "code suivi",
                                                    "code envoi", "awb")),
    F("raw_status", "Statut transporteur", "status", True, ("status", "statut", "etat", "statut colis")),
    F("event_at", "Date de l'événement", "datetime", synonyms=("date", "event date", "date statut",
                                                               "date mise a jour", "updated at")),
    F("carrier", "Transporteur", "text", synonyms=("carrier", "transporteur", "societe de livraison")),
    F("outbound_fee", "Frais aller", "money", synonyms=("frais", "frais livraison", "shipping fee", "frais aller",
                                                        "delivery fee")),
    F("return_fee", "Supplément refus / retour", "money", synonyms=("frais retour", "return fee", "frais refus")),
    F("shipped_at", "Date d'expédition", "datetime", synonyms=("date expedition", "shipped at", "date ramassage")),
    F("delivered_at", "Date de livraison", "datetime", synonyms=("date livraison", "delivered at")),
    F("returned_at", "Date de retour", "datetime", synonyms=("date retour", "returned at")),
    F("collected_amount", "Montant COD collecté", "money", synonyms=("montant collecte", "cod", "montant cod",
                                                                     "collected", "montant encaisse")),
    F("withheld_fees", "Frais retenus par le transporteur", "money", synonyms=("frais retenus", "withheld")),
    F("goods_recovered", "Marchandise récupérable", "bool", synonyms=("recupere", "recovered", "revendable"),
      help="oui = toutes les unités revendables ; non = toutes perdues."),
)

AD_FIELDS = (
    F("spend_date", "Date", "date", True, ("date", "day", "jour", "reporting starts", "date debut")),
    F("channel", "Canal", "channel", True, ("channel", "canal", "platform", "plateforme", "source")),
    F("campaign_key", "Campagne", "text", True, ("campaign", "campagne", "campaign name", "campaign id",
                                                 "nom campagne")),
    F("amount", "Montant dépensé (MAD)", "money", True, ("amount", "spend", "montant", "amount spent",
                                                          "amount spent mad", "depense", "cout")),
    F("sku", "SKU", "id", synonyms=("sku", "produit", "product sku")),
    F("source_reference", "Référence source", "text", synonyms=("reference", "ad set", "adset", "ad set name",
                                                                "ad set id", "niveau")),
    F("currency", "Devise", "text", synonyms=("currency", "devise")),
)

SETTLEMENT_FIELDS = (
    F("carrier", "Transporteur", "text", True, ("carrier", "transporteur")),
    F("settlement_ref", "Référence du versement", "id", True, ("reference", "ref", "settlement", "versement",
                                                               "numero versement", "lot", "batch")),
    F("settlement_date", "Date du versement", "date", True, ("date", "date versement", "date virement",
                                                             "payment date")),
    F("received_amount", "Montant reçu", "money", True, ("amount", "montant", "montant recu", "received",
                                                         "net", "total")),
    F("note", "Note", "text", synonyms=("note", "commentaire", "details")),
)

ALLOCATION_FIELDS = (
    F("carrier", "Transporteur", "text", True, ("carrier", "transporteur")),
    F("settlement_ref", "Référence du versement", "id", True, ("reference versement", "settlement", "versement",
                                                               "lot", "batch")),
    F("source", "Source (boutique)", "text", synonyms=("source", "plateforme")),
    F("order_id", "ID commande", "id", True, ("order id", "id commande", "commande", "reference commande")),
    F("allocated_amount", "Montant alloué", "money_signed", True, ("amount", "montant", "montant alloue",
                                                                   "allocated", "net")),
    F("allocation_ref", "Référence d'allocation", "id", synonyms=("allocation", "ligne", "reference ligne")),
    F("note", "Note de correction", "text", synonyms=("note", "commentaire", "motif")),
)

SPECS: dict[T, tuple[FieldSpec, ...]] = {
    T.ORDERS: ORDER_FIELDS,
    T.PRODUCTS: PRODUCT_FIELDS,
    T.DELIVERY: DELIVERY_FIELDS,
    T.AD_SPEND: AD_FIELDS,
    T.SETTLEMENTS: SETTLEMENT_FIELDS,
    T.SETTLEMENT_ALLOCATIONS: ALLOCATION_FIELDS,
}

# En-têtes de colonnes contenant probablement des données personnelles de clients finaux.
_PII = re.compile(
    r"\b(nom|prenom|name|first name|last name|client|customer|destinataire|recipient|telephone|tel|phone|mobile|"
    r"gsm|whatsapp|adresse|address|rue|street|ville|city|code postal|zip|postal|email|e mail|mail|cin|"
    r"billing|shipping name|shipping address|shipping phone)\b"
)
# Libellés autorisés malgré le motif (champs métier, pas des personnes).
_PII_ALLOWED = {"name", "order name", "product name", "nom produit", "nom", "lineitem name", "campaign name",
                "nom campagne", "ad set name"}


def looks_personal(header: str) -> bool:
    f = fold(header)
    if f in _PII_ALLOWED:
        return False
    return bool(_PII.search(f))


def suggest_mapping(import_type: T, headers: list[str]) -> dict[str, str]:
    """{champ: en-tête} — suggestion exacte par synonymes uniquement ; aucune colonne personnelle."""
    folded = {fold(h): h for h in headers if h}
    out: dict[str, str] = {}
    used: set[str] = set()
    for spec in SPECS[import_type]:
        for cand in (fold(spec.name), fold(spec.label), *spec.synonyms):
            h = folded.get(cand)
            if h and h not in used and not (looks_personal(h) and spec.kind != "text"):
                if spec.name in ("product_name", "name") or not looks_personal(h):
                    out[spec.name] = h
                    used.add(h)
                    break
    return out
