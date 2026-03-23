from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class EpicBase(BaseModel):
    epic_number: Optional[str] = None
    labels: Optional[str] = None
    name: str
    description: Optional[str] = None
    status: Optional[str] = "created"
    priority: Optional[str] = "low"
    estimation: Optional[float] = None
    estimation_unit: Optional[str] = "hours"
    progress_percentage: Optional[float] = 0
    prerequisite_epic: Optional[str] = None
    owner_id: Optional[str] = None
    project_id: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class EpicCreate(EpicBase):
    name: str


class EpicUpdate(BaseModel):
    epic_number: Optional[str] = None
    labels: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    estimation: Optional[float] = None
    estimation_unit: Optional[str] = None
    progress_percentage: Optional[float] = None
    prerequisite_epic: Optional[str] = None
    owner_id: Optional[str] = None
    project_id: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class EpicResponse(EpicBase):
    id: str
    owner_name: Optional[str] = None
    project_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True
