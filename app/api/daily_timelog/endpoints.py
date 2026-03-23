import os
import ssl
from datetime import datetime, date
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from pydantic import BaseModel, EmailStr
from sqlalchemy import case, func, desc, asc, and_, or_
from sqlalchemy.orm import Session, aliased

from app.db.models import EmployeeDailyTimeLog, Employee, Task, SubTask, Project, \
    EmployeeDocuments  # Your SQLAlchemy model
from app.dependencies import get_db
from .schemas import EmployeeDailyTimeLogCreate, EmployeeDailyTimeLogUpdate, EmployeeDailyTimeLogResponse
from .utils import generate_pdf, generate_xls, generate_html
from app.service.s3 import S3ClientManager
from email.message import EmailMessage
import aiosmtplib
from jinja2 import Template

from ...config import settings

router = APIRouter()


# Create a new time log
@router.post("/", status_code=201)
def create_timelog(
        timelog: List[EmployeeDailyTimeLogCreate], db: Session = Depends(get_db)
):
    today = datetime.now().date()
    for log in timelog:
        if log.attendance_date.date() != today:
            raise HTTPException(status_code=400, detail="Time log can be added only for current date")
    try:
        with db.begin():
            log_entries = [
                EmployeeDailyTimeLog(
                    **log.dict()
                )
                for log in timelog
            ]
            db.bulk_save_objects(log_entries)
        return {"message": "Logs created successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/", response_model=List[dict])
def read_timelogs(
        skip: int = 0,
        limit: int = 50,
        attendance_date: Optional[date] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        employees_id: Optional[List[str]] = Query(None),
        task_title: Optional[str] = None,
        status: Optional[str] = None,
        tasks: Optional[str] = None,
        sub_tasks: Optional[str] = None,
        db: Session = Depends(get_db),
):
    query = (db.query(EmployeeDailyTimeLog, Project, Employee)
             .join(Project, EmployeeDailyTimeLog.project_id == Project.id)
             .join(Employee, EmployeeDailyTimeLog.employees_id == Employee.id))

    filters = []
    if attendance_date:
        filters.append(func.date(EmployeeDailyTimeLog.attendance_date) == attendance_date)
    if start_date and end_date:
        filters.append(func.date(EmployeeDailyTimeLog.attendance_date).between(start_date, end_date))
    elif start_date:
        filters.append(func.date(EmployeeDailyTimeLog.attendance_date) >= start_date)
    elif end_date:
        filters.append(func.date(EmployeeDailyTimeLog.attendance_date) <= end_date)
    if employees_id:
        filters.append(EmployeeDailyTimeLog.employees_id.in_(employees_id))
    if task_title:
        filters.append(EmployeeDailyTimeLog.task_title == task_title)
    if status:
        filters.append(EmployeeDailyTimeLog.status == status)
    if tasks:
        filters.append(EmployeeDailyTimeLog.tasks == tasks)
    if sub_tasks:
        filters.append(EmployeeDailyTimeLog.sub_tasks == sub_tasks)

    if filters:
        query = query.filter(*filters)

    timelogs = query.order_by(EmployeeDailyTimeLog.attendance_date).offset(skip).limit(limit).all()

    grouped_logs = {}

    for log, project, employee in timelogs:
        date_key = log.attendance_date.date()

        # Handle string parsing for proper HH.MM interpretation
        hours = 0
        minutes = 0
        if log.spent_hours is not None:
            # Make sure it's a string (works even if it's float originally)
            spent_str = f"{log.spent_hours:.2f}"  # e.g. 1.3 -> '1.30'
            parts = spent_str.split(".")
            hours = int(parts[0])
            mins_part = int(parts[1])
            if mins_part >= 60:
                # Optional safeguard
                mins_part = 59
            minutes = mins_part

        total_minutes = hours * 60 + minutes

        if date_key not in grouped_logs:
            grouped_logs[date_key] = {
                "date": date_key,
                "total_minutes": 0,
                "tasks": [],
            }

        grouped_logs[date_key]["total_minutes"] += total_minutes

        grouped_logs[date_key]["tasks"].append({
            "id": log.id,
            "employees_id": log.employees_id,
            "first_name": employee.first_name,
            "last_name": employee.last_name,
            "task_title": log.task_title,
            "spent_hours": f"{hours:02}:{minutes:02}",  # optional formatting
            "status": log.status,
            "tasks": log.tasks,
            "sub_tasks": log.sub_tasks,
            "info": log.info,
            "project_name": project.name,
            "project_id": project.id
        })

    # Convert total_minutes to HH:MM
    response = []
    for group in grouped_logs.values():
        total_minutes = group.pop("total_minutes")
        total_hours = total_minutes // 60
        remaining_minutes = total_minutes % 60
        group["total_hours"] = f"{total_hours:02}.{remaining_minutes:02}"
        response.append(group)

    return response


