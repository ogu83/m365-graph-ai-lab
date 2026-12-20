"""Sign-in, token caches and the per-request tenant gate.

The rule this file enforces: Microsoft will authenticate a user from ANY organization
once the app is multi-tenant. A valid token proves who the user is. It does not prove
the user's organization is your customer. Every protected request therefore checks:

    1. signature (Entra signing keys), expiry, audience = this app
    2. issuer matches the token's own tid claim (v2.0 issuer format)
    3. tid is in the tenant table with status 'active'

Only tokens issued to THIS app are validated here (ID tokens, or access tokens for this
app's exposed API). Graph access tokens are meant for Graph; never parse them.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable, Protocol

import jwt
import msal
from fastapi import HTTPException, Request

from app.config import LOGIN_HOST, Settings
from app.tenants import TenantStore

JWKS_URL = f"{LOGIN_HOST}/common/discovery/v2.0/keys"


class SigningKeySource(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


class TokenError(Exception):
    """Token is invalid: the caller is not authenticated (HTTP 401)."""


class TenantNotOnboarded(Exception):
    """Token is valid but its tenant is not an active customer (HTTP 403)."""


def expected_issuer(tid: str) -> str:
    return f"{LOGIN_HOST}/{tid}/v2.0"


class TokenValidator:
    def __init__(self, audiences: list[str], keys: SigningKeySource | None = None):
        self.audiences = audiences
        self.keys = keys or jwt.PyJWKClient(JWKS_URL, cache_keys=True)

    def validate(self, token: str) -> dict[str, Any]:
        try:
            signing_key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audiences,
                options={"require": ["exp", "iat", "iss", "aud", "tid"]},
                # The issuer depends on the tenant, so it is checked below against tid.
            )
        except jwt.PyJWTError as exc:
            raise TokenError(str(exc)) from exc

        tid = str(claims["tid"]).lower()
        if claims["iss"].lower() != expected_issuer(tid):
            raise TokenError("issuer does not match tenant")
        claims["tid"] = tid
        return claims


def check_tenant(claims: dict[str, Any], tenants: TenantStore) -> dict[str, Any]:
    if not tenants.is_active(claims["tid"]):
        raise TenantNotOnboarded(claims["tid"])
    return claims


# -- Token caches ---------------------------------------------------------------
# One MSAL cache per signed-in session, never shared across users. MSAL keys each
# account by home_account_id = "<oid>.<tid>". In-memory here for the demo; a real
# deployment stores the serialized cache encrypted, per user.

class TokenCacheStore:
    def __init__(self) -> None:
        self._caches: dict[str, msal.SerializableTokenCache] = {}
        self._lock = threading.Lock()

    def for_session(self, sid: str) -> msal.SerializableTokenCache:
        with self._lock:
            return self._caches.setdefault(sid, msal.SerializableTokenCache())

    def drop(self, sid: str) -> None:
        with self._lock:
            self._caches.pop(sid, None)


MsalFactory = Callable[[msal.TokenCache | None], Any]


def default_msal_factory(settings: Settings) -> MsalFactory:
    """Build lazily: MSAL fetches the authority's metadata when the app is created."""

    def build(cache: msal.TokenCache | None = None) -> msal.ConfidentialClientApplication:
        return msal.ConfidentialClientApplication(
            settings.client_id,
            authority=settings.authority,  # .../organizations for the multi-tenant app
            client_credential=settings.client_secret,
            token_cache=cache,
        )

    return build


@dataclass
class AuthContext:
    claims: dict[str, Any]
    bearer_token: str | None  # set when the caller used Authorization: Bearer


def bearer_from(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def require_onboarded_tenant(request: Request) -> AuthContext:
    """FastAPI dependency used by every protected route."""
    state = request.app.state
    bearer = bearer_from(request)
    token = bearer or request.session.get("id_token")
    if not token:
        raise HTTPException(401, "not signed in")
    try:
        claims = state.validator.validate(token)
        check_tenant(claims, state.tenants)
    except TokenError as exc:
        raise HTTPException(401, f"invalid token: {exc}") from exc
    except TenantNotOnboarded as exc:
        raise HTTPException(403, "tenant not onboarded") from exc
    return AuthContext(claims=claims, bearer_token=bearer)
