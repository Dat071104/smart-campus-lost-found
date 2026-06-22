"""phase 01 base schema

Revision ID: 20260622_0001
Revises:
Create Date: 2026-06-22 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260622_0001"
down_revision = None
branch_labels = None
depends_on = None

user_role_enum = sa.Enum("student", "staff", "admin", name="user_role_enum", native_enum=False)
locale_enum = sa.Enum("vi", "en", name="locale_enum", native_enum=False)
post_type_enum = sa.Enum("lost", "found", name="post_type_enum", native_enum=False)
post_category_enum = sa.Enum(
    "document",
    "electronics",
    "personal_item",
    "accessory",
    "other",
    name="post_category_enum",
    native_enum=False,
)
post_status_enum = sa.Enum(
    "draft",
    "active",
    "hidden",
    "resolved",
    "archived",
    name="post_status_enum",
    native_enum=False,
)
report_reason_enum = sa.Enum(
    "spam",
    "abusive",
    "privacy",
    "duplicate",
    "other",
    name="report_reason_enum",
    native_enum=False,
)
report_status_enum = sa.Enum(
    "open",
    "reviewed",
    "dismissed",
    "actioned",
    name="report_status_enum",
    native_enum=False,
)
background_job_type_enum = sa.Enum(
    "sanitize_preview",
    "expiry_check",
    "maintenance",
    name="background_job_type_enum",
    native_enum=False,
)
background_job_status_enum = sa.Enum(
    "pending",
    "processing",
    "completed",
    "failed",
    name="background_job_status_enum",
    native_enum=False,
)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role", user_role_enum, nullable=False),
        sa.Column("locale", locale_enum, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "posts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("post_type", post_type_enum, nullable=False),
        sa.Column("category", post_category_enum, nullable=False),
        sa.Column("title_public", sa.String(length=255), nullable=False),
        sa.Column("description_public", sa.Text(), nullable=True),
        sa.Column("description_private", sa.Text(), nullable=True),
        sa.Column("raw_form_json_private", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("location_text", sa.String(length=255), nullable=True),
        sa.Column("location_normalized", sa.String(length=255), nullable=True),
        sa.Column("event_time_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_time_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", post_status_enum, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_posts_owner_user_id", "posts", ["owner_user_id"])
    op.create_index("ix_posts_status", "posts", ["status"])

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("reporter_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("post_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason_key", report_reason_enum, nullable=False),
        sa.Column("status", report_status_enum, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_reports_post_id", "reports", ["post_id"])
    op.create_index("ix_reports_reporter_user_id", "reports", ["reporter_user_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=100), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_entity_type_entity_id", "audit_logs", ["entity_type", "entity_id"])

    op.create_table(
        "background_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("job_type", background_job_type_enum, nullable=False),
        sa.Column("status", background_job_status_enum, nullable=False),
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_background_jobs_status", table_name="background_jobs")
    op.drop_table("background_jobs")
    op.drop_index("ix_audit_logs_entity_type_entity_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_user_id", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_reports_reporter_user_id", table_name="reports")
    op.drop_index("ix_reports_post_id", table_name="reports")
    op.drop_table("reports")
    op.drop_index("ix_posts_status", table_name="posts")
    op.drop_index("ix_posts_owner_user_id", table_name="posts")
    op.drop_table("posts")
    op.drop_table("users")
