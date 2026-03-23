from datetime import datetime
from typing import Optional, List, Union

from pydantic import BaseModel, field_validator
from app.db.models import SMTPEncryptionEnum


# Base schema for shared attributes
class ProjectBase(BaseModel):
    project_number: Optional[str] = None
    name: str
    description: Optional[str] = None
    owner_id: Optional[str] = None
    status: Optional[str] = "created"
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    progress_percentage: Optional[float] = 0


# Schema for creating a project
class ProjectCreate(ProjectBase):
    pass


# Schema for updating a project
class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    progress_percentage: Optional[float] = None


# Schema for returning project data
class ProjectResponse(ProjectBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True


class ProjectTeamMemberBase(BaseModel):
    project_id: int
    team_member_id: str


class ProjectTeamMemberCreate(BaseModel):
    project_id: int
    team_member_id: Union[str, List[str]]

    @field_validator("team_member_id")
    @classmethod
    def validate_member_input(cls, team_member_id):

        if isinstance(team_member_id, list):
            if len(team_member_id) == 0:
                raise ValueError("team_member_id list cannot be empty")
            if any(not member_id for member_id in team_member_id):
                raise ValueError("team_member_id list cannot contain empty values")
        elif not team_member_id:
            raise ValueError("team_member_id is required")

        return team_member_id


class ProjectTeamMemberUpdate(BaseModel):
    project_id: Optional[int] = None
    team_member_id: Optional[str] = None


class ProjectTeamMemberEmployeeResponse(BaseModel):
    employee_id: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    job_title: Optional[str] = None
    employment_type: Optional[str] = None

    class Config:
        orm_mode = True


class ProjectTeamMemberResponse(ProjectTeamMemberBase):
    id: int
    created_at: datetime
    employee: Optional[ProjectTeamMemberEmployeeResponse] = None

    class Config:
        orm_mode = True


class ProjectReportingInfoBase(BaseModel):
    project_id: int
    daily_reporting_email: Optional[str] = None
    weekly_reporting_email: Optional[str] = None


class ProjectReportingInfoCreate(ProjectReportingInfoBase):
    pass


class ProjectReportingInfoUpdate(BaseModel):
    daily_reporting_email: Optional[str] = None
    weekly_reporting_email: Optional[str] = None


class ProjectReportingInfoResponse(ProjectReportingInfoBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True


class ProjectSMTPInfoBase(BaseModel):
    project_id: int
    smtp_host: str
    smtp_port: int
    smtp_username: Optional[str] = None
    from_name: str
    from_email: str
    reply_to_email: Optional[str] = None
    encryption: SMTPEncryptionEnum
    use_smtp_authentication: bool = True


class ProjectSMTPInfoCreate(ProjectSMTPInfoBase):
    smtp_password: Optional[str] = None


class ProjectSMTPInfoUpdate(BaseModel):
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    from_name: Optional[str] = None
    from_email: Optional[str] = None
    reply_to_email: Optional[str] = None
    encryption: Optional[SMTPEncryptionEnum] = None
    use_smtp_authentication: Optional[bool] = None


class ProjectSMTPInfoResponse(ProjectSMTPInfoBase):
    id: int
    smtp_password: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True
