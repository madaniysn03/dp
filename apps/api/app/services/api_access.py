"""Type minimal de l'accès boutique utilisé par les services (évite un import circulaire avec l'API)."""

from typing import Protocol
import uuid

from app.core.security import AuthUser
from app.models import Store


class StoreAccessLike(Protocol):
    user: AuthUser
    store: Store

    @property
    def store_id(self) -> uuid.UUID: ...
