from enum import Enum

from pydantic import BaseModel
from typing import Optional, List
from datetime import date


class ResignationStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"
    RETAINED = "RETAINED"
    RELEASED = "RELEASED"


class ReleaseType(str, Enum):
    STANDARD = "STANDARD"  # Released on planned last working day
    EARLY = "EARLY"  # Released before planned last working day
    TERMINATED = "TERMINATED"  # Forceful/disciplinary release, op


class EmployeeResignationCreate(BaseModel):
    employees_id: str
    resignation_date: date
    last_working_day: Optional[date] = None
    reason: Optional[str] = None
    status: Optional[ResignationStatus] = ResignationStatus.PENDING
    release_type: Optional[ReleaseType] = None


class EmployeeResignationUpdate(BaseModel):
    last_working_day: Optional[date] = None
    reason: Optional[str] = None
    status: Optional[ResignationStatus] = None
    feedback: Optional[str] = None
    approved_by: Optional[str] = None
    retained_on: Optional[date] = None
    retention_reason: Optional[str] = None
    retained_by: Optional[str] = None
    release_type: Optional[ReleaseType] = None
    actual_release_date: Optional[date] = None
    release_approved_by: Optional[str] = None
    early_release_reason: Optional[str] = None


class EmployeeSchema(BaseModel):
    id: str
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    employee_id: Optional[str] = None
    profile_pic: Optional[str] = None

    class Config:
        orm_mode = True
        from_attributes = True  # Required for SQLAlchemy models


class ResignationListSchema(BaseModel):
    id: int
    employees_id: str
    employee: EmployeeSchema  # Include employee details
    resignation_date: date
    last_working_day: Optional[date]
    reason: Optional[str] = None
    status: str
    feedback: Optional[str] = None
    created_at: date
    updated_at: Optional[date] = None
    approved_by: Optional[str] = None
    retained_on: Optional[date] = None
    retention_reason: Optional[str] = None
    retained_by: Optional[str] = None
    release_type: Optional[str] = None
    actual_release_date: Optional[date] = None
    release_approved_by: Optional[str] = None
    early_release_reason: Optional[str] = None

    class Config:
        orm_mode = True
        from_attributes = True  # Required for SQLAlchemy models


class ResignationResponse(BaseModel):
    total_count: int
    items: List[ResignationListSchema]

    class Config:
        orm_mode = True
