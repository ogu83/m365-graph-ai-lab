"""The multi-tenant leak: Microsoft authenticates anyone, our API must not serve anyone."""

import pytest

from app.auth import TenantNotOnboarded, TokenError, check_tenant
from tests.conftest import CLIENT_ID, TENANT_A, TENANT_B, TENANT_C, make_token


def test_valid_token_from_active_tenant_passes(validator, store):
    claims = validator.validate(make_token(TENANT_A))
    assert check_tenant(claims, store)["tid"] == TENANT_A


def test_tenant_c_is_authenticated_but_not_a_customer(validator, store):
    claims = validator.validate(make_token(TENANT_C))  # signature, aud, iss all fine
    with pytest.raises(TenantNotOnboarded):
        check_tenant(claims, store)


def test_pending_tenant_is_not_admitted(validator, store):
    store.mark_pending(TENANT_B)
    with pytest.raises(TenantNotOnboarded):
        check_tenant(validator.validate(make_token(TENANT_B)), store)


def test_removed_tenant_is_cut_off(validator, store):
    store.activate(TENANT_B, consented_by="admin@tenant-b.test")
    store.set_status(TENANT_B, "removed")
    with pytest.raises(TenantNotOnboarded):
        check_tenant(validator.validate(make_token(TENANT_B)), store)


def test_issuer_must_match_tid(validator):
    # Token claims tenant B but was issued by tenant A's issuer.
    token = make_token(TENANT_B, iss=f"https://login.microsoftonline.com/{TENANT_A}/v2.0")
    with pytest.raises(TokenError, match="issuer does not match tenant"):
        validator.validate(token)


def test_token_for_another_app_is_rejected(validator):
    with pytest.raises(TokenError):
        validator.validate(make_token(TENANT_A, aud="00000003-0000-0000-c000-000000000000"))  # Graph's app id


def test_api_uri_audience_is_accepted(validator):
    assert validator.validate(make_token(TENANT_A, aud=f"api://{CLIENT_ID}"))["tid"] == TENANT_A


def test_expired_token_is_rejected(validator):
    with pytest.raises(TokenError):
        validator.validate(make_token(TENANT_A, exp_in=-60))


def test_tid_is_normalised_to_lower_case(validator, store):
    claims = validator.validate(make_token(TENANT_A.upper()))
    assert claims["tid"] == TENANT_A
    assert check_tenant(claims, store)


def test_api_returns_403_for_tenant_c(client):
    resp = client.get("/api/brief", headers={"Authorization": f"Bearer {make_token(TENANT_C)}"})
    assert resp.status_code == 403
    assert resp.json()["detail"] == "tenant not onboarded"


def test_api_returns_401_without_token(client):
    assert client.get("/api/brief").status_code == 401


def test_api_serves_onboarded_tenant_via_on_behalf_of(client, store, fake_msal, graph_tokens):
    store.activate(TENANT_B, consented_by="admin@tenant-b.test")
    bearer = make_token(TENANT_B, aud=f"api://{CLIENT_ID}")
    resp = client.get("/api/brief", headers={"Authorization": f"Bearer {bearer}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meeting"] == "Q1 renewal"
    assert body["attendees"] == ["sam@partner.test"]  # the user themself is excluded
    assert ("obo", bearer, ["User.Read", "Calendars.Read", "Mail.Read"]) in fake_msal.calls
    assert graph_tokens == ["graph-token-obo"]
