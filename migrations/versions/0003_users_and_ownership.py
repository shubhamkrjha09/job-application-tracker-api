"""users table; every application belongs to a user

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-27

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # Before accounts existed the API was public, so old rows can't be attributed to anyone.
    # They were demo data; remove them so user_id can be NOT NULL.
    op.execute("DELETE FROM applications")

    op.add_column("applications", sa.Column("user_id", sa.Integer(), nullable=False))
    op.create_foreign_key(
        "fk_applications_user_id_users", "applications", "users", ["user_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_applications_user_id", "applications", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_applications_user_id", table_name="applications")
    op.drop_constraint("fk_applications_user_id_users", "applications", type_="foreignkey")
    op.drop_column("applications", "user_id")
    op.drop_table("users")
