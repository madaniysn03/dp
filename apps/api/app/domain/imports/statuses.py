"""Normalisation des statuts et canaux ; règle de mise à jour des statuts (CDC §6.2, §7.3).

Le dictionnaire par défaut ne contient que des libellés NON ambigus. Les libellés ambigus
(ex. « retourné », qui peut désigner un refus renvoyé à l'expéditeur ou un retour après
livraison) ne sont pas devinés : ils doivent être associés explicitement par l'utilisateur.
"""

from datetime import datetime

from app.domain.enums import AdChannel
from app.domain.enums import OrderStatus as S
from app.domain.imports.values import fold

DEFAULT_STATUS_MAP: dict[str, S] = {
    **{k: S.NEW for k in ("new", "nouvelle", "nouveau", "pending", "en attente", "open")},
    **{k: S.CONFIRMED for k in ("confirmed", "confirmee", "confirme", "confirmation ok")},
    **{k: S.SHIPPED for k in ("shipped", "expediee", "expedie", "en transit", "in transit", "en cours de livraison",
                              "out for delivery", "en livraison", "ramasse", "picked up", "fulfilled")},
    **{k: S.DELIVERED for k in ("delivered", "livree", "livre", "livraison effectuee")},
    **{k: S.REFUSED for k in ("refused", "refusee", "refuse", "refus", "livraison echouee", "failed delivery",
                              "refuse par le client")},
    **{k: S.RETURNED for k in ("retour apres livraison", "returned after delivery")},
    **{k: S.CANCELLED for k in ("cancelled", "canceled", "annulee", "annule", "annulation")},
}


def normalize_status(raw: str | None, custom: dict[str, str] | None = None) -> S | None:
    """Statut normalisé, ou None si le libellé n'est pas reconnu (→ UNKNOWN + anomalie)."""
    if raw is None or not raw.strip():
        return None
    key = fold(raw)
    if custom:
        for k, v in custom.items():
            if fold(k) == key:
                return S(v)
    return DEFAULT_STATUS_MAP.get(key)


_CHANNELS = {
    **{k: AdChannel.META for k in ("meta", "facebook", "instagram", "fb", "ig", "meta ads", "facebook ads")},
    **{k: AdChannel.TIKTOK for k in ("tiktok", "tik tok", "tiktok ads")},
    **{k: AdChannel.GOOGLE for k in ("google", "google ads", "adwords", "youtube")},
    **{k: AdChannel.OTHER for k in ("other", "autre", "autres")},
}


def normalize_channel(raw: str) -> AdChannel | None:
    return _CHANNELS.get(fold(raw))


# Rang d'avancement pour comparer deux statuts sans horodatage.
_RANK = {S.NEW: 0, S.CONFIRMED: 1, S.CANCELLED: 2, S.SHIPPED: 2, S.DELIVERED: 3, S.REFUSED: 3, S.RETURNED: 4}
_ALLOWED_FORWARD = {
    S.NEW: {S.CONFIRMED, S.SHIPPED, S.DELIVERED, S.REFUSED, S.RETURNED, S.CANCELLED},
    S.CONFIRMED: {S.SHIPPED, S.DELIVERED, S.REFUSED, S.RETURNED, S.CANCELLED},
    S.SHIPPED: {S.DELIVERED, S.REFUSED, S.RETURNED},
    S.DELIVERED: {S.RETURNED},
    S.REFUSED: set(),
    S.RETURNED: set(),
    S.CANCELLED: set(),
    S.UNKNOWN: {S.NEW, S.CONFIRMED, S.SHIPPED, S.DELIVERED, S.REFUSED, S.RETURNED, S.CANCELLED},
}


class StatusDecision:
    APPLY = "APPLY"
    UNCHANGED = "UNCHANGED"
    STALE = "STALE"  # événement plus ancien que l'état connu : ignoré
    CONFLICT = "CONFLICT"  # non comparable : signalé, non appliqué


def decide_status(
    current: S, current_at: datetime | None, incoming: S, incoming_at: datetime | None
) -> str:
    if incoming == current:
        return StatusDecision.UNCHANGED
    if incoming == S.UNKNOWN:
        # Un libellé inconnu ne dégrade jamais un statut connu.
        return StatusDecision.CONFLICT if current != S.UNKNOWN else StatusDecision.UNCHANGED
    if current_at is not None and incoming_at is not None:
        return StatusDecision.APPLY if incoming_at >= current_at else StatusDecision.STALE
    # Sans horodatages comparables : seules les transitions normales vers l'avant sont appliquées.
    if incoming in _ALLOWED_FORWARD[current]:
        return StatusDecision.APPLY
    return StatusDecision.CONFLICT
