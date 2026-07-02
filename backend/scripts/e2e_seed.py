"""Deterministic DB reset + admin seed for Playwright E2E (Phase 12C).

Truncates the same tables as the pytest `clean_database` fixture, then
inserts one fixed synthetic admin user so E2E specs can log in as admin
without an API-level promotion path (none exists by design).

Fake data only. Not used by the running application.
"""
from __future__ import annotations

from sqlalchemy import text

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app as _app  # noqa: F401  (forces full model registry to load)
from app.models.enums import Locale, UserRole
from app.models.user import User

E2E_ADMIN_EMAIL = "e2e-admin@example.edu"
E2E_ADMIN_PASSWORD = "Password123!"


def main() -> None:
    with SessionLocal() as session:
        session.execute(
            text(
                "TRUNCATE TABLE audit_logs, reports, posts, background_jobs, "
                "users, matches, conversations, messages, notifications, "
                "post_images RESTART IDENTITY CASCADE"
            )
        )
        session.add(
            User(
                email=E2E_ADMIN_EMAIL,
                password_hash=hash_password(E2E_ADMIN_PASSWORD),
                role=UserRole.ADMIN,
                locale=Locale.EN,
            )
        )
        session.commit()
    print(f"E2E seed complete: admin={E2E_ADMIN_EMAIL}")


if __name__ == "__main__":
    main()
