"""composite indexes for the paginated list query

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-27

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # (user_id, [status,] created_at, id) lets Postgres read the newest 20 rows straight
    # from the index instead of fetching and sorting all of a user's rows.
    op.create_index(
        "ix_applications_user_created", "applications", ["user_id", "created_at", "id"]
    )
    op.create_index(
        "ix_applications_user_status_created",
        "applications",
        ["user_id", "status", "created_at", "id"],
    )
    # Covered by the new indexes' leading column.
    op.drop_index("ix_applications_user_id", table_name="applications")
    # Duplicate of the primary key index: extra write cost, never used.
    op.drop_index("ix_applications_id", table_name="applications")


def downgrade() -> None:
    op.create_index("ix_applications_id", "applications", ["id"])
    op.create_index("ix_applications_user_id", "applications", ["user_id"])
    op.drop_index("ix_applications_user_status_created", table_name="applications")
    op.drop_index("ix_applications_user_created", table_name="applications")
