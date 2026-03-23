"""Add new column to users table

Revision ID: 27c6a30d7c24
Revises: 47a66c71577c
Create Date: 2024-02-25 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


## revision identifiers, used by Alembic.
revision = '27c6a30d7c24'
down_revision = '47a66c71577c'
branch_labels = None
depends_on = None


def upgrade():
    # Add your other migration operations here
    op.execute("SET TIME ZONE 'Asia/Kolkata'")


def downgrade():
    # If needed, provide the reverse operation for downgrade
    op.execute("SET TIME ZONE 'UTC'")
