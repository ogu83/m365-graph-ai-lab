"""Minimal Microsoft Graph client: only the three calls the meeting brief needs.

All calls run with a delegated token, so Graph returns only what the signed-in user
can see. $select keeps responses small; one retry on 429 honours Retry-After
(throttling gets a proper treatment in episode 2).
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

GRAPH = "https://graph.microsoft.com/v1.0"
MAX_RETRY_AFTER_SECONDS = 10


class GraphClient:
    def __init__(self, access_token: str, http: httpx.Client | None = None, base_url: str = GRAPH):
        self._token = access_token
        self._http = http or httpx.Client(timeout=20.0)
        self._base = base_url

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Prefer": 'outlook.timezone="UTC"',
        }
        url = f"{self._base}{path}"
        resp = self._http.get(url, params=params, headers=headers)
        if resp.status_code == 429:
            wait = min(int(resp.headers.get("Retry-After", "1")), MAX_RETRY_AFTER_SECONDS)
            time.sleep(wait)
            resp = self._http.get(url, params=params, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def me(self) -> dict[str, Any]:
        return self._get("/me", {"$select": "displayName,mail,userPrincipalName"})

    def upcoming_events(self, days: int = 7, top: int = 5, now: datetime | None = None) -> list[dict[str, Any]]:
        start = now or datetime.now(timezone.utc)
        end = start + timedelta(days=days)
        data = self._get(
            "/me/calendarView",
            {
                "startDateTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "endDateTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "$select": "subject,start,end,attendees,organizer",
                "$orderby": "start/dateTime",
                "$top": str(top),
            },
        )
        return data.get("value", [])

    def recent_messages_from(self, address: str, top: int = 3) -> list[dict[str, Any]]:
        safe = address.replace("'", "''")  # OData string literal escaping
        data = self._get(
            "/me/messages",
            {
                "$filter": f"from/emailAddress/address eq '{safe}'",
                "$select": "subject,receivedDateTime,bodyPreview,from",
                "$top": str(top),
            },
        )
        messages = data.get("value", [])
        # $orderby combined with this $filter is restricted by Graph; sort here instead.
        return sorted(messages, key=lambda m: m.get("receivedDateTime", ""), reverse=True)
