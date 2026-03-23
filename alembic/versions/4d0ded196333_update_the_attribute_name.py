"""update the attribute name

Revision ID: 4d0ded196333
Revises: 8d43f01f26da
Create Date: 2025-09-29 16:16:10.124167

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '4d0ded196333'
down_revision: Union[str, None] = '8d43f01f26da'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.alter_column('salary_payroll', 'days_in_month', new_column_name='divide_by_days')


def downgrade() -> None:
    op.alter_column('salary_payroll', 'divide_by_month', new_column_name='divide_by_days')
