"""add probation_months enum to company_rules

Revision ID: c2cfaf74fae0
Revises: 0a3788c118c8
Create Date: 2025-09-09 16:52:11.030184

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c2cfaf74fae0'
down_revision: Union[str, None] = '0a3788c118c8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create the ENUM type explicitly
    probation_enum = postgresql.ENUM(
        "ONE_MONTHS", "THREE_MONTHS", "SIX_MONTHS", "NINE_MONTHS",
        name="probationmonthenum"
    )
    probation_enum.create(op.get_bind(), checkfirst=True)
    
    # 2. Alter the column to use the ENUM type
    op.alter_column(
        'company_rules',
        'probation_months',
        existing_type=sa.INTEGER(),
        type_=postgresql.ENUM(
            "ONE_MONTHS", "THREE_MONTHS", "SIX_MONTHS", "NINE_MONTHS",
            name="probationmonthenum"
        ),
        existing_nullable=True,
        postgresql_using="probation_months::text::probationmonthenum"  # safe even if empty
    )

def downgrade() -> None:
    # 1. Alter column back to INTEGER
    op.alter_column(
        'company_rules',
        'probation_months',
        existing_type=postgresql.ENUM(
            "ONE_MONTHS", "THREE_MONTHS", "SIX_MONTHS", "NINE_MONTHS",
            name="probationmonthenum"
        ),
        type_=sa.INTEGER(),
        existing_nullable=True
    )
    
    # 2. Drop the ENUM type
    probation_enum = postgresql.ENUM(
        "ONE_MONTHS", "THREE_MONTHS", "SIX_MONTHS", "NINE_MONTHS",
        name="probationmonthenum"
    )
    probation_enum.drop(op.get_bind(), checkfirst=True)
