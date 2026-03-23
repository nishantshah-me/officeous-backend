import datetime
import os
from datetime import date, datetime, timedelta

import pandas as pd
from fastapi import APIRouter
from requests import Session
from sqlalchemy import case, and_, cast, Date, func, exists, String, extract, insert, or_
from sqlalchemy.exc import IntegrityError

from app.api.employee.endpoints import generate_monthly_attendance_logic
from app.api.employee.schemas import MonthlyAttendanceRequest
from app.db.models import (Employee, EmployeeAttendance, EmployeeLeavesType, EmployeeLeavesBalance,
                           EmployeeLeaves, Holiday, Department, EmployeeWorkModeEnum, WorkflowApprovalStatusEnum, WorkflowApprovals, WorkflowInstance, WorkflowStepStatusEnum, WorkflowSteps)
from app.dependencies import get_db
from app.service.email_service import EmailSender

router = APIRouter()


def insert_leave_employee_balance(db):
    today = date.today()
    month = today.month
    employee_list = db.query(Employee).filter(Employee.is_active == True).all()
    employee_leave_balance_list = []
    leave_types = db.query(EmployeeLeavesType).filter(
        or_(
            EmployeeLeavesType.is_active == True,
            EmployeeLeavesType.is_active.is_(None)
        )
    ).all()

    for leave in leave_types:
        if leave.company_id is None:
            if leave.name != "Casual Leave":
                continue

            if not (today.day == 2 and month in [1, 6]):
                continue

            credit_value = 9  
        else:
            if not leave.allocation_type:
                continue

            should_run = False

            if leave.allocation_type == "monthly":
                should_run = True

            elif leave.allocation_type == "quarterly" and month in [1, 4, 7, 10]:
                should_run = True

            elif leave.allocation_type == "semi_annual" and month in [1, 7]:
                should_run = True

            elif leave.allocation_type == "yearly" and month == 1:
                should_run = True

            if not should_run:
                continue

            credit_value = leave.allocation_value
    
        for employee in employee_list:
            employee_leave_data = EmployeeLeavesBalance(
                employees_id=employee.id,
                leave_type=leave.id,
                balance=credit_value,
                credit_date=datetime.now(),
                commemts="Leave credit"
            )
            employee_leave_balance_list.append(employee_leave_data)
    try:
        db.bulk_save_objects(employee_leave_balance_list)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        print("Unable to insert the employee leave credit balance.", e)


def update_employee_lwp_attendance(db):
    employee_leave_balance_list = []
    attendance_date = datetime.now().date() + timedelta(days=-1)
    holidays = db.query(Holiday.date).all()
    holiday_list = [holiday.date for holiday in holidays]
    if attendance_date.weekday() in [5, 6] or attendance_date in holiday_list:
        return
    employee_list = (db.query(
        Employee.id,
        func.coalesce(EmployeeAttendance.attendance_date, attendance_date).label('attendance_date'),
        case((EmployeeAttendance.attendance_date != None, 'Present'),
             else_=case((exists().where(and_(
                 EmployeeLeaves.employees_id == Employee.id,
                 func.cast(EmployeeLeaves.start_date, Date) <= attendance_date,
                 func.cast(EmployeeLeaves.end_date, Date) >= attendance_date
             )), 'Leave'), else_="Absent")).label('status'))
                     .outerjoin(EmployeeAttendance,
                                and_(Employee.id == EmployeeAttendance.employees_id,
                                     func.cast(EmployeeAttendance.attendance_date, Date) == attendance_date))
                     .filter(Employee.is_active == True, Employee.work_mode != EmployeeWorkModeEnum.CHECK_IN_NOT_REQUIRED)
                     .all()
                     )
    leave_objects = db.query(EmployeeLeavesType.id).filter(EmployeeLeavesType.name == 'LWP').first()
    leave_id = leave_objects.id
    for employee in employee_list:
        if employee.status.upper() == 'ABSENT':
            employee_leave_data = EmployeeLeavesBalance(
                employees_id=employee.id,
                leave_type=leave_id,
                balance=-1,
                credit_date=attendance_date,
                comments="LWP"
            )
        elif employee.status.upper() == 'LEAVE':
            employee_leave_data = EmployeeLeavesBalance(
                employees_id=employee.id,
                leave_type=2,
                balance=-1,
                credit_date=employee.attendance_date,
                comments="On Leave"
            )
        employee_leave_balance_list.append(employee_leave_data)
    try:
        db.bulk_save_objects(employee_leave_balance_list)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        print("Unable to insert the employee leave credit balance.")


def send_notification_for_attendance_to_hr(employee_list, current_date):
    employee_table_list = pd.DataFrame(employee_list)
    employee_table_list = employee_table_list.iloc[:, -7:]
    employee_data_html_table = employee_table_list.to_html(index=False)
    html_path = os.path.abspath("app/template/employee_list.html")
    receiver_email = ["diksha.poojary@hexafoldtech.com", "prerna@hexafoldtech.com"]
    employee_data_html_table = {
        "html_table": employee_data_html_table,
        "current_date": current_date
    }
    email_service = EmailSender()
    msg = email_service.create_message_container(
        receiver_email, f"Daily Attendance sheet {current_date}", html_path, employee_data_html_table)
    email_service.send_email(msg)


