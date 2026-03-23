from datetime import date
from typing import List, Optional

from pydantic import BaseModel


class DailyReportRequest(BaseModel):
    report_date: Optional[date] = None
    project_ids: Optional[List[int]] = None
    dry_run: bool = False


class DailyReportLogItem(BaseModel):
    employee_id: Optional[str] = None
    employee_name: str
    task_title: Optional[str] = None
    status: Optional[str] = None
    spent_hours: str
    info: Optional[str] = None


class ProjectDailyReportPreview(BaseModel):
    project_id: int
    project_name: str
    report_date: date
    recipients: List[str]
    total_hours: str
    total_logs: int
    logs: List[DailyReportLogItem]


class DailyReportResult(BaseModel):
    project_id: int
    project_name: str
    status: str
    recipients: List[str]
    sender_type: Optional[str] = None
    sender_email: Optional[str] = None
    message: Optional[str] = None


class DailyReportSendResponse(BaseModel):
    report_date: date
    total_projects: int
    sent_projects: int
    failed_projects: int
    results: List[DailyReportResult]
