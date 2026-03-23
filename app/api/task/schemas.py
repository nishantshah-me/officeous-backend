from datetime import datetime
from typing import Optional

from pydantic import BaseModel


# Base schema for shared attributes
class TaskBase(BaseModel):
    tasks_number: Optional[str] = None
    name: str
    description: Optional[str] = None
    labels: Optional[str] = None
    status: Optional[str] = "created"
    progress_percentage: Optional[float] = 0
    priority: Optional[str] = "none"
    estimation: Optional[float] = None
    estimation_unit: Optional[str] = "hours"
    prerequisite_tasks: Optional[str] = None
    project_id: Optional[int] = None
    story_id: Optional[str] = None
    owner_id: Optional[str] = None
    assigned_to: Optional[str] = None
    reviewed_by: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


# Schema for creating a task
class TaskCreate(TaskBase):
    name: str  # Make name required


# Schema for updating a task
class TaskUpdate(BaseModel):
    tasks_number: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    labels: Optional[str] = None
    status: Optional[str] = None
    progress_percentage: Optional[float] = None
    priority: Optional[str] = None
    estimation: Optional[float] = None
    estimation_unit: Optional[str] = None
    prerequisite_tasks: Optional[str] = None
    project_id: Optional[int] = None
    story_id: Optional[str] = None
    owner_id: Optional[str] = None
    assigned_to: Optional[str] = None
    reviewed_by: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


# Schema for returning task data
class TaskResponse(TaskBase):
    id: str
    story_name: Optional[str] = None
    epic_id: Optional[str] = None
    epic_name: Optional[str] = None
    owner_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True
