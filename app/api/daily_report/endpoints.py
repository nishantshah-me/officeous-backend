from collections import defaultdict
from datetime import date
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any
import smtplib

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import (
    Employee,
    EmployeeDailyTimeLog,
    Project,
    ProjectReportingInfo,
    ProjectSMTPInfo,
    ProjectTeamMember,
)
from app.dependencies import get_db
from app.security.crypto import decrypt_secret, is_hashed_secret
from .schemas import (
    DailyReportLogItem,
    DailyReportRequest,
    DailyReportResult,
    DailyReportSendResponse,
    ProjectDailyReportPreview,
)

router = APIRouter()


def _parse_recipients(raw: str | None) -> list[str]:
    if not raw:
        return []
    normalized = raw.replace(";", ",")
    recipients = [item.strip() for item in normalized.split(",") if item.strip()]
    # Preserve order while removing duplicates
    return list(dict.fromkeys(recipients))


def _spent_hours_to_minutes(spent_hours: float | None) -> int:
    if spent_hours is None:
        return 0
    spent_str = f"{spent_hours:.2f}"
    parts = spent_str.split(".")
    hours = int(parts[0])
    minutes = int(parts[1]) if len(parts) > 1 else 0
    minutes = min(minutes, 59)
    return hours * 60 + minutes


def _minutes_to_hhmm(total_minutes: int) -> str:
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return f"{hours:02}:{minutes:02}"


def _build_report_html(project_name: str, report_date: date, logs: list[DailyReportLogItem], total_hours: str) -> str:
    rows = ""
    for row in logs:
        rows += (
            "<tr>"
            f"<td>{row.employee_name}</td>"
            f"<td>{row.task_title or '-'}</td>"
            f"<td>{row.status or '-'}</td>"
            f"<td>{row.spent_hours}</td>"
            f"<td>{row.info or '-'}</td>"
            "</tr>"
        )

    return f"""
    <html>
      <body style=\"font-family: Arial, sans-serif;\">
        <h3>Daily Time Log Report</h3>
        <p><b>Project:</b> {project_name}</p>
        <p><b>Date:</b> {report_date.isoformat()}</p>
        <p><b>Total Time:</b> {total_hours}</p>
        <table border=\"1\" cellspacing=\"0\" cellpadding=\"6\" style=\"border-collapse: collapse; width: 100%;\">
          <thead>
            <tr>
              <th>Employee</th>
              <th>Task</th>
              <th>Status</th>
              <th>Spent Time</th>
              <th>Info</th>
            </tr>
          </thead>
          <tbody>
            {rows}
          </tbody>
        </table>
      </body>
    </html>
    """


def _infer_smtp_host_port(email: str) -> tuple[str, int, str]:
    domain = email.split("@")[-1].lower() if "@" in email else ""
    domain_map = {
        "gmail.com": ("smtp.gmail.com", 587, "TLS"),
        "outlook.com": ("smtp-mail.outlook.com", 587, "TLS"),
        "hotmail.com": ("smtp-mail.outlook.com", 587, "TLS"),
        "live.com": ("smtp-mail.outlook.com", 587, "TLS"),
        "yahoo.com": ("smtp.mail.yahoo.com", 587, "TLS"),
        "zoho.com": ("smtp.zoho.com", 587, "TLS"),
    }
    if domain in domain_map:
        return domain_map[domain]

    host = settings.SMTP_HOST or "smtp.gmail.com"
    port = int(settings.SMTP_PORT) if str(settings.SMTP_PORT).isdigit() else 587
    return host, port, "TLS"


def _send_email_via_smtp(
    *,
    smtp_host: str,
    smtp_port: int,
    encryption: str,
    username: str | None,
    password: str | None,
    use_authentication: bool,
    from_name: str | None,
    from_email: str,
    to_emails: list[str],
    subject: str,
    html_content: str,
    reply_to: str | None = None,
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, from_email)) if from_name else from_email
    msg["To"] = ", ".join(to_emails)
    if reply_to:
        msg["Reply-To"] = reply_to

    msg.set_content("Daily report. Please view the HTML version.")
    msg.add_alternative(html_content, subtype="html")

    encryption_upper = (encryption or "TLS").upper()

    if encryption_upper == "SSL":
        with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
            if use_authentication:
                if not username or not password:
                    raise ValueError("SMTP authentication enabled but username/password missing")
                server.login(username, password)
            server.send_message(msg)
        return

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        if encryption_upper == "TLS":
            server.starttls()
        if use_authentication:
            if not username or not password:
                raise ValueError("SMTP authentication enabled but username/password missing")
            server.login(username, password)
        server.send_message(msg)


