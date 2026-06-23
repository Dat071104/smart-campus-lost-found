"""phase_07_active_match_unique_index

Revision ID: ec01f6f1940b
Revises: 9ad4affc73c7
Create Date: 2026-06-23 13:30:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "ec01f6f1940b"
down_revision = "9ad4affc73c7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_lost_found_match", "matches", type_="unique")
    op.create_index(
        "uq_active_lost_found_match",
        "matches",
        ["lost_post_id", "found_post_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_lost_found_match", table_name="matches")
    op.create_unique_constraint(
        "uq_lost_found_match",
        "matches",
        ["lost_post_id", "found_post_id"],
    )
