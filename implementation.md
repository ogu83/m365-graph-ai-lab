# Implementation map

Maps every screen or demo cue in the episode scripts to the file that backs it, plus a pre-recording checklist per episode.

## Episode 1: Why your Microsoft 365 AI app fails in your customer's tenant

| Demo cue | File / setup | Must show | Covered by tests |
| --- | --- | --- | --- |
| Demo 1: single-tenant failure | Registration set to single-tenant; run with `AUTHORITY_TENANT=<tenant A id>` | Tenant B user gets AADSTS50020 (Microsoft page or `/auth/callback` error page) | `test_callback_error_is_shown` (rendering only) |
| Demo 2: the /organizations trap | Same single-tenant registration, `AUTHORITY_TENANT=organizations` | AADSTS50194 | live only |
| Demo 3: admin consent | Registration multi-tenant; `consent/admin_consent.py` (`/onboard`, `/consent/callback`) | Tenant B admin consent screen with the unverified-publisher label; callback marks the tenant pending; admin sign-in activates it | `test_consent_flow.py` (all) |
| Demo 4: enterprise app in tenant B | Entra admin center of tenant B > Enterprise applications | The service principal and its granted delegated permissions | live only |
| Demo 5: tenant gate | `app/auth.py` `require_onboarded_tenant`, `check_tenant` | Tenant C user signs in at Microsoft, home page says NOT onboarded, `/brief` returns 403 | `test_tenant_c_signs_in_but_brief_is_refused`, `test_api_returns_403_for_tenant_c` |
| Demo 6: meeting brief | `app/main.py` `/brief`, `app/graph.py`, `app/brief.py` | Tenant B user gets a brief from their own calendar and mail | `test_home_tenant_user_gets_brief`, `test_api_serves_onboarded_tenant_via_on_behalf_of` |
| Tenant table | `app/schema.sql`, `python -m app.tenants_cli list` | Rows with pending / active / removed | `test_tenant_gate.py`, `test_consent_flow.py` |
| Off switch | `python -m app.tenants_cli status <tid> removed` | Tenant B refused right after | `test_removed_tenant_is_cut_off` |
| Admin docs | `docs/permissions-matrix.md`, `docs/admin-consent-guide.md` | The five admin questions answered | n/a |

### Pre-recording checklist

- [ ] Three tenants ready: A (owns the app), B (mailbox + a meeting with an external attendee in the next 7 days + a few emails from that attendee), C (any Entra tenant)
- [ ] App registration created per README; both redirect URIs added; delegated permissions only
- [ ] `.env` filled; `python -m pytest -q` green
- [ ] Demo 1 and Demo 2 run live; note the exact error text and update the script/slides if it differs
- [ ] Demo 3: unverified-publisher label visible on tenant B's consent screen; screenshot it
- [ ] Demo 5: tenant C home page shows "NOT onboarded", `/brief` shows 403
- [ ] Demo 6: tenant B brief shows the real meeting and threads
- [ ] `tenants.db` reset before the take (`del tenants.db`), so the table starts with only tenant A
- [ ] No real tenant IDs, client secrets or customer email addresses visible on screen
