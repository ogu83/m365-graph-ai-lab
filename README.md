# m365-graph-ai-lab

Companion code for the **Microsoft 365 AI Integration Lab** video series on [Beyond The Developer](https://www.youtube.com/@BeyondTheDeveloper).

One fictional product, a **meeting-prep assistant** that reads your calendar and recent mail and writes a brief, taken step by step from "works in my own tenant" to something a customer's IT admin will approve.

| Episode | Folder / branch | What it covers | Status |
| --- | --- | --- | --- |
| 1 | `ep1-multitenant-consent` | Multi-tenant Entra ID app, delegated scopes, admin consent, tenant onboarding, per-request tenant gate | Code + tests done |
| 2 | `ep2-graph-mcp-server` | MCP server over Graph (mail, calendar, Teams) as the signed-in user, approval gate on writes | Planned |
| 3 | `ep3-sharepoint-rag` | RAG over SharePoint that respects permissions | Planned |
| 4 | `ep4-copilot-studio-vs-code` | The same agent in Copilot Studio vs custom code | Planned |

## Episode 1 in one paragraph

A Microsoft 365 app is single-tenant by default, so the first user from a customer's company gets `AADSTS50020`. Making it multi-tenant takes two changes (the registration's `signInAudience` and the `/organizations` authority in code). After that, Microsoft will authenticate a user from **any** organization, so this app keeps its own tenant table: a customer's admin grants admin consent, the callback marks the tenant `pending`, an admin of that same tenant signs in, and only then is the tenant `active`. Every protected request checks signature, audience, issuer against `tid`, and that `tid` is active.

## Run episode 1

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows; use .venv/bin/python elsewhere
cd ep1-multitenant-consent
cp ../.env.example .env      # then fill in CLIENT_ID, CLIENT_SECRET, HOME_TENANT_ID
../.venv/Scripts/python -m uvicorn app.main:app --port 8000
../.venv/Scripts/python -m pytest -q                       # 33 tests, no network needed
```

### App registration (Entra admin center, in your own tenant)

1. **App registrations > New registration.** Name: `meeting-prep-assistant`. Supported account types: **Accounts in any organizational directory (Any Microsoft Entra ID tenant - Multitenant)**. Redirect URI (Web): `http://localhost:8000/auth/callback`.
2. **Authentication:** add a second Web redirect URI, `http://localhost:8000/consent/callback`.
3. **Certificates & secrets:** new client secret, copy the value into `.env` as `CLIENT_SECRET`.
4. **API permissions:** Microsoft Graph, **Delegated**: `User.Read`, `Calendars.Read`, `Mail.Read`, plus `openid`, `profile`, `offline_access`. Do not add Application permissions. See [docs/permissions-matrix.md](docs/permissions-matrix.md).
5. Optional, for the `/api/brief` bearer-token path: **Expose an API**, set the Application ID URI to `api://<client-id>`, add a scope `access_as_user`.
6. Copy the Application (client) ID into `CLIENT_ID` and your Directory (tenant) ID into `HOME_TENANT_ID`.

To reproduce the "before" state from the episode, set the registration back to single-tenant and run with `AUTHORITY_TENANT=<your tenant id>`.

### Test tenants

| Tenant | Role | Needs |
| --- | --- | --- |
| A | Yours, owns the app registration | Any Entra tenant |
| B | The customer who onboards | A mailbox and calendar (for example a Microsoft 365 Business Basic trial) |
| C | Never onboarded, proves the gate | Any Entra tenant, no mailbox needed |

## Routes

| Route | Purpose |
| --- | --- |
| `GET /` | Sign-in status, tenant, onboarded or not |
| `GET /login`, `GET /auth/callback` | MSAL auth code flow against `/organizations` |
| `GET /onboard`, `GET /consent/callback` | Admin consent, then admin sign-in to activate the tenant |
| `GET /brief` | Meeting brief for the signed-in user (session) |
| `GET /api/brief` | Same, for an API caller with a bearer token for this app (on-behalf-of flow to Graph) |

Tenant table CLI: `python -m app.tenants_cli list` and `python -m app.tenants_cli status <tenant-id> removed`.

Optional Claude summary on top of the brief: set `BRIEF_USE_CLAUDE=1` and sign in with `ant auth login` (or set `ANTHROPIC_API_KEY`). Email previews are passed to the model as untrusted data.

## Docs for the customer's IT admin

- [docs/permissions-matrix.md](docs/permissions-matrix.md): every scope, delegated or application, and why
- [docs/admin-consent-guide.md](docs/admin-consent-guide.md): the one page an admin reads before clicking Accept

## License

MIT