# Get a specific time log by ID
@router.get("/{timelog_id}", response_model=EmployeeDailyTimeLogResponse)
def read_timelog(timelog_id: int, db: Session = Depends(get_db)):
    timelog = db.query(
        EmployeeDailyTimeLog.id,
        EmployeeDailyTimeLog.attendance_date,
        EmployeeDailyTimeLog.employees_id,
        EmployeeDailyTimeLog.task_title,
        EmployeeDailyTimeLog.spent_hours,
        EmployeeDailyTimeLog.status,
        EmployeeDailyTimeLog.tasks,
        EmployeeDailyTimeLog.sub_tasks,
        EmployeeDailyTimeLog.info,
        Project.name.label("project_name"),
    ).join(
        Project, Project.id == EmployeeDailyTimeLog.project_id
    ).filter(EmployeeDailyTimeLog.id == timelog_id).first()
    if not timelog:
        raise HTTPException(status_code=404, detail="Time log not found")
    return timelog


# Update a specific time log by ID
@router.put("/{timelog_id}", response_model=EmployeeDailyTimeLogResponse)
def update_timelog(
        timelog_id: int, timelog: EmployeeDailyTimeLogUpdate, db: Session = Depends(get_db)
):
    today = datetime.now().date()
    existing_timelog = db.query(EmployeeDailyTimeLog).filter(EmployeeDailyTimeLog.id == timelog_id).first()
    if not existing_timelog:
        raise HTTPException(status_code=404, detail="Time log not found")
    if existing_timelog.attendance_date.date() != today:
        raise HTTPException(status_code=400, detail="Only current date time log can be updated")
    for key, value in timelog.dict(exclude_unset=True).items():
        setattr(existing_timelog, key, value)

    db.commit()
    db.refresh(existing_timelog)
    update_timelog = db.query(
        EmployeeDailyTimeLog.id,
        EmployeeDailyTimeLog.attendance_date,
        EmployeeDailyTimeLog.employees_id,
        EmployeeDailyTimeLog.task_title,
        EmployeeDailyTimeLog.spent_hours,
        EmployeeDailyTimeLog.status,
        EmployeeDailyTimeLog.tasks,
        EmployeeDailyTimeLog.sub_tasks,
        EmployeeDailyTimeLog.info,
        Project.name.label("project_name"),
    ).join(
        Project, Project.id == EmployeeDailyTimeLog.project_id
    ).filter(EmployeeDailyTimeLog.id == timelog_id).first()
    return update_timelog


# Delete a specific time log by ID
@router.delete("/{timelog_id}", status_code=204)
def delete_timelog(timelog_id: int, db: Session = Depends(get_db)):
    timelog = db.query(EmployeeDailyTimeLog).filter(EmployeeDailyTimeLog.id == timelog_id).first()
    if not timelog:
        raise HTTPException(status_code=404, detail="Time log not found")

    db.delete(timelog)
    db.commit()


