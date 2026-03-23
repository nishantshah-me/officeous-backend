"""merge heads

Revision ID: 0e3ae244a92f
Revises: 112d398ea182, 3135f2b099cd
Create Date: 2025-09-02 16:48:11.505267

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0e3ae244a92f'
down_revision: Union[str, None] = ('112d398ea182', '3135f2b099cd')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
