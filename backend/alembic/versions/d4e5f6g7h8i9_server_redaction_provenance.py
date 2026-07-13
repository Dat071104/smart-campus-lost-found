"""server_redaction_provenance

Revision ID: d4e5f6g7h8i9
Revises: c3d4e5f6g7h8
Create Date: 2026-07-13 12:00:00.000000

Durable provenance for server-generated redacted student-card derivatives.
Only images with server_redaction_applied=true may be public-scope for
student_card posts. Generic public uploads remain fail-closed private.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "d4e5f6g7h8i9"
down_revision = "c3d4e5f6g7h8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "post_images",
        sa.Column(
            "server_redaction_applied",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "post_images",
        sa.Column("redaction_rect_count", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_post_images_server_redaction_applied"),
        "post_images",
        ["server_redaction_applied"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_post_images_server_redaction_applied"),
        table_name="post_images",
    )
    op.drop_column("post_images", "redaction_rect_count")
    op.drop_column("post_images", "server_redaction_applied")