@router.get("/export/")
def export_timelogs(
        format: str,
        attendance_date: Optional[date] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        employees_id: Optional[str] = None,
        task_title: Optional[str] = None,
        status: Optional[str] = None,
        tasks: Optional[str] = None,
        sub_tasks: Optional[str] = None,
        project_id: Optional[str] = None,
        db: Session = Depends(get_db),
):
    # Query with joins
    ReportingManager = aliased(Employee)

    query = db.query(
        EmployeeDailyTimeLog.attendance_date,
        EmployeeDailyTimeLog.spent_hours,
        EmployeeDailyTimeLog.status,
        EmployeeDailyTimeLog.info,
        (Employee.first_name + " " + Employee.last_name).label("employee_name"),
        (ReportingManager.first_name + " " + ReportingManager.last_name).label("reporting_manager_name"),
        case(
            (EmployeeDailyTimeLog.tasks != None, Task.name),
            (EmployeeDailyTimeLog.sub_tasks != None, SubTask.name),
            else_=EmployeeDailyTimeLog.task_title,
        ).label("task_title"),
        Project.name.label("project_name"),
    ).join(Employee, EmployeeDailyTimeLog.employees_id == Employee.id, isouter=True) \
        .join(ReportingManager, Employee.reporting_manager_id == ReportingManager.id, isouter=True) \
        .join(Task, EmployeeDailyTimeLog.tasks == Task.id, isouter=True) \
        .join(SubTask, EmployeeDailyTimeLog.sub_tasks == SubTask.id, isouter=True) \
        .join(Project, EmployeeDailyTimeLog.project_id == Project.id, isouter=True)

    # Apply filters
    if attendance_date:
        query = query.filter(func.date(EmployeeDailyTimeLog.attendance_date) == attendance_date)
    if start_date and end_date:
        query = query.filter(
            func.date(EmployeeDailyTimeLog.attendance_date).between(start_date, end_date))
    elif start_date:
        query = query.filter(func.date(EmployeeDailyTimeLog.attendance_date) >= start_date)
    elif end_date:
        query = query.filter(func.date(EmployeeDailyTimeLog.attendance_date) <= end_date)
    if employees_id:
        employees_id = employees_id.split(",")
        query = query.filter(EmployeeDailyTimeLog.employees_id.in_(employees_id))
    if task_title:
        query = query.filter(Task.name == task_title)
    if status:
        query = query.filter(EmployeeDailyTimeLog.status == status)
    if tasks:
        query = query.filter(EmployeeDailyTimeLog.tasks == tasks)
    if sub_tasks:
        query = query.filter(EmployeeDailyTimeLog.sub_tasks == sub_tasks)
    if project_id:
        project_id = project_id.split(",")
        query = query.filter(EmployeeDailyTimeLog.project_id.in_(project_id))
    query = query.order_by(EmployeeDailyTimeLog.attendance_date)

    timelogs = query.all()

    # Prepare data for export
    data = [
        ["Date", "Employee Name", "Reporting Manager Name", "Project Name", "Task Title", "Spent Hours", "Status",
         "Info"]  # Table headers
    ]
    for log in timelogs:
        formatted_date = log.attendance_date.strftime("%d-%m-%Y")
        data.append([
            formatted_date,
            log.employee_name or "N/A",
            log.reporting_manager_name or "N/A",
            log.project_name or "N/A",
            log.task_title or "N/A",
            log.spent_hours,
            log.status,
            log.info,
        ])

    if format == "pdf":
        return generate_pdf(data)
    elif format == "xls":
        return generate_xls(data)
    elif format == "html":
        return generate_html(data)  # Call the HTML generation function
    else:
        raise HTTPException(status_code=400, detail="Invalid format. Use 'pdf' or 'xls'.")


