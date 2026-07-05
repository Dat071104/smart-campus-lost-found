"""Deterministic DB reset + superset seed for Playwright E2E (Phase 12C / 13-audit).

Seeds a SUPERSET so every E2E spec has the data it expects, with exactly ONE
truncate (no destructive double-seed):

1. `demo_seed.reset_database` + `demo_seed.seed_demo` — the full Phase 12D demo
   dataset (demo-lost-user / demo-found-user / demo-third-user / demo-admin,
   the "FAKE DEMO" posts, a match-ready pair, a conversation, a report). This is
   what `09-compose-smoke.spec.ts` asserts on.
2. One fixed synthetic admin `e2e-admin@example.edu` appended on top — required by
   `06-admin-report.spec.ts` (no API path exists to promote a user to admin, so
   this mirrors the pytest admin-fixture pattern directly against the DB).

Fake data only. Not used by the running application.
"""
from __future__ import annotations

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app as _app  # noqa: F401  (forces full model registry to load)
from app.models.enums import Locale, UserRole
from app.models.user import User

# Import the demo seed helpers so the demo dataset and the E2E admin live in one
# deterministic superset behind a single TRUNCATE (see module docstring).
from scripts import demo_seed

E2E_ADMIN_EMAIL = "e2e-admin@example.edu"
E2E_ADMIN_PASSWORD = "Password123!"


def main() -> None:
    with SessionLocal() as session:
        # Single truncate + full demo dataset (defines the "FAKE DEMO" data and the
        # demo-* users that 09-compose-smoke logs in as).
        demo_seed.reset_database(session)
        demo_seed.seed_demo(session)

        # Append the E2E admin on top of the demo data (distinct email from
        # demo-admin@example.com, so no collision) for 06-admin-report.
        session.add(
            User(
                email=E2E_ADMIN_EMAIL,
                password_hash=hash_password(E2E_ADMIN_PASSWORD),
                role=UserRole.ADMIN,
                locale=Locale.EN,
            )
        )
        session.commit()
    print(
        "E2E superset seed complete: "
        f"demo dataset + admin={E2E_ADMIN_EMAIL} (demo password={demo_seed.DEMO_PASSWORD})"
    )


if __name__ == "__main__":
    main()
