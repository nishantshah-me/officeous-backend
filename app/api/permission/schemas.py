from typing import Optional

from pydantic import BaseModel


class UpdatePermissionBaseSchema(BaseModel):
    add: Optional[bool] = None
    view: Optional[bool] = None
    view_all: Optional[bool] = None
    view_team: Optional[bool] = None
    edit: Optional[bool] = None
    edit_all: Optional[bool] = None
    edit_team: Optional[bool] = None
    delete: Optional[bool] = None
    delete_all: Optional[bool] = None
    delete_team: Optional[bool] = None
    allow_sensitive: Optional[bool] = None
    id: int
    role_id: int
    

