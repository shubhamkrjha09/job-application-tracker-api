"""status enum + dates, job url and notes on applications

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-27

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUSES = ("Applied", "Interview", "Offer", "Rejected")


def upgrade() -> None:
    # Tighten existing columns. Data is kept: any unknown status would make the CHECK fail loudly.
    op.alter_column("applications", "company", type_=sa.String(200), existing_nullable=False)
    op.alter_column("applications", "role", type_=sa.String(200), existing_nullable=False)
    op.alter_column(
        "applications", "status",
        type_=sa.String(20), existing_nullable=False, server_default="Applied",
    )
    op.create_check_constraint(
        "application_status",
        "applications",
        "status IN ('" + "', '".join(STATUSES) + "')",
    )

    # New columns. created_at/updated_at get now() for existing rows via the server default.
    op.add_column("applications", sa.Column("applied_on", sa.Date(), nullable=True, server_default=sa.func.current_date()))
    op.add_column("applications", sa.Column("job_url", sa.String(500), nullable=True))
    op.add_column("applications", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("applications", sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column("applications", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))


def downgrade() -> None:
    op.drop_column("applications", "updated_at")
    op.drop_column("applications", "created_at")
    op.drop_column("applications", "notes")
    op.drop_column("applications", "job_url")
    op.drop_column("applications", "applied_on")
    op.drop_constraint("application_status", "applications", type_="check")
    op.alter_column("applications", "status", type_=sa.String(), existing_nullable=False, server_default=None)
    op.alter_column("applications", "role", type_=sa.String(), existing_nullable=False)
    op.alter_column("applications", "company", type_=sa.String(), existing_nullable=False)
