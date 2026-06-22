"""phase 02 auth role locale

Revision ID: 20260622_0002
Revises: 20260622_0001
Create Date: 2026-06-22 00:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260622_0002"
down_revision = "20260622_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.execute("UPDATE users SET role = 'user' WHERE role IS DISTINCT FROM 'admin'")
    op.create_check_constraint("ck_users_role_allowed", "users", "role IN ('user', 'admin')")
    op.create_check_constraint("ck_users_locale_allowed", "users", "locale IN ('vi', 'en')")


def downgrade() -> None:
    op.drop_constraint("ck_users_locale_allowed", "users", type_="check")
    op.drop_constraint("ck_users_role_allowed", "users", type_="check")
    op.drop_column("users", "password_hash")
