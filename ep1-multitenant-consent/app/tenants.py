"""Tenant onboarding table: the allow-list of customer tenants, and the off switch.

A tenant row is created as 'pending' by the admin consent callback, and only becomes
'active' after an administrator of that same tenant signs in and the ID token's tid
matches. The callback's query string is not authenticated, so it never activates a
tenant on its own.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = (Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8")

STATUSES = ("pending", "active", "suspended", "removed")


@dataclass(frozen=True)
class Tenant:
    tenant_id: str
    display_name: str | None
    consented_by: str | None
    consented_at: str | None
    status: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TenantStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get(self, tenant_id: str) -> Tenant | None:
        with self._conn() as conn:
            row = conn.execute("select * from tenants where tenant_id = ?", (tenant_id.lower(),)).fetchone()
        return Tenant(**dict(row)) if row else None

    def list_all(self) -> list[Tenant]:
        with self._conn() as conn:
            rows = conn.execute("select * from tenants order by consented_at").fetchall()
        return [Tenant(**dict(r)) for r in rows]

    def is_active(self, tenant_id: str) -> bool:
        tenant = self.get(tenant_id)
        return tenant is not None and tenant.status == "active"

    def mark_pending(self, tenant_id: str) -> None:
        """Called by the admin consent callback. Never downgrades an active tenant."""
        with self._conn() as conn:
            conn.execute(
                "insert into tenants (tenant_id, status) values (?, 'pending') "
                "on conflict(tenant_id) do update set status = 'pending' "
                "where tenants.status in ('removed', 'suspended')",
                (tenant_id.lower(),),
            )

    def activate(self, tenant_id: str, consented_by: str | None = None, display_name: str | None = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "insert into tenants (tenant_id, display_name, consented_by, consented_at, status) "
                "values (?, ?, ?, ?, 'active') "
                "on conflict(tenant_id) do update set status = 'active', "
                "consented_by = coalesce(excluded.consented_by, tenants.consented_by), "
                "display_name = coalesce(excluded.display_name, tenants.display_name), "
                "consented_at = excluded.consented_at",
                (tenant_id.lower(), display_name, consented_by, _now()),
            )

    def set_status(self, tenant_id: str, status: str) -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        with self._conn() as conn:
            updated = conn.execute(
                "update tenants set status = ? where tenant_id = ?", (status, tenant_id.lower())
            ).rowcount
        if not updated:
            raise KeyError(tenant_id)
