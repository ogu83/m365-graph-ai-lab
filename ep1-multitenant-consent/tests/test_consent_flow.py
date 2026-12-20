"""Admin consent and the two-step onboarding: callback marks pending, admin sign-in activates."""

from urllib.parse import parse_qs, urlparse

from consent.admin_consent import build_admin_consent_url
from tests.conftest import TENANT_A, TENANT_B, TENANT_C, make_token


def _start_onboarding(client):
    resp = client.get("/onboard")
    assert resp.status_code == 307
    return parse_qs(urlparse(resp.headers["location"]).query)["state"][0]


def test_admin_consent_url_shape(settings):
    url = build_admin_consent_url(settings, state="xyz")
    parsed = urlparse(url)
    assert parsed.netloc == "login.microsoftonline.com"
    assert parsed.path == "/organizations/v2.0/adminconsent"
    q = parse_qs(parsed.query)
    assert q["client_id"] == [settings.client_id]
    assert q["scope"] == ["https://graph.microsoft.com/.default"]
    assert q["redirect_uri"] == [settings.consent_redirect_uri]
    assert q["state"] == ["xyz"]


def test_admin_consent_url_can_target_one_tenant(settings):
    assert "/contoso.onmicrosoft.com/v2.0/adminconsent" in build_admin_consent_url(settings, "s", "contoso.onmicrosoft.com")


def test_callback_rejects_forged_state(client, store):
    _start_onboarding(client)
    resp = client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state=forged")
    assert resp.status_code == 400
    assert store.get(TENANT_B) is None


def test_callback_without_a_started_flow_is_rejected(client, store):
    resp = client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state=anything")
    assert resp.status_code == 400
    assert store.get(TENANT_B) is None


def test_state_is_single_use(client):
    state = _start_onboarding(client)
    assert client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state={state}").status_code == 303
    assert client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state={state}").status_code == 400


def test_admin_cancel_shows_error(client, store):
    state = _start_onboarding(client)
    resp = client.get(f"/consent/callback?error=access_denied&error_description=AADSTS65004&state={state}")
    assert resp.status_code == 400
    assert "access_denied" in resp.text
    assert store.get(TENANT_B) is None


def test_callback_marks_pending_not_active(client, store):
    state = _start_onboarding(client)
    resp = client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state={state}")
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login?prompt=select_account"
    assert store.get(TENANT_B).status == "pending"
    assert not store.is_active(TENANT_B)


def _finish_sign_in(client, fake_msal, tid, upn):
    fake_msal.auth_result = {"id_token": make_token(tid, upn=upn), "access_token": "graph"}
    client.get("/login")
    return client.get("/auth/callback?code=abc&state=s1")


def test_admin_sign_in_from_same_tenant_activates(client, store, fake_msal):
    state = _start_onboarding(client)
    client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state={state}")
    resp = _finish_sign_in(client, fake_msal, TENANT_B, "admin@tenant-b.test")
    assert resp.status_code == 303
    tenant = store.get(TENANT_B)
    assert tenant.status == "active"
    assert tenant.consented_by == "admin@tenant-b.test"
    assert tenant.consented_at


def test_sign_in_from_other_tenant_does_not_activate(client, store, fake_msal):
    state = _start_onboarding(client)
    client.get(f"/consent/callback?tenant={TENANT_B}&admin_consent=True&state={state}")
    resp = _finish_sign_in(client, fake_msal, TENANT_C, "someone@tenant-c.test")
    assert resp.status_code == 400
    assert store.get(TENANT_B).status == "pending"
    assert not store.is_active(TENANT_C)


def test_mark_pending_never_downgrades_active(store):
    store.mark_pending(TENANT_A)  # home tenant, active since startup
    assert store.is_active(TENANT_A)


def test_removed_tenant_can_re_onboard(store):
    store.activate(TENANT_B, consented_by="a")
    store.set_status(TENANT_B, "removed")
    store.mark_pending(TENANT_B)
    assert store.get(TENANT_B).status == "pending"
