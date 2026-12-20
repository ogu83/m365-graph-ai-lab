"""Small CLI over the tenant table.

    python -m app.tenants_cli list
    python -m app.tenants_cli status <tenant-id> removed
"""

from __future__ import annotations

import sys

from app.config import get_settings
from app.tenants import TenantStore


def main(argv: list[str]) -> int:
    store = TenantStore(get_settings().db_path)
    if not argv or argv[0] == "list":
        print(f"{'tenant_id':38} {'status':10} {'consented_by':30} consented_at")
        for t in store.list_all():
            print(f"{t.tenant_id:38} {t.status:10} {t.consented_by or '-':30} {t.consented_at or '-'}")
        return 0
    if argv[0] == "status" and len(argv) == 3:
        store.set_status(argv[1], argv[2])
        print(f"{argv[1]} -> {argv[2]}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