def send_notification_absent_to_employee(employee_list, current_date):
    absent_html_path = os.path.abspath("app/template/absent_email.html")
    for employee in employee_list:
        if employee.status == 'Absent':
            attendance_data = {
                "date": current_date,
                "employee_name": employee.Name
            }
            email_service = EmailSender()
            msg = email_service.create_message_container(
                [employee.email], f"Attendance Update - {current_date}", absent_html_path, attendance_data
            )
            email_service.send_email(msg)


def send_notification_to_employee(db):
    today_date = datetime.now().date()
    holiday = db.query(Holiday).filter(Holiday.date == today_date).first()
    if holiday or today_date.weekday() in [5, 6]:
        return
    employee_list = (db.query(
        Employee.email,
        (Employee.first_name + " " + Employee.last_name).label("Name"),
        Employee.job_title.label("Job_title"),
        cast(Department.department, String).label("Department"),
        func.coalesce(EmployeeAttendance.attendance_date, datetime.today().date()).label('Attendance_date'),
        EmployeeAttendance.check_in.label("Check_In"),
        EmployeeAttendance.check_out.label("Check_Out"),
        case((EmployeeAttendance.attendance_date != None, 'Present'),
             else_=case((exists().where(and_(
                 EmployeeLeaves.employees_id == Employee.id,
                 func.cast(EmployeeLeaves.start_date, Date) <= datetime.now().date(),
                 func.cast(EmployeeLeaves.end_date, Date) >= datetime.now().date()
             )), 'Leave'), else_="Absent")).label('status'))
                     .outerjoin(Department, Department.id == Employee.department_id)
                     .outerjoin(EmployeeAttendance,
                                and_(Employee.id == EmployeeAttendance.employees_id,
                                     func.cast(EmployeeAttendance.attendance_date, Date) == datetime.now().date()))
                     .filter(Employee.is_active == True)
                     .all()
                     )
    current_date = today_date.strftime("%d-%m-%Y")
    send_notification_for_attendance_to_hr(employee_list, current_date)
    send_notification_absent_to_employee(employee_list, current_date)


async def generate_monthly_attendance(db):
    db: Session = next(get_db())  
    try:
        today = datetime.now()

        employees = db.query(Employee).all()
        employee_ids = [str(emp.id) for emp in employees]

        request = MonthlyAttendanceRequest(
            year=today.year,
            month=today.month,
            employee_ids=employee_ids,
        )
        print("Monthly attendance async cron scheduled successfully.")
        await generate_monthly_attendance_logic(request, db)

    finally:
        db.close()
        

def adjust_previous_year_positive_leaves():
    db = next(get_db())
    try:
        current_year = date.today().year

        # Step 1: Calculate positive balances before current year
        subquery = (
            db.query(
                EmployeeLeavesBalance.employees_id.label("employee_id"),
                EmployeeLeavesBalance.leave_type.label("leave_type"),
                func.sum(EmployeeLeavesBalance.balance).label("total_balance"),
            )
            .join(Employee, Employee.id == EmployeeLeavesBalance.employees_id)
            .filter(
                Employee.is_active.is_(True),
                extract("year", EmployeeLeavesBalance.credit_date) < current_year,
            )
            .group_by(
                EmployeeLeavesBalance.employees_id,
                EmployeeLeavesBalance.leave_type,
            )
            .having(func.sum(EmployeeLeavesBalance.balance) > 0)
            .subquery()
        )

        # Step 2: Insert negative adjustment entries
        insert_stmt = insert(EmployeeLeavesBalance).from_select(
            [
                "employees_id",
                "leave_type",
                "balance",
                "credit_date",
                "comments",
            ],
            db.query(
                subquery.c.employee_id,
                subquery.c.leave_type,
                -subquery.c.total_balance,  # NEGATIVE adjustment
                func.current_date(),
                func.cast("Previous year leave adjustment", String),
            ),
        )

        db.execute(insert_stmt)
        db.commit()

        print("Previous year positive leave balances adjusted successfully")

    except Exception as e:
        db.rollback()
        print("Error adjusting previous year leaves:", e)

    finally:
        db.close()
        

def process_expired_workflow_steps(db):
    expired_steps = db.query(WorkflowApprovals, WorkflowSteps).join(
        WorkflowSteps, WorkflowApprovals.workflow_steps == WorkflowSteps.id
    ).filter(
        WorkflowApprovals.workflow_step_status == WorkflowStepStatusEnum.PENDING.value,
        WorkflowApprovals.approval_status == WorkflowApprovalStatusEnum.ACTIVE.value,
        WorkflowApprovals.due_date < datetime.utcnow()
    ).all()
    
    for approval,step in expired_steps:
        approval.workflow_step_status = WorkflowStepStatusEnum.SKIPPED.value
        
        next_step = db.query(WorkflowApprovals, WorkflowSteps).join(
            WorkflowApprovals, WorkflowSteps.id == WorkflowApprovals.workflow_steps
        ).filter(
            WorkflowApprovals.workflow_instance_id == approval.workflow_instance_id,
            WorkflowApprovals.workflow_step_status == WorkflowStepStatusEnum.PENDING.value,
            WorkflowApprovals.approval_status == WorkflowApprovalStatusEnum.INACTIVE.value,         
        ).first()
        if next_step:
            next_approval, next_step_obj = next_step
            next_approval.approval_status = WorkflowApprovalStatusEnum.ACTIVE.value
            if next_step_obj.sla_days:
                next_approval.due_date = datetime.utcnow() + timedelta(days=next_step_obj.sla_days)
    db.commit()
        
        