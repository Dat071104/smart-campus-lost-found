"""phase 03 draft posts enum update

Revision ID: ed8d4b19d460
Revises: 20260622_0002
Create Date: 2026-06-22 14:29:28.603032
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "ed8d4b19d460"
down_revision = "20260622_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # post_category_enum: add new values (student_card, wallet, phone, key, vehicle_related),
    # remove old values (document, personal_item, accessory)
    # Since native_enum=False, these are VARCHAR + CHECK constraint.
    # Drop old CHECK constraint and add new one with updated values.
    op.execute(
        "ALTER TABLE posts DROP CONSTRAINT IF EXISTS post_category_enum_check"
    )
    op.execute(
        "ALTER TABLE posts ADD CONSTRAINT post_category_enum_check "
        "CHECK (category::text = ANY (ARRAY["
        "'student_card', 'wallet', 'phone', 'key', 'electronics', 'vehicle_related', 'other'"
        "]::text[]))"
    )

    # post_status_enum: rename RESOLVED to RETURNED, ARCHIVED to EXPIRED
    op.execute(
        "ALTER TABLE posts DROP CONSTRAINT IF EXISTS post_status_enum_check"
    )
    op.execute(
        "ALTER TABLE posts ADD CONSTRAINT post_status_enum_check "
        "CHECK (status::text = ANY (ARRAY["
        "'draft', 'active', 'returned', 'hidden', 'expired'"
        "]::text[]))"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE posts DROP CONSTRAINT IF EXISTS post_category_enum_check"
    )
    op.execute(
        "ALTER TABLE posts ADD CONSTRAINT post_category_enum_check "
        "CHECK (category::text = ANY (ARRAY["
        "'document', 'electronics', 'personal_item', 'accessory', 'other'"
        "]::text[]))"
    )

    op.execute(
        "ALTER TABLE posts DROP CONSTRAINT IF EXISTS post_status_enum_check"
    )
    op.execute(
        "ALTER TABLE posts ADD CONSTRAINT post_status_enum_check "
        "CHECK (status::text = ANY (ARRAY["
        "'draft', 'active', 'hidden', 'resolved', 'archived'"
        "]::text[]))"
    )
