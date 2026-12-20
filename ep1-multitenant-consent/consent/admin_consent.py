"""Admin consent: the URL a customer's administrator opens, and the callback.

Flow:
    1. /onboard builds the admin consent URL (client_id, scope, redirect_uri, state)
    2. The customer's admin signs in to THEIR tenant and sees the permission list
    3. They accept; Entra creates our service principal in their tenant
    4. Entra redirects to /consent/callback?tenant=<tid>&admin_consent=True&state=...

The callback's query string is not authenticated: anyone can type a URL with
admin_consent=True. The state value (single use, bound to the browser session) proves
the callback belongs to a flow we started. The tenant is stored as 'pending', and only
becomes 'active' after an admin of that tenant signs in (see app/main.py).
"""

from __future__ import annotations

import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.config import LOGIN_HOST, Settings

GRAPH_DEFAULT_SCOPE = "https://graph.microsoft.com/.default"

router = APIRouter()


def build_admin_consent_url(settings: Settings, state: str, tenant: str = "organizations") -> str:
    """tenant='organizations' lets the admin sign in to their own tenant.

    Pass a specific tenant id or domain to send the admin straight to that tenant.
    scope=.default asks for every permission statically configured on the app
    registration (API permissions blade), which is what an admin approves.
    """
    query = urlencode(
        {
            "client_id": settings.client_id,
            "scope": GRAPH_DEFAULT_SCOPE,
            "redirect_uri": settings.consent_redirect_uri,
            "state": state,
        }
    )
    return f"{LOGIN_HOST}/{tenant}/v2.0/adminconsent?{query}"


@router.get("/onboard")
def onboard(request: Request, tenant: str = "organizations") -> RedirectResponse:
    state = secrets.token_urlsafe(24)
    request.session["consent_state"] = state
    return RedirectResponse(build_admin_consent_url(request.app.state.settings, state, tenant))


@router.get("/consent/callback", response_model=None)
def consent_callback(
    request: Request,
    state: str = "",
    tenant: str = "",
    admin_consent: str = "",
    error: str = "",
    error_description: str = "",
) -> RedirectResponse | HTMLResponse:
    expected = request.session.pop("consent_state", None)  # single use
    if not expected or not secrets.compare_digest(state, expected):
        raise HTTPException(400, "invalid or reused state")

    if error:
        # e.g. access_denied when the admin clicks Cancel
        return HTMLResponse(
            f"<h1>Consent not granted</h1><p><code>{_esc(error)}</code></p><p>{_esc(error_description)}</p>",
            status_code=400,
        )
    if admin_consent != "True" or not tenant:
        raise HTTPException(400, "consent not granted")

    request.app.state.tenants.mark_pending(tenant)
    request.session["pending_onboarding"] = tenant.lower()
    # Step 2 of onboarding: an admin of that tenant signs in, so we learn who
    # consented and confirm the tenant id from a signed token, not a query string.
    return RedirectResponse("/login?prompt=select_account", status_code=303)


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
