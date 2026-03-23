"""update probation_months enum to integers

Revision ID: 92829047e8b1
Revises: 160c0aee00bc
Create Date: 2025-09-12 17:48:43.055401

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '92829047e8b1'
down_revision: Union[str, None] = '160c0aee00bc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Step 1: Convert enum column to TEXT
    op.execute("""
        ALTER TABLE company_rules
        ALTER COLUMN probation_months TYPE TEXT
        USING probation_months::TEXT
    """)

    # Step 2: Convert TEXT to INTEGER with mapping
    op.execute("""
        ALTER TABLE company_rules
        ALTER COLUMN probation_months TYPE INTEGER
        USING (
            CASE probation_months
                WHEN '1 Months' THEN 1
                WHEN '3 Months' THEN 3
                WHEN '6 Months' THEN 6
                WHEN '9 Months' THEN 9
            END
        )
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE company_rules
        ALTER COLUMN probation_months TYPE TEXT
        USING (
            CASE probation_months
                WHEN 1 THEN '1 Months'
                WHEN 3 THEN '3 Months'
                WHEN 6 THEN '6 Months'
                WHEN 9 THEN '9 Months'
            END
        )
    """)