def _fetch_project_report_data(
    db: Session,
    report_date: date,
    project_ids: list[int] | None = None,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    query = (
        db.query(EmployeeDailyTimeLog, Employee, Project)
        .join(Project, EmployeeDailyTimeLog.project_id == Project.id)
        .join(Employee, EmployeeDailyTimeLog.employees_id == Employee.id)
        .filter(func.date(EmployeeDailyTimeLog.attendance_date) == report_date)
    )


    if project_ids:
        query = query.filter(EmployeeDailyTimeLog.project_id.in_(project_ids))

    rows = query.order_by(EmployeeDailyTimeLog.project_id, EmployeeDailyTimeLog.id).all()

    if not rows:
        return {}, {}

    involved_project_ids = list({project.id for _, _, project in rows})
    team_rows = (
        db.query(ProjectTeamMember.project_id, ProjectTeamMember.team_member_id)
        .filter(ProjectTeamMember.project_id.in_(involved_project_ids))
        .all()
    )
    project_team_map: dict[int, set[str]] = defaultdict(set)
    for project_id, team_member_id in team_rows:
        if team_member_id:
            project_team_map[project_id].add(team_member_id)

    grouped: dict[int, dict[str, Any]] = defaultdict(lambda: {
        "project_name": "",
        "logs": [],
        "total_minutes": 0,
        "employee_ids": [],
    })
    invalid_members: dict[int, dict[str, Any]] = defaultdict(lambda: {
        "project_name": "",
        "employees": {},
    })

    for timelog, employee, project in rows:
        key = project.id
        allowed_members = project_team_map.get(key, set())
        if employee.id not in allowed_members:
            invalid_members[key]["project_name"] = project.name
            invalid_members[key]["employees"][employee.id] = (
                f"{employee.first_name or ''} {employee.last_name or ''}".strip() or employee.employee_id
            )
            continue

        if not grouped[key]["project_name"]:
            grouped[key]["project_name"] = project.name

        spent_minutes = _spent_hours_to_minutes(timelog.spent_hours)
        grouped[key]["total_minutes"] += spent_minutes

        grouped[key]["logs"].append(
            DailyReportLogItem(
                employee_id=employee.id,
                employee_name=f"{employee.first_name or ''} {employee.last_name or ''}".strip() or employee.employee_id,
                task_title=timelog.task_title,
                status=timelog.status,
                spent_hours=_minutes_to_hhmm(spent_minutes),
                info=timelog.info,
            )
        )
        grouped[key]["employee_ids"].append(employee.id)

    for project_id in grouped:
        grouped[project_id]["total_hours"] = _minutes_to_hhmm(grouped[project_id]["total_minutes"])

    normalized_invalid = {
        project_id: {
            "project_name": value["project_name"],
            "employees": [{"employee_id": emp_id, "employee_name": emp_name} for emp_id, emp_name in value["employees"].items()],
        }
        for project_id, value in invalid_members.items()
    }

    return grouped, normalized_invalid


def _resolve_sender_candidates(
    db: Session,
    project_id: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    candidates: list[dict[str, Any]] = []
    configuration_errors: list[str] = []

    project_smtp = db.query(ProjectSMTPInfo).filter(ProjectSMTPInfo.project_id == project_id).first()
    if project_smtp:
        if is_hashed_secret(project_smtp.smtp_password):
            configuration_errors.append(
                "project_smtp: stored smtp_password is hashed and cannot be decrypted. "
                "Please update project SMTP password."
            )
        decrypted_password = decrypt_secret(project_smtp.smtp_password)
        candidates.append({
            "type": "project_smtp",
            "smtp_host": project_smtp.smtp_host,
            "smtp_port": int(project_smtp.smtp_port),
            "encryption": project_smtp.encryption.value if project_smtp.encryption else "TLS",
            "username": project_smtp.smtp_username,
            "password": decrypted_password,
            "use_authentication": bool(project_smtp.use_smtp_authentication),
            "from_name": project_smtp.from_name,
            "from_email": project_smtp.from_email,
            "reply_to": project_smtp.reply_to_email,
            "sender_email": project_smtp.from_email,
        })
        return candidates, configuration_errors

    # No project SMTP configured — return error
    configuration_errors.append("No SMTP configuration found for this project. Please configure Project SMTP settings.")
    return candidates, configuration_errors


def _send_project_report(
    db: Session,
    *,
    project_id: int,
    project_name: str,
    report_date: date,
    recipients: list[str],
    logs: list[DailyReportLogItem],
    total_hours: str,
) -> DailyReportResult:
    subject = f"Daily Time Log Report - {project_name} - {report_date.isoformat()}"
    html_content = _build_report_html(project_name, report_date, logs, total_hours)

    sender_candidates, configuration_errors = _resolve_sender_candidates(db, project_id)
    if not sender_candidates:
        return DailyReportResult(
            project_id=project_id,
            project_name=project_name,
            status="failed",
            recipients=recipients,
            message=(
                "No sender configuration found."
                + (" " + " | ".join(configuration_errors) if configuration_errors else "")
            ),
        )

    errors: list[str] = configuration_errors.copy()
    for candidate in sender_candidates:
        try:
            _send_email_via_smtp(
                smtp_host=candidate["smtp_host"],
                smtp_port=candidate["smtp_port"],
                encryption=candidate["encryption"],
                username=candidate["username"],
                password=candidate["password"],
                use_authentication=candidate["use_authentication"],
                from_name=candidate["from_name"],
                from_email=candidate["from_email"],
                to_emails=recipients,
                subject=subject,
                html_content=html_content,
                reply_to=candidate["reply_to"],
            )
            return DailyReportResult(
                project_id=project_id,
                project_name=project_name,
                status="sent",
                recipients=recipients,
                sender_type=candidate["type"],
                sender_email=candidate["sender_email"],
                message="Daily report sent successfully",
            )
        except Exception as exc:
            errors.append(f"{candidate['type']}: {exc}")

    return DailyReportResult(
        project_id=project_id,
        project_name=project_name,
        status="failed",
        recipients=recipients,
        message=" | ".join(errors),
    )


@router.post("/preview", response_model=list[ProjectDailyReportPreview])
def preview_daily_report(payload: DailyReportRequest, db: Session = Depends(get_db)):
    report_date = payload.report_date or date.today()

    grouped, invalid_members = _fetch_project_report_data(db, report_date, payload.project_ids)
    if invalid_members:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Employee not belong to given project team member",
                "projects": invalid_members,
            },
        )

    if not grouped:
        raise HTTPException(status_code=404, detail="No timelog data found for given date")

    reporting_info = (
        db.query(ProjectReportingInfo)
        .filter(ProjectReportingInfo.project_id.in_(list(grouped.keys())))
        .all()
    )
    recipient_map = {item.project_id: _parse_recipients(item.daily_reporting_email) for item in reporting_info}

    response: list[ProjectDailyReportPreview] = []
    for project_id, project_data in grouped.items():
        response.append(
            ProjectDailyReportPreview(
                project_id=project_id,
                project_name=project_data["project_name"],
                report_date=report_date,
                recipients=recipient_map.get(project_id, []),
                total_hours=project_data["total_hours"],
                total_logs=len(project_data["logs"]),
                logs=project_data["logs"],
            )
        )

    return response