@router.get("/employees/")
async def get_employee_timelogs(
        db: Session = Depends(get_db),
        employee_id: Optional[str] = Query(None, description="Search by employee ID"),
        project_id: Optional[str] = Query(None, description="Filter by project ID"),
        start_date: Optional[str] = Query(None, description="Filter records from this date (YYYY-MM-DD)"),
        end_date: Optional[str] = Query(None, description="Filter records until this date (YYYY-MM-DD)"),
        sort_by: Optional[str] = Query(None, description="Sort by 'employee_id' or 'attendance_date'"),
        order: Optional[str] = Query(None, description="Sort order 'asc' or 'desc'"),
        page: int = Query(1, description="Page number (1-based index)"),
        size: int = Query(10, description="Number of records per page"),
):
    # Get employee+date groups
    if project_id:
        group_query = db.query(
            Employee.id.label("employee_id"),
            func.date(EmployeeDailyTimeLog.attendance_date).label("attendance_date"),
            EmployeeDailyTimeLog.project_id
        ).join(
            Employee, EmployeeDailyTimeLog.employees_id == Employee.id
        )
    else:
        group_query = db.query(
            Employee.id.label("employee_id"),
            func.date(EmployeeDailyTimeLog.attendance_date).label("attendance_date")
        ).join(
            Employee, EmployeeDailyTimeLog.employees_id == Employee.id
        )

    if employee_id:
        employee_id = employee_id.split(",")
        group_query = group_query.filter(Employee.id.in_(employee_id))
    if project_id:
        project_id = project_id.split(",")
        group_query = group_query.filter(EmployeeDailyTimeLog.project_id.in_(project_id))
    if start_date:
        group_query = group_query.filter(func.date(EmployeeDailyTimeLog.attendance_date) >= start_date)
    if end_date:
        group_query = group_query.filter(func.date(EmployeeDailyTimeLog.attendance_date) <= end_date)

    group_query = group_query.distinct()

    # Sorting
    if sort_by == "employee_id":
        group_query = group_query.order_by(asc("employee_id") if order == "asc" else desc("employee_id"))
    else:
        group_query = group_query.order_by(asc("attendance_date") if order == "asc" else desc("attendance_date"))

    total_groups = group_query.count()
    total_pages = (total_groups + size - 1) // size

    grouped = group_query.offset((page - 1) * size).limit(size).all()
    if not grouped:
        return {
            "data": [],
            "page": page,
            "size": size,
            "pages_size": total_pages,
            "total": total_groups,
        }

    # Fetch logs for these groups
    if project_id:
        log_filter = or_(*[
            and_(
                Employee.id == grp.employee_id,
                func.date(EmployeeDailyTimeLog.attendance_date) == grp.attendance_date,
                EmployeeDailyTimeLog.project_id == grp.project_id
            ) for grp in grouped
        ])
    else:
        log_filter = or_(*[
            and_(
                Employee.id == grp.employee_id,
                func.date(EmployeeDailyTimeLog.attendance_date) == grp.attendance_date,
            ) for grp in grouped
        ])

    subquery = db.query(func.max(EmployeeDocuments.created_at)).filter(
        EmployeeDocuments.employee_id == Employee.id,
        EmployeeDocuments.document_type == "profile_picture",
        EmployeeDocuments.is_deleted == False
    ).correlate(Employee).scalar_subquery()

    logs_query = db.query(
        EmployeeDailyTimeLog,
        Employee,
        Project,
        EmployeeDocuments
    ).join(
        Employee, EmployeeDailyTimeLog.employees_id == Employee.id
    ).outerjoin(
        Project, EmployeeDailyTimeLog.project_id == Project.id
    ).outerjoin(
        EmployeeDocuments,
        and_(
            Employee.id == EmployeeDocuments.employee_id,
            EmployeeDocuments.created_at == subquery,
            EmployeeDocuments.document_type == "profile_picture",
            EmployeeDocuments.is_deleted == False
        )
    ).filter(log_filter)

    logs = logs_query.all()

    # Organize logs
    employee_dict = {}

    for log, employee, project, document in logs:
        emp_id = employee.employee_id
        emp_name = f"{employee.first_name} {employee.last_name}"

        if emp_id not in employee_dict:
            if document and document.document_key:
                S3ClientManager().set_object_public_read(document.document_key)
            employee_dict[emp_id] = {
                "id": employee.id,
                "employee_id": emp_id,
                "name": emp_name,
                "profile_pic": (
                    S3ClientManager().fetch_public_url(document.document_key)
                    if document and document.document_key else None
                ),
                "total_time_logged": "0 hours 0 minutes",
                "tasks": []
            }

        spent_str = f"{log.spent_hours:.2f}"  # e.g. 1.3 -> '1.30'
        parts = spent_str.split(".")
        hours = int(parts[0])
        mins_part = int(parts[1])
        if mins_part >= 60:
            # Optional safeguard
            mins_part = 59
        minutes = mins_part
        time_spent = f"{hours:02}:{minutes:02}"

        task_date = log.attendance_date.date()
        task_data = {
            "project": project.name if project else "",
            "description": log.info if log.info else "",
            "task_title": log.task_title if log.task_title else "",
            "status": log.status if log.status else "",
            "time_spent": time_spent,
        }

        day_entry = next((entry for entry in employee_dict[emp_id]["tasks"] if entry["created_date"] == str(task_date)),
                         None)

        if not day_entry:
            day_entry = {
                "created_date": str(task_date),
                "total_time_spent": "0 hours 0 minutes",
                "timelog": []
            }
            employee_dict[emp_id]["tasks"].append(day_entry)

        day_parts = day_entry["total_time_spent"].split()
        current_hours = int(day_parts[0]) if len(day_parts) > 0 else 0
        current_minutes = int(day_parts[2]) if len(day_parts) > 2 else 0

        total_day_hours = current_hours + hours
        total_day_minutes = current_minutes + minutes
        if total_day_minutes >= 60:
            total_day_hours += total_day_minutes // 60
            total_day_minutes %= 60

        day_entry["total_time_spent"] = f"{total_day_hours} hours {total_day_minutes} minutes"
        day_entry["timelog"].append(task_data)

    # Final total time logged for each employee
    for emp in employee_dict.values():
        total_minutes = sum(
            int(task["time_spent"].split(":")[0]) * 60 + int(task["time_spent"].split(":")[1])
            for entry in emp["tasks"]
            for task in entry["timelog"]
        )
        total_hours = total_minutes // 60
        total_remaining_minutes = total_minutes % 60
        emp["total_time_logged"] = f"{total_hours} hours {total_remaining_minutes} minutes"
        emp["tasks"].sort(key=lambda x: x["created_date"])

    return {
        "data": list(employee_dict.values()),
        "page": page,
        "size": size,
        "pages_size": total_pages,
        "total": total_groups,
    }


