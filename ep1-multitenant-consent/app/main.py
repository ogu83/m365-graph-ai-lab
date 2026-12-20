"""Meeting-prep assistant, episode 1: a multi-tenant Microsoft 365 app.

Run from the ep1-multitenant-consent folder:

    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import html
import secrets
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app.auth import (
    AuthContext,
    TokenCacheStore,
    TokenError,
    TokenValidator,
    default_msal_factory,
    require_onboarded_tenant,
)
from app.brief import build_brief
from app.config import Settings, get_settings
from app.graph import GraphClient
from app.tenants import TenantStore
from consent.admin_consent import router as consent_router


def _sid(request: Request) -> str:
    return request.session.setdefault("sid", secrets.token_urlsafe(16))


def _page(title: str, body: str, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><title>{html.escape(title)}</title>"
        "<body style='font-family:system-ui;max-width:760px;margin:40px auto;line-height:1.5'>"
        f"<h1>{html.escape(title)}</h1>{body}"
        "<p><a href='/'>Home</a></p></body>",
        status_code=status_code,
    )


def create_app(
    settings: Settings | None = None,
    tenants: TenantStore | None = None,
    validator: TokenValidator | None = None,
    msal_factory: Callable[..., Any] | None = None,
    graph_factory: Callable[[str], GraphClient] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="m365-graph-ai-lab ep1")
    app.add_middleware(SessionMiddleware, secret_key=settings.session_secret, same_site="lax")

    app.state.settings = settings
    app.state.tenants = tenants or TenantStore(settings.db_path)
    app.state.validator = validator or TokenValidator(settings.accepted_audiences)
    app.state.msal_factory = msal_factory or default_msal_factory(settings)
    app.state.graph_factory = graph_factory or GraphClient
    app.state.caches = TokenCacheStore()
    app.state.flows: dict[str, dict] = {}

    if settings.home_tenant_id and not app.state.tenants.is_active(settings.home_tenant_id):
        app.state.tenants.activate(settings.home_tenant_id, consented_by="home tenant")

    app.include_router(consent_router)

    @app.get("/", response_model=None)
    def index(request: Request) -> HTMLResponse | RedirectResponse:
        token = request.session.get("id_token")
        if not token:
            return _page(
                "Meeting-prep assistant",
                "<p><a href='/login'>Sign in with Microsoft</a></p>"
                "<p>IT admin? <a href='/onboard'>Onboard your organization</a></p>",
            )
        try:
            claims = app.state.validator.validate(token)
        except TokenError:
            request.session.pop("id_token", None)
            return RedirectResponse("/login")
        onboarded = app.state.tenants.is_active(claims["tid"])
        status = "onboarded" if onboarded else "NOT onboarded: the API will refuse this tenant"
        return _page(
            "Meeting-prep assistant",
            f"<p>Signed in as <b>{html.escape(claims.get('preferred_username', '?'))}</b></p>"
            f"<p>Tenant <code>{claims['tid']}</code>: {status}</p>"
            "<p><a href='/brief'>Build my meeting brief</a> &middot; <a href='/logout'>Sign out</a></p>",
        )

    @app.get("/login")
    def login(request: Request, prompt: str | None = None) -> RedirectResponse:
        sid = _sid(request)
        msal_app = app.state.msal_factory(app.state.caches.for_session(sid))
        flow = msal_app.initiate_auth_code_flow(
            settings.graph_scopes, redirect_uri=settings.redirect_uri, prompt=prompt
        )
        app.state.flows[sid] = flow
        return RedirectResponse(flow["auth_uri"])

    @app.get("/auth/callback", response_model=None)
    def auth_callback(request: Request):
        sid = _sid(request)
        params = dict(request.query_params)
        if "error" in params:
            # A user from a tenant the app does not admit lands here or on Microsoft's
            # own error page, e.g. AADSTS50020 (single-tenant app) or AADSTS65001/90094
            # (consent needed).
            return _page(
                "Sign-in failed",
                f"<p><code>{html.escape(params['error'])}</code></p>"
                f"<pre style='white-space:pre-wrap'>{html.escape(params.get('error_description', ''))}</pre>",
                status_code=400,
            )
        flow = app.state.flows.pop(sid, None)
        if not flow:
            raise HTTPException(400, "no sign-in in progress")
        msal_app = app.state.msal_factory(app.state.caches.for_session(sid))
        try:
            result = msal_app.acquire_token_by_auth_code_flow(flow, params)
        except ValueError as exc:  # state mismatch, replayed code
            raise HTTPException(400, f"invalid callback: {exc}") from exc
        if "error" in result:
            return _page(
                "Sign-in failed",
                f"<p><code>{html.escape(result['error'])}</code></p>"
                f"<pre style='white-space:pre-wrap'>{html.escape(result.get('error_description', ''))}</pre>",
                status_code=400,
            )

        try:
            claims = app.state.validator.validate(result["id_token"])
        except TokenError as exc:
            raise HTTPException(401, f"invalid ID token: {exc}") from exc
        request.session["id_token"] = result["id_token"]

        pending = request.session.pop("pending_onboarding", None)
        if pending:
            if claims["tid"] != pending:
                return _page(
                    "Onboarding not completed",
                    "<p>You consented for one organization and signed in with another. "
                    "Sign in with an administrator account of the organization you onboarded.</p>",
                    status_code=400,
                )
            app.state.tenants.activate(claims["tid"], consented_by=claims.get("preferred_username"))
        return RedirectResponse("/", status_code=303)

    @app.get("/logout")
    def logout(request: Request) -> RedirectResponse:
        app.state.caches.drop(request.session.get("sid", ""))
        request.session.clear()
        return RedirectResponse("/")

    def graph_token(request: Request, ctx: AuthContext) -> str:
        if ctx.bearer_token:
            # API caller with an access token for THIS app: exchange it on behalf of
            # the user. The Graph token still carries only the user's own access.
            msal_app = app.state.msal_factory(None)
            result = msal_app.acquire_token_on_behalf_of(ctx.bearer_token, settings.graph_scopes)
        else:
            msal_app = app.state.msal_factory(app.state.caches.for_session(_sid(request)))
            home_id = f"{ctx.claims.get('oid')}.{ctx.claims['tid']}"
            account = next((a for a in msal_app.get_accounts() if a.get("home_account_id") == home_id), None)
            result = msal_app.acquire_token_silent(settings.graph_scopes, account=account) if account else None
        if not result or "access_token" not in result:
            raise HTTPException(401, "sign in again")
        return result["access_token"]

    @app.get("/api/brief")
    def api_brief(request: Request, ctx: AuthContext = Depends(require_onboarded_tenant)) -> dict:
        graph = app.state.graph_factory(graph_token(request, ctx))
        return build_brief(graph, use_claude=settings.use_claude)

    @app.get("/brief", response_class=HTMLResponse)
    def brief_page(request: Request, ctx: AuthContext = Depends(require_onboarded_tenant)) -> HTMLResponse:
        brief = api_brief(request, ctx)
        summary = f"<p>{html.escape(brief['summary'])}</p>" if brief.get("summary") else ""
        return _page("Meeting brief", f"{summary}<pre>{html.escape(brief['text'])}</pre>")

    return app


app = create_app()
