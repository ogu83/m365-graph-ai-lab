import os
import tempfile
import time
from pathlib import Path

# app.main builds a module-level app on import; keep its database out of the repo.
os.environ.setdefault("TENANTS_DB", str(Path(tempfile.gettempdir()) / "m365-lab-import.db"))

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.auth import TokenValidator
from app.config import Settings
from app.main import create_app
from app.tenants import TenantStore

CLIENT_ID = "11111111-1111-1111-1111-111111111111"
TENANT_A = "aaaaaaaa-0000-0000-0000-00000000000a"  # home tenant
TENANT_B = "bbbbbbbb-0000-0000-0000-00000000000b"  # customer
TENANT_C = "cccccccc-0000-0000-0000-00000000000c"  # never onboarded

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _SigningKey:
    key = _KEY.public_key()


class FakeKeys:
    """Stands in for PyJWKClient: returns the test public key for any token."""

    def get_signing_key_from_jwt(self, token):
        return _SigningKey()


def make_token(tid, aud=CLIENT_ID, iss=None, exp_in=3600, oid="oid-1", upn="user@example.test", **extra):
    now = int(time.time())
    claims = {
        "aud": aud,
        "iss": iss or f"https://login.microsoftonline.com/{tid}/v2.0",
        "tid": tid,
        "oid": oid,
        "preferred_username": upn,
        "iat": now,
        "nbf": now,
        "exp": now + exp_in,
        **extra,
    }
    return jwt.encode(claims, _KEY, algorithm="RS256")


class FakeMsalApp:
    """Records calls; returns whatever the test configured."""

    def __init__(self, owner):
        self.owner = owner

    def initiate_auth_code_flow(self, scopes, redirect_uri=None, prompt=None, **kw):
        self.owner.calls.append(("initiate", scopes, redirect_uri, prompt))
        return {"state": "s1", "auth_uri": "https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?x=1"}

    def acquire_token_by_auth_code_flow(self, flow, params):
        if params.get("state") != flow["state"]:
            raise ValueError("state mismatch")
        return self.owner.auth_result

    def get_accounts(self):
        return self.owner.accounts

    def acquire_token_silent(self, scopes, account=None):
        return {"access_token": "graph-token-silent"}

    def acquire_token_on_behalf_of(self, user_assertion, scopes):
        self.owner.calls.append(("obo", user_assertion, scopes))
        return {"access_token": "graph-token-obo"}


class FakeMsal:
    def __init__(self):
        self.calls = []
        self.auth_result = {}
        self.accounts = []

    def __call__(self, cache=None):
        return FakeMsalApp(self)


class FakeGraph:
    def __init__(self, token):
        self.token = token

    def me(self):
        return {"displayName": "Bea Customer", "mail": "bea@tenant-b.test"}

    def upcoming_events(self, **kw):
        return [{
            "subject": "Q1 renewal",
            "start": {"dateTime": "2026-12-22T10:00:00"},
            "attendees": [
                {"emailAddress": {"address": "bea@tenant-b.test"}},
                {"emailAddress": {"address": "sam@partner.test"}},
            ],
        }]

    def recent_messages_from(self, address, top=3):
        return [{"subject": "Pricing for next year", "receivedDateTime": "2026-12-18T09:00:00Z"}]


@pytest.fixture
def settings(tmp_path):
    return Settings(
        client_id=CLIENT_ID,
        client_secret="test-secret",
        session_secret="test-session-secret",
        db_path=str(tmp_path / "tenants.db"),
        home_tenant_id=TENANT_A,
    )


@pytest.fixture
def store(settings):
    store = TenantStore(settings.db_path)
    store.activate(settings.home_tenant_id, consented_by="home tenant")  # as create_app does at startup
    return store


@pytest.fixture
def validator(settings):
    return TokenValidator(settings.accepted_audiences, keys=FakeKeys())


@pytest.fixture
def fake_msal():
    return FakeMsal()


@pytest.fixture
def graph_tokens():
    return []


@pytest.fixture
def client(settings, store, validator, fake_msal, graph_tokens):
    def graph_factory(token):
        graph_tokens.append(token)
        return FakeGraph(token)

    app = create_app(settings, store, validator, fake_msal, graph_factory)
    return TestClient(app, follow_redirects=False)
