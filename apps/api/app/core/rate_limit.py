"""Limitation de débit en mémoire (fenêtre glissante par clé).

Suffisant pour une instance unique (pilote). Plusieurs instances ⇒ compteur partagé à prévoir (limite documentée).
Derrière un proxy, l'adresse cliente doit être fournie par un proxy de confiance (uvicorn --proxy-headers).
"""

import threading
import time
from collections import deque

from fastapi import Request

from app.core.errors import ApiError


class RateLimiter:
    def __init__(self, limit: int, window_s: float) -> None:
        self.limit, self.window = limit, window_s
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(q[0] + self.window - now) + 1
                raise ApiError(429, "RATE_LIMITED", f"Trop de demandes. Réessayez dans {retry} s.")
            q.append(now)
            if len(self._hits) > 10_000:  # borne mémoire
                for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window]:
                    del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


leads_limiter = RateLimiter(limit=5, window_s=3600)
public_demo_limiter = RateLimiter(limit=300, window_s=60)


# Par utilisateur authentifié : protège les opérations coûteuses (analyse/aperçu/validation d'import, exports CSV).
imports_limiter = RateLimiter(limit=60, window_s=600)
exports_limiter = RateLimiter(limit=60, window_s=600)

ALL_LIMITERS = (leads_limiter, public_demo_limiter, imports_limiter, exports_limiter)