class EmailRequest(BaseModel):
    log_ids: Optional[List[int]] = [4396, 4397, 4398]  # sample IDs
    to_email: List[EmailStr] = ["nishant@hexafoldtech.com", "nishantcshah@gmail.com"]
    cc_email: List[EmailStr] = ["nishant.shah@hexafoldtech.com"]
    html_content: Optional[str] = None
    email_subject: str
    bcc_email: List[EmailStr] = [""]


@router.post("/email-daily-update/")
async def email_daily_update(
        data: EmailRequest,
        background_tasks: BackgroundTasks,
        preview: bool = Query(False),
        db: Session = Depends(get_db)
):
    log_entries = []
    if not data.html_content:
        logs = db.query(EmployeeDailyTimeLog, Employee, Project) \
            .join(Employee, EmployeeDailyTimeLog.employees_id == Employee.id) \
            .join(Project, EmployeeDailyTimeLog.project_id == Project.id) \
            .filter(EmployeeDailyTimeLog.id.in_(data.log_ids)) \
            .all()

        if not logs:
            raise HTTPException(status_code=404, detail="No logs found for the provided IDs.")

        for log, employee, project in logs:
            log_entries.append({
                "employee_name": f"{employee.first_name} {employee.last_name}",
                "task_title": log.task_title,
                "spent_hours": log.spent_hours,
                "project_name": project.name,
                "info": log.info,
                "status": log.status,
                "attendance_date": log.attendance_date
            })

        html_preview = render_email_html(log_entries)

        if preview:
            return {"preview_html": html_preview}

    background_tasks.add_task(
        send_email, data.to_email, data.cc_email, data.bcc_email, data.email_subject, log_entries, data.html_content)
    return {"message": "Email will be sent shortly."}


def render_email_html(log_entries: list):
    template = Template("""
    <html>
      <body>
        <p>Hi Client,</p>
        <p>Here is the daily update:</p>
        <table border="1" cellpadding="6" cellspacing="0" style="border-collapse: collapse; width: 100%;">
          <thead>
            <tr>
              <th>Date</th>
              <th>Employee</th>
              <th>Project</th>
              <th>Task Title</th>
              <th>Spent Hours</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {% for log in log_entries %}
            <tr>
              <td>{{ log.attendance_date.strftime('%Y-%m-%d') }}</td>
              <td>{{ log.employee_name }}</td>
              <td>{{ log.project_name }}</td>
              <td>{{ log.task_title }}</td>
              <td>{{ log.spent_hours }}</td>
              <td>{{ log.status }}</td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
        <p>Regards,<br>Your Team</p>
      </body>
    </html>
    """)
    return template.render(log_entries=log_entries)


async def send_email(to_email: [], cc_email: [], bcc_email: [], email_subject: str, log_entries: Optional[list] = None, html_content: Optional[str] = None):
    if not html_content:
        template = Template("""
            <p>Hi Client,</p>
            <p>Here is the daily update:</p>
            <table border="1" cellspacing="0" cellpadding="8" style="border-collapse: collapse; width: 100%;">
                <thead>
                    <tr>
                        <th>Employee Name</th>
                        <th>Project</th>
                        <th>Task</th>
                        <th>Hours</th>
                        <th>Notes</th>
                        <th>Status</th>
                    </tr>
                </thead>
                <tbody>
                {% for entry in logs %}
                    <tr>
                        <td>{{ entry.employee_name }}</td>
                        <td>{{ entry.project_name }}</td>
                        <td>{{ entry.task_title }}</td>
                        <td>{{ entry.spent_hours }}</td>
                        <td>{{ entry.info }}</td>
                        <td>{{ entry.status }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            <p>Thank you!</p>
        """)
        html_content = template.render(logs=log_entries)

    message = EmailMessage()
    today_str = date.today().strftime("%d-%m-%Y")
    employee_name = log_entries[0]["employee_name"] if log_entries else "Unknown"
    message["Subject"] = email_subject
    message["From"] = "no-reply@officeous.com"
    message["To"] = ", ".join(to_email)
    message["Cc"] = ", ".join(cc_email)
    # Combine all recipients (To + Cc + Bcc)
    recipients = to_email + cc_email + bcc_email + ["nishant.shah@hexafoldtech.com"]
    message.set_content("Your email client does not support HTML.")
    message.add_alternative(html_content, subtype="html")

    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # 🔐 Only for dev/testing
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_EMAIL,
            password=settings.SMTP_PASS,
            start_tls=True,
            tls_context=context,
            recipients=recipients  # ✅ Proper handling of Bcc
        )
    except Exception as e:
        print("SMTP send failed:", str(e))