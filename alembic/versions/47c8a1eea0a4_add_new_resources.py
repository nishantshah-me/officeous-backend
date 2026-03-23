"""add new resources

Revision ID: 47c8a1eea0a4
Revises: ab51d12e28d3
Create Date: 2025-02-10 12:09:42.869984

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import table, column
from sqlalchemy import Integer, String, Boolean, text


# revision identifiers, used by Alembic.
revision: str = '47c8a1eea0a4'
down_revision: Union[str, None] = 'ab51d12e28d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    """Add WFHCheckInLog resource and map it with permissions"""
    pass

    # # Define table references for insert
    # permission_table = table(
    #     'permission',
    #     column('name', String),
    #     column('resource_id', Integer),
    #     column('role_id', Integer),
    #     column('add', Boolean),
    #     column('view', Boolean),
    #     column('view_all', Boolean),
    #     column('view_team', Boolean),
    #     column('edit', Boolean),
    #     column('edit_all', Boolean),
    #     column('edit_team', Boolean),
    #     column('delete', Boolean),
    #     column('delete_all', Boolean),
    #     column('delete_team', Boolean),
    #     column('allow_sensitive', Boolean)
    # )

    # # Get the database connection
    # conn = op.get_bind()


    # # Define the SQL query
    # query = sa.text(
    #     "INSERT INTO resources (name) VALUES ('WFHCheckInLog')"
    # )

    # # Execute the query
    # conn.execute(query)

    # # Commit the transaction
    # conn.commit()

    # # Fetch the inserted resource ID
    # resource_id = conn.execute(text("SELECT id FROM resources WHERE name = 'WFHCheckInLog'")).scalar()

    # # Fetch all existing roles
    # roles = conn.execute(text("SELECT id FROM roles")).fetchall()

    # if not roles or not resource_id:
    #     return  # Exit if roles or resource creation fails

    # # Default permission data
    # owner_permission_data = {
    #     "add": True, "view": True, "view_all": True, "view_team": True, "edit": True,
    #     "edit_all": True, "edit_team": True, "delete": True, "delete_all": True,
    #     "delete_team": True, "allow_sensitive": True
    # }

    # default_permission_data = {
    #     "add": False, "view": False, "view_all": False, "view_team": False, "edit": False,
    #     "edit_all": False, "edit_team": False, "delete": False, "delete_all": False,
    #     "delete_team": False, "allow_sensitive": False
    # }

    # # Prepare permission entries
    # permission_entries = []
    # for role in roles:
    #     role_id = role[0]  # Fetching id from tuple
    #     permission_data = owner_permission_data if role_id == 1 else default_permission_data
    #     permission_entries.append({
    #         **permission_data,
    #         "name": "WFHCheckInLog",
    #         "resource_id": resource_id,
    #         "role_id": role_id
    #     })

    # # Insert permissions in bulk
    # op.bulk_insert(permission_table, permission_entries)


def downgrade():
    """Remove WFHCheckInLog resource and its permissions"""
    bind = op.get_bind()

    # Fetch resource ID
    resource_id = bind.execute(text("SELECT id FROM resources WHERE name = 'WFHCheckInLog'")).scalar()

    if resource_id:
        # Delete related permissions
        op.execute(text(f"DELETE FROM permissions WHERE resource_id = {resource_id}"))
        # Delete resource
        op.execute(text(f"DELETE FROM resources WHERE id = {resource_id}"))

