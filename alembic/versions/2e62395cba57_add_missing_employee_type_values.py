"""add missing employee type values

Revision ID: 2e62395cba57
Revises: 2da8387fdf7e
Create Date: 2025-11-04 19:23:39.138977

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2e62395cba57'
down_revision: Union[str, None] = '2da8387fdf7e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'PROBATION'")
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'NOTICE_PERIOD'")
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'RELEASED'")
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'TERMINATED'")
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'ABSCONDED'")


def downgrade() -> None:
    pass
