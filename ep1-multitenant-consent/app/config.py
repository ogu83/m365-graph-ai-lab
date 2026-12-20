"""Settings for the episode 1 app, read from environment variables (or a .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

LOGIN_HOST = "https://login.microsoftonline.com"

# Delegated, read-only Graph scopes. MSAL adds openid, profile and offline_access
# itself and raises ValueError if you pass them, so they are not listed here.
GRAPH_SCOPES = ["User.Read", "Calendars.Read", "Mail.Read"]


@dataclass(frozen=True)
class Settings:
    client_id: str
    client_secret: str
    # "organizations" for the multi-tenant app. Set AUTHORITY_TENANT=<your tenant id>
    # to reproduce the single-tenant "before" state from the episode.
    authority_tenant: str = "organizations"
    redirect_uri: str = "http://localhost:8000/auth/callback"
    consent_redirect_uri: str = "http://localhost:8000/consent/callback"
    session_secret: str = "change-me"
    db_path: str = "tenants.db"
    # Your own tenant (tenant A) is onboarded automatically at startup.
    home_tenant_id: str = ""
    # Off by default so the demo never spends API credits unless asked to.
    use_claude: bool = False
    graph_scopes: list[str] = field(default_factory=lambda: list(GRAPH_SCOPES))

    @property
    def authority(self) -> str:
        return f"{LOGIN_HOST}/{self.authority_tenant}"

    @property
    def accepted_audiences(self) -> list[str]:
        # ID tokens carry the client id; access tokens for an exposed API may carry
        # either the client id (v2 tokens) or the api:// application ID URI.
        return [self.client_id, f"api://{self.client_id}"]


def get_settings() -> Settings:
    return Settings(
        client_id=os.environ.get("CLIENT_ID", ""),
        client_secret=os.environ.get("CLIENT_SECRET", ""),
        authority_tenant=os.environ.get("AUTHORITY_TENANT", "organizations"),
        redirect_uri=os.environ.get("REDIRECT_URI", "http://localhost:8000/auth/callback"),
        consent_redirect_uri=os.environ.get("CONSENT_REDIRECT_URI", "http://localhost:8000/consent/callback"),
        session_secret=os.environ.get("SESSION_SECRET", "change-me"),
        db_path=os.environ.get("TENANTS_DB", "tenants.db"),
        home_tenant_id=os.environ.get("HOME_TENANT_ID", ""),
        use_claude=os.environ.get("BRIEF_USE_CLAUDE", "0") == "1",
    )
