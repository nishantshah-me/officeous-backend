"""add_org_and_device_id_to_login_logs

Revision ID: c1b2d3e4f5a6
Revises: 9ccac912b3b4
Create Date: 2026-03-19 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1b2d3e4f5a6'
down_revision: Union[str, None] = '9ccac912b3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('login_logs', sa.Column('device_id', sa.String(), nullable=True))
    op.add_column('login_logs', sa.Column('org', sa.String(), nullable=True))
    op.add_column('login_logs', sa.Column('is_suspicious_network', sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column('login_logs', 'is_suspicious_network')
    op.drop_column('login_logs', 'org')
    op.drop_column('login_logs', 'device_id')
