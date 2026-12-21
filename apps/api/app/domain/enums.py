"""Énumérations métier (contractuelles, cf. docs/business-rules.md)."""

from enum import StrEnum


class OrderStatus(StrEnum):
    NEW = "NEW"
    CONFIRMED = "CONFIRMED"
    SHIPPED = "SHIPPED"
    DELIVERED = "DELIVERED"
    REFUSED = "REFUSED"
    RETURNED = "RETURNED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"


class MemberRole(StrEnum):
    OWNER = "OWNER"
    MEMBER = "MEMBER"
    ANALYST = "ANALYST"  # lecture seule — modèle prêt, interface P1


class AdChannel(StrEnum):
    META = "META"
    TIKTOK = "TIKTOK"
    GOOGLE = "GOOGLE"
    OTHER = "OTHER"


class AdCoverageStatus(StrEnum):
    CONFIRMED_COMPLETE = "CONFIRMED_COMPLETE"  # toutes les dépenses de la période sont saisies
    CONFIRMED_NONE = "CONFIRMED_NONE"  # aucune dépense sur la période, confirmé


class ImportType(StrEnum):
    ORDERS = "ORDERS"
    PRODUCTS = "PRODUCTS"
    DELIVERY = "DELIVERY"
    AD_SPEND = "AD_SPEND"
    SETTLEMENTS = "SETTLEMENTS"
    SETTLEMENT_ALLOCATIONS = "SETTLEMENT_ALLOCATIONS"


class ImportState(StrEnum):
    DRAFT = "DRAFT"
    PREVIEWED = "PREVIEWED"
    COMMITTING = "COMMITTING"
    COMMITTED = "COMMITTED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class LeadState(StrEnum):
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    CONVERTED = "CONVERTED"
    REJECTED = "REJECTED"


class StatusSource(StrEnum):
    IMPORT = "IMPORT"
    MANUAL = "MANUAL"
    SYSTEM = "SYSTEM"
