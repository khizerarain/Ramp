"""Identity-provider adapters. The action engine depends only on IdentityProvider."""
import time
from typing import Callable, Protocol
from urllib.parse import quote

import httpx

from app.config import settings

RETRYABLE = {429, 500, 502, 503, 504}


class IdPError(Exception):
    """The provider refused the request; retrying will not help."""


class IdPUnavailable(IdPError):
    """The provider could not be reached or kept failing transiently."""


class IdentityProvider(Protocol):
    name: str

    def unlock(self, email: str, idempotency_key: str) -> dict: ...


class MockIdP:
    name = "mock"

    def unlock(self, email: str, idempotency_key: str) -> dict:
        return {"provider": self.name, "email": email, "unlocked": True, "key": idempotency_key}


class HttpIdP:
    """REST adapter. Every retry reuses the same Idempotency-Key, so a timeout after the
    provider already unlocked the account cannot cause a second unlock."""

    name = "http"

    def __init__(self, base_url: str, token: str, timeout: float = 5.0, attempts: int = 3,
                 client: httpx.Client | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.attempts = attempts
        self.client = client or httpx.Client(timeout=timeout)
        self.sleep = sleep

    def unlock(self, email: str, idempotency_key: str) -> dict:
        url = f"{self.base_url}/v1/users/{quote(email, safe='')}/unlock"
        headers = {"Authorization": f"Bearer {self.token}", "Idempotency-Key": idempotency_key}
        last = ""
        for attempt in range(1, self.attempts + 1):
            try:
                r = self.client.post(url, headers=headers)
            except httpx.TransportError as e:
                last = f"{type(e).__name__}: {e}"
            else:
                if r.status_code < 400:
                    return {"provider": self.name, "attempts": attempt, **r.json()}
                if r.status_code not in RETRYABLE:
                    raise IdPError(f"identity provider returned {r.status_code}: {r.text[:200]}")
                last = f"HTTP {r.status_code}"
            if attempt < self.attempts:
                self.sleep(0.5 * 2 ** (attempt - 1))
        raise IdPUnavailable(f"identity provider unavailable after {self.attempts} attempts ({last})")


def get_idp() -> IdentityProvider:
    if settings.idp_provider == "http":
        return HttpIdP(settings.idp_base_url, settings.idp_api_token, settings.idp_timeout_seconds)
    if settings.idp_provider == "mock":
        return MockIdP()
    raise ValueError(f"Unknown IDP_PROVIDER '{settings.idp_provider}'")
