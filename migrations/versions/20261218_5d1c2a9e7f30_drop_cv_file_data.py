"""drop stored cv files

Revision ID: 5d1c2a9e7f30
Revises: 0b28e611e370
Create Date: 2026-12-18 10:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d1c2a9e7f30"
down_revision: str | None = "0b28e611e370"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("cvs", "file_data")


def downgrade() -> None:
    op.add_column("cvs", sa.Column("file_data", sa.LargeBinary(), nullable=True))
