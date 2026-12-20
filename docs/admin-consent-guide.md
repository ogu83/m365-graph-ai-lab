# Admin consent guide: meeting-prep assistant

For the Microsoft 365 / Entra ID administrator asked to approve this app. One page, five questions.

## 1. Which permissions does it ask for, and why?

Six delegated, read-only Microsoft Graph permissions: `openid`, `profile`, `offline_access`, `User.Read`, `Calendars.Read`, `Mail.Read`. The full reason for each is in [permissions-matrix.md](permissions-matrix.md).

## 2. Delegated or application?

Delegated only. The app acts as the signed-in user and sees only that user's own calendar and mail. It requests no application permissions, so it cannot read other users' mailboxes, and it cannot act when no user is signed in.

## 3. Who is the publisher?

The publisher name shown on the consent screen. This lab build is **not publisher-verified**, so the consent screen shows an "unverified" label. A production release would complete Microsoft publisher verification (through a Microsoft AI Cloud Partner Program ID), which removes that label.

## 4. What happens to our data?

- Calendar events and email subjects/previews are read at the moment a user asks for a brief, used to build that brief, and not stored by the app.
- The app stores one row per approved organization: tenant ID, display name, the admin who approved, the date, and a status.
- Sign-in tokens are kept per user session and never shared across users.
- If the optional AI summary is enabled, the brief's input (meeting subject, attendee addresses, email subjects and previews) is sent to the AI model provider to write the summary.

## 5. How do we remove the app?

- **Entra admin center > Enterprise applications > meeting-prep-assistant > Properties > Delete.** This removes the app and every permission granted to it in your organization, immediately.
- Or, to keep it but block users: set **Enabled for users to sign in?** to No, or turn on **Assignment required?** and assign only selected users.
- Tell the vendor as well, so your organization is marked removed and no further Graph calls are attempted.

## Approving

Open the onboarding link you were sent (it starts with `https://login.microsoftonline.com/organizations/v2.0/adminconsent`), sign in with an administrator account, review the permission list, and accept. You will then be asked to sign in once more; this confirms to the app which organization approved it.
