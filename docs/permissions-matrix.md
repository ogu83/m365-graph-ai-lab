# Permissions matrix

Every Microsoft Graph permission the meeting-prep assistant requests. All are **delegated** (the app acts as the signed-in user and can never see more than that user can) and **read-only**. The app requests **no application permissions**.

| Permission | Type | Admin consent required by default | Why the product needs it | Episode |
| --- | --- | --- | --- | --- |
| `openid` | Delegated | No | Sign the user in | 1 |
| `profile` | Delegated | No | Name in the sign-in token | 1 |
| `offline_access` | Delegated | No | Refresh token, so the user is not asked to sign in every hour | 1 |
| `User.Read` | Delegated | No | Display name and email for the brief header | 1 |
| `Calendars.Read` | Delegated | No | Upcoming meetings and their attendees | 1 |
| `Mail.Read` | Delegated | No | Recent messages from those attendees | 1 |

"Admin consent required by default" is Microsoft's default for the permission. Your organization's consent policy may still require an administrator to approve any of these, which is the recommended setup for this app.

## What the app does not request, and why

- **Application permissions** (for example application `Mail.Read`): would allow reading every mailbox in the organization without a signed-in user. An AI assistant should never hold that.
- **Any `*.All` scope** (for example `Mail.Read.All`-style or `Files.Read.All`): in Graph these usually reach beyond the signed-in user's own data.
- **Write scopes** (`Mail.Send`, `Calendars.ReadWrite`): not needed for episode 1. If a later version adds them, they will be listed here with the approval step that guards them.