@router.post("/send", response_model=DailyReportSendResponse)
def send_daily_report(payload: DailyReportRequest, db: Session = Depends(get_db)):
    report_date = payload.report_date or date.today()

    grouped, invalid_members = _fetch_project_report_data(db, report_date, payload.project_ids)
    if not grouped and not invalid_members:
        raise HTTPException(status_code=404, detail="No timelog data found for given date")

    report_project_ids = list(set(list(grouped.keys()) + list(invalid_members.keys())))
    reporting_info = db.query(ProjectReportingInfo).filter(ProjectReportingInfo.project_id.in_(report_project_ids)).all()
    recipient_map = {item.project_id: _parse_recipients(item.daily_reporting_email) for item in reporting_info}

    results: list[DailyReportResult] = []

    for project_id, invalid_data in invalid_members.items():
        results.append(
            DailyReportResult(
                project_id=project_id,
                project_name=invalid_data["project_name"],
                status="failed",
                recipients=recipient_map.get(project_id, []),
                message=(
                    "Employee not belong to given project team member: "
                    + ", ".join(
                        [f"{item['employee_name']} ({item['employee_id']})" for item in invalid_data["employees"]]
                    )
                ),
            )
        )

    for project_id, project_data in grouped.items():
        recipients = recipient_map.get(project_id, [])
        if not recipients:
            results.append(
                DailyReportResult(
                    project_id=project_id,
                    project_name=project_data["project_name"],
                    status="failed",
                    recipients=[],
                    message="daily_reporting_email not configured for project",
                )
            )
            continue

        if payload.dry_run:
            results.append(
                DailyReportResult(
                    project_id=project_id,
                    project_name=project_data["project_name"],
                    status="dry_run",
                    recipients=recipients,
                    message="Dry run enabled. Email not sent.",
                )
            )
            continue

        result = _send_project_report(
            db,
            project_id=project_id,
            project_name=project_data["project_name"],
            report_date=report_date,
            recipients=recipients,
            logs=project_data["logs"],
            total_hours=project_data["total_hours"],
        )
        results.append(result)

    sent_projects = len([item for item in results if item.status == "sent"])
    failed_projects = len([item for item in results if item.status == "failed"])

    return DailyReportSendResponse(
        report_date=report_date,
        total_projects=len(results),
        sent_projects=sent_projects,
        failed_projects=failed_projects,
        results=results,
    )
