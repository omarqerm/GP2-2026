"""job description on analyses

Revision ID: 7a4e9b1c2d05
Revises: 5d1c2a9e7f30
Create Date: 2026-12-18 11:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7a4e9b1c2d05"
down_revision: str | None = "5d1c2a9e7f30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("analyses", sa.Column("job_description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("analyses", "job_description")
