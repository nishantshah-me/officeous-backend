"""added the enum

Revision ID: a346d8a659aa
Revises: 9989eb7e4882
Create Date: 2026-03-11 11:00:19.561596

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a346d8a659aa'
down_revision: Union[str, None] = '9989eb7e4882'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    smtp_encryption_enum = postgresql.ENUM('TLS', 'SSL', 'None', name='smtpencryptionenum')
    smtp_encryption_enum.create(op.get_bind(), checkfirst=True)

    op.alter_column('project_smtp_info', 'encryption',
               existing_type=sa.VARCHAR(),
               type_=smtp_encryption_enum,
               existing_nullable=False,
               postgresql_using="""
               CASE
                   WHEN encryption = 'NONE' THEN 'None'
                   ELSE encryption
               END::smtpencryptionenum
               """)


def downgrade() -> None:
    smtp_encryption_enum = postgresql.ENUM('TLS', 'SSL', 'None', name='smtpencryptionenum')

    op.alter_column('project_smtp_info', 'encryption',
               existing_type=smtp_encryption_enum,
               type_=sa.VARCHAR(),
               existing_nullable=False,
               postgresql_using='encryption::text')
    smtp_encryption_enum.drop(op.get_bind(), checkfirst=True)
