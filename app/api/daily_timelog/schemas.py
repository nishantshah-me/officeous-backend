from datetime import datetime
from typing import Optional

from pydantic import BaseModel


# Base schema
class EmployeeDailyTimeLogBase(BaseModel):
    attendance_date: Optional[datetime] = None
    employees_id: Optional[str] = None
    task_title: Optional[str] = None
    spent_hours: Optional[float] = None
    status: Optional[str] = "created"
    tasks: Optional[str] = None
    sub_tasks: Optional[str] = None
    info: Optional[str] = None


# Schema for creating a new log
class EmployeeDailyTimeLogCreate(EmployeeDailyTimeLogBase):
    project_id: Optional[int] = None



# Schema for updating an existing log
class EmployeeDailyTimeLogUpdate(EmployeeDailyTimeLogBase):
    project_id: Optional[int] = None


# Schema for the response
class EmployeeDailyTimeLogResponse(EmployeeDailyTimeLogBase):
    id: int
    project_name: Optional[str] = None

    class Config:
        orm_mode = True
