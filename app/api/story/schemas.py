from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class StoryBase(BaseModel):
    story_number: Optional[str] = None
    name: str
    description: Optional[str] = None
    labels: Optional[str] = None
    status: Optional[str] = "created"
    priority: Optional[str] = "low"
    progress_percentage: Optional[float] = 0
    estimation: Optional[float] = None
    estimation_unit: Optional[str] = "hours"
    prerequisite_story: Optional[str] = None
    epic_id: Optional[str] = None
    owner_id: Optional[str] = None
    assigned_to: Optional[str] = None
    reviewed_by: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class StoryCreate(StoryBase):
    name: str


class StoryUpdate(BaseModel):
    story_number: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    labels: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    progress_percentage: Optional[float] = None
    estimation: Optional[float] = None
    estimation_unit: Optional[str] = None
    prerequisite_story: Optional[str] = None
    epic_id: Optional[str] = None
    owner_id: Optional[str] = None
    assigned_to: Optional[str] = None
    reviewed_by: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class StoryResponse(StoryBase):
    id: str
    owner_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True
