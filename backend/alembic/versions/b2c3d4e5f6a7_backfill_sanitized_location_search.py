"""backfill_location_normalized_lowercased

Normalize posts.location_normalized to lower(location_text) for every row so the
public feed location filter (which now matches this column and rejects raw-PII
queries) behaves consistently for pre-existing posts. App-created posts had NULL
here before the fix; seed posts already stored lower(location_text). This makes
all rows uniform.

The PII oracle the audit found (confirming structured PII digits — phone,
student/citizen ID, license, email) is closed at QUERY time by rejecting any
location query for which contains_raw_pii is true; see get_public_posts.

Data-only migration: no schema change.

Revision ID: b2c3d4e5f6a7
Revises: f1e2d3c4b5a6
Create Date: 2026-07-05 00:00:00.000000

"""
from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "b2c3d4e5f6a7"
down_revision = "f1e2d3c4b5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE posts SET location_normalized = lower(location_text) "
        "WHERE location_text IS NOT NULL"
    )


def downgrade() -> None:
    # The prior state was NULL for app-created posts; a precise reversal isn't
    # meaningful, so this is a no-op. The column is only read by the public feed
    # location filter, which tolerates NULL.
    pass
