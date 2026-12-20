"""Sign-in flow, the session-based brief, and the Graph client's requests."""

import httpx

from app.config import GRAPH_SCOPES
from app.graph import GraphClient
from tests.conftest import TENANT_A, TENANT_C, make_token


def _sign_in(client, fake_msal, tid, oid="oid-1"):
    fake_msal.auth_result = {"id_token": make_token(tid, oid=oid), "access_token": "graph"}
    fake_msal.accounts = [{"home_account_id": f"{oid}.{tid}"}]
    assert client.get("/login").status_code == 307
    return client.get("/auth/callback?code=abc&state=s1")


def test_msal_reserved_scopes_are_not_requested():
    # MSAL raises ValueError if openid/profile/offline_access are passed explicitly.
    assert not {"openid", "profile", "offline_access"} & set(GRAPH_SCOPES)
    assert not any(s.endswith(".All") for s in GRAPH_SCOPES)


def test_login_uses_delegated_scopes(client, fake_msal):
    client.get("/login?prompt=select_account")
    assert fake_msal.calls[0] == ("initiate", GRAPH_SCOPES, "http://localhost:8000/auth/callback", "select_account")


def test_callback_error_is_shown(client):
    resp = client.get("/auth/callback?error=access_denied&error_description=AADSTS50020%3A+User+account")
    assert resp.status_code == 400
    assert "AADSTS50020" in resp.text


def test_callback_with_wrong_state_is_rejected(client, fake_msal):
    fake_msal.auth_result = {"id_token": make_token(TENANT_A)}
    client.get("/login")
    assert client.get("/auth/callback?code=abc&state=other").status_code == 400


def test_home_tenant_user_gets_brief(client, fake_msal, graph_tokens):
    assert _sign_in(client, fake_msal, TENANT_A).status_code == 303
    resp = client.get("/brief")
    assert resp.status_code == 200
    assert "Q1 renewal" in resp.text
    assert graph_tokens == ["graph-token-silent"]


def test_tenant_c_signs_in_but_brief_is_refused(client, fake_msal):
    assert _sign_in(client, fake_msal, TENANT_C).status_code == 303
    assert "NOT onboarded" in client.get("/").text
    assert client.get("/brief").status_code == 403


def test_logout_clears_session(client, fake_msal):
    _sign_in(client, fake_msal, TENANT_A)
    client.get("/logout")
    assert client.get("/brief").status_code == 401


def _graph_with(handler):
    return GraphClient("tok", http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_graph_messages_filter_escapes_quotes():
    seen = {}

    def handler(request):
        seen["filter"] = request.url.params["$filter"]
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"value": [
            {"subject": "old", "receivedDateTime": "2026-12-01T00:00:00Z"},
            {"subject": "new", "receivedDateTime": "2026-12-10T00:00:00Z"},
        ]})

    msgs = _graph_with(handler).recent_messages_from("o'brien@x.test")
    assert seen["filter"] == "from/emailAddress/address eq 'o''brien@x.test'"
    assert seen["auth"] == "Bearer tok"
    assert [m["subject"] for m in msgs] == ["new", "old"]


def test_graph_calendar_view_window_and_utc():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        seen["prefer"] = request.headers["prefer"]
        return httpx.Response(200, json={"value": []})

    _graph_with(handler).upcoming_events(days=7)
    assert seen["path"] == "/v1.0/me/calendarView"
    assert {"startDateTime", "endDateTime", "$select"} <= seen["params"].keys()
    assert seen["prefer"] == 'outlook.timezone="UTC"'


def test_graph_retries_once_on_429(monkeypatch):
    monkeypatch.setattr("app.graph.time.sleep", lambda s: None)
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"displayName": "A"})

    assert _graph_with(handler).me()["displayName"] == "A"
    assert len(calls) == 2
