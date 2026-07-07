"""phase_m3_3_cost_governance

Revision ID: c3d4e5f6g7h8
Revises: b2c3d4e5f6a7
Create Date: 2026-07-07 00:00:00.000000

Access codes (hashed), redemptions, per-user daily quota, global budget counter,
per-IP rate log.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c3d4e5f6g7h8"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "access_codes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("daily_call_quota", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_redemptions", sa.Integer(), nullable=True),
        sa.Column("times_redeemed", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_codes")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_access_codes_code_hash")),
    )
    op.create_index(op.f("ix_access_codes_created_at"), "access_codes", ["created_at"], unique=False)

    op.create_table(
        "access_code_redemptions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("access_code_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["access_code_id"],
            ["access_codes.id"],
            name=op.f("fk_access_code_redemptions_access_code_id_access_codes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_access_code_redemptions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_code_redemptions")),
    )
    op.create_index(
        op.f("ix_access_code_redemptions_user_id"),
        "access_code_redemptions",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "usage_records",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("date", sa.String(length=10), nullable=False),
        sa.Column("call_count", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("user_id", "date", name=op.f("pk_usage_records")),
    )

    op.create_table(
        "global_usage",
        sa.Column("date", sa.String(length=10), nullable=False),
        sa.Column("call_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost", sa.Float(), nullable=False, server_default="0.0"),
        sa.PrimaryKeyConstraint("date", name=op.f("pk_global_usage")),
    )

    op.create_table(
        "ip_rate_log",
        sa.Column("ip_address", sa.String(length=45), nullable=False),
        sa.Column("window_start", sa.String(length=19), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("ip_address", "window_start", name=op.f("pk_ip_rate_log")),
    )


def downgrade() -> None:
    op.drop_table("access_code_redemptions")
    op.drop_table("access_codes")
    op.drop_table("usage_records")
    op.drop_table("global_usage")
    op.drop_table("ip_rate_log")
