# Episode 1: before and after

## Before: single-tenant

| Setting | Value |
| --- | --- |
| Registration, supported account types | Accounts in this organizational directory only (`signInAudience: AzureADMyOrg`) |
| Code authority | `https://login.microsoftonline.com/<your-tenant-id>` (`AUTHORITY_TENANT=<your tenant id>`) |

What happens:

| Who | Result |
| --- | --- |
| User from tenant A (yours) | Works |
| User from tenant B (customer) | `AADSTS50020`: user account from identity provider does not exist in tenant and cannot access the application |
| Change only the code to `/organizations` | `AADSTS50194`: application is not configured as a multi-tenant application |

## After: multi-tenant with onboarding

| Setting | Value |
| --- | --- |
| Registration, supported account types | Accounts in any organizational directory (`signInAudience: AzureADMultipleOrgs`) |
| Code authority | `https://login.microsoftonline.com/organizations` (default) |
| Tenant table | `app/schema.sql`, statuses `pending`, `active`, `suspended`, `removed` |

Onboarding a customer:

1. Their admin opens `/onboard` (or the admin consent link) and accepts the permissions in their own tenant. Entra creates the service principal (enterprise application) there.
2. `/consent/callback` checks the single-use `state`, stores the tenant as **pending**, and sends the admin to sign in.
3. The admin signs in. If the ID token's `tid` matches the pending tenant, it becomes **active** with `consented_by` set to the admin.

What happens now:

| Who | Microsoft sign-in | Our API |
| --- | --- | --- |
| Tenant A user | OK | OK (home tenant, active at startup) |
| Tenant B user, after onboarding | OK | OK, brief from their own calendar and mail |
| Tenant C user, never onboarded | OK | **403 tenant not onboarded** |
| Tenant B after `status removed` | OK | **403** |

The error codes above are from Microsoft's documentation; confirm each one against a live run before recording.
