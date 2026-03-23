"""add contractor active/expired

Revision ID: b4aacab6b414
Revises: 2e62395cba57
Create Date: 2025-11-05 16:20:24.324141

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4aacab6b414'
down_revision: Union[str, None] = '2e62395cba57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'CONTRACTUAL_ACTIVE'")
    op.execute("ALTER TYPE employeetype ADD VALUE IF NOT EXISTS 'CONTRACTUAL_EXPIRED'")


def downgrade() -> None:
    pass
