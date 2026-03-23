"""create notificationchannelenum type

Revision ID: 902df54b6327
Revises: 0e3ae244a92f
Create Date: 2025-09-02 16:48:26.581657

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '902df54b6327'
down_revision: Union[str, None] = '0e3ae244a92f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade():
    # Create enum type in Postgres
    notificationchannelenum = sa.Enum(
        'EMAIL', 'SMS', 'MOBILE', 'INAPP',
        name='notificationchannelenum'
    )
    notificationchannelenum.create(op.get_bind(), checkfirst=True)

def downgrade():
    # Drop enum type if rolling back
    sa.Enum(name='notificationchannelenum').drop(op.get_bind(), checkfirst=True)
