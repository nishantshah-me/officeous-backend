from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Response,status
from sqlalchemy import Date, func, and_, cast, desc, text, case
from sqlalchemy.orm import Session

from app.api.employee.endpoints import get_current_user
from app.db.models import Holiday, Employee, EmployeeAttendance, EmployeeLeaves, EmployeeDocuments, \
    EmployeeLeavesBalance, EmployeeLeavesType
from app.dependencies import get_db
from app.service.s3 import S3ClientManager
from .utils import modifying_all_data

router = APIRouter()


# ------------------------------------------------------------------------------------------------------------------------
# following is the code for getting upcoming Holidays, Birthdays of current month and 
# getting daily employee presents and absents 

@router.get('/')
def get_dashboard_data(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    current_month = datetime.now().month
    current_date = datetime.now().date()
    current_year = datetime.now().year

    start_of_week = current_date - timedelta(days=current_date.weekday())
    end_of_week = start_of_week + timedelta(days=6)

    start_of_month = current_date.replace(day=1)
    start_of_last_month = (start_of_month - timedelta(days=1)).replace(day=1)

    holiday_list = db.query(Holiday).filter(func.extract('month', Holiday.date) == current_month).all()

    today_birthday_list = db.query(Employee).filter(
        func.extract('month', Employee.dob) == current_month,
        func.extract('day', Employee.dob) == current_date.day,
        Employee.is_active == True,
    ).all()

    week_birthday_list = db.query(Employee).filter(
        func.extract('month', Employee.dob) == current_month,
        func.extract('day', Employee.dob) >= start_of_week.day,
        func.extract('day', Employee.dob) <= end_of_week.day,
        func.extract('day', Employee.dob) > current_date.day,
        Employee.is_active == True,
    ).all()

    month_birthday_list = db.query(Employee).filter(
        func.extract('month', Employee.dob) == current_month,
        func.extract('day', Employee.dob) > current_date.day,
        Employee.is_active == True,
    ).all()

    today_work_anniversary_list = db.query(Employee).filter(
        func.extract('month', Employee.doj) == current_month,
        func.extract('day', Employee.doj) == current_date.day,
        Employee.is_active == True,
        func.extract('year', Employee.doj) + 1 == current_year
    ).all()

    week_work_anniversary_list = db.query(Employee).filter(
        func.extract('month', Employee.doj) == current_month,
        func.extract('day', Employee.doj) > current_date.day,
        func.extract('day', Employee.doj) <= end_of_week.day,
        func.extract('year', Employee.doj) < current_year,
        Employee.is_active == True
    ).all()

    month_work_anniversary_list = db.query(Employee).filter(
        func.extract('month', Employee.doj) == current_month,
        func.extract('year', Employee.doj) < current_year,
        Employee.doj + text("interval '1 year'") > current_date,
        Employee.is_active == True
    ).all()

    new_joiners_list = db.query(Employee).filter(
        and_(
            Employee.doj >= start_of_last_month,
            Employee.doj <= current_date,
            Employee.is_active == True,
            Employee.doj + text("interval '1 month'") >= current_date
        )
    ).all()

    today_leaves_list = db.query(
        Employee.first_name.label('first_name'),
        Employee.last_name.label('last_name'),
        EmployeeLeaves.start_date.label('start_date'),
        EmployeeLeaves.end_date.label('end_date'),
    ).join(Employee, EmployeeLeaves.employees_id == Employee.id).filter(
        and_(
            func.cast(EmployeeLeaves.start_date, Date) <= current_date,
            func.cast(EmployeeLeaves.end_date, Date) >= current_date,
            EmployeeLeaves.is_deleted == False
        )
    ).all()

    week_leaves_list = db.query(
        Employee.first_name.label('fisrt_name'),
        Employee.last_name.label('last_name'),
        EmployeeLeaves.start_date.label('start_date'),
        EmployeeLeaves.end_date.label('end_date'),

    ).join(Employee, EmployeeLeaves.employees_id == Employee.id).filter(
        and_(
            func.cast(EmployeeLeaves.start_date, Date) >= start_of_week,
            func.cast(EmployeeLeaves.start_date, Date) <= end_of_week,
            func.cast(EmployeeLeaves.end_date, Date) > current_date,
            func.cast(EmployeeLeaves.start_date, Date) > current_date,
            EmployeeLeaves.is_deleted == False
        )
    ).order_by(EmployeeLeaves.start_date.asc()).all()

    month_leaves_list = db.query(
        Employee.first_name.label('fisrt_name'),
        Employee.last_name.label('last_name'),
        EmployeeLeaves.start_date.label('start_date'),
        EmployeeLeaves.end_date.label('end_date'),
    ).join(Employee, EmployeeLeaves.employees_id == Employee.id).filter(
        and_(
            func.extract('month', EmployeeLeaves.start_date) == current_month,
            func.extract('year', EmployeeLeaves.start_date) == current_year,
            func.cast(EmployeeLeaves.end_date, Date) > current_date,
            func.cast(EmployeeLeaves.start_date, Date) > current_date,
            EmployeeLeaves.is_deleted == False
        )
    ).order_by(EmployeeLeaves.start_date.asc()).all()

    Employee_list = db.query(Employee).filter(Employee.is_active == True).all()
    Employee_present_list = db.query(EmployeeAttendance).filter(
        func.cast(EmployeeAttendance.attendance_date, Date) == current_date).all()
    Employee_leaves_list = db.query(EmployeeLeaves).filter(
        and_(
            func.cast(EmployeeLeaves.start_date, Date) <= current_date,
            func.cast(EmployeeLeaves.end_date, Date) >= current_date
        )
    ).all()

    team_attendance = []
    all_attendance = []
    for key in Employee_list:
        attendance = db.query(EmployeeAttendance).filter(
            EmployeeAttendance.employees_id == key.id,
            cast(EmployeeAttendance.check_in, Date) == current_date
        ).first()
        status = "present" if attendance else "absent"
        query_for_profile_picture = db.query(EmployeeDocuments).filter(
            EmployeeDocuments.document_type == 'profile_picture',
            EmployeeDocuments.employee_id == key.id,
        ).order_by(desc(EmployeeDocuments.created_at)).first()
        profile_picture = None
        if query_for_profile_picture:
            profile_picture = S3ClientManager().fetch_presigned_url(query_for_profile_picture.document_key)
        all_attendance.append({
            "first_name": key.first_name,
            "last_name": key.last_name,
            "status": status,
            "profile_picture": profile_picture
        })
    current_employee_details = db.query(Employee).filter(Employee.id == current_user[0].id).first()
    reporting_employees = db.query(Employee).filter(Employee.reporting_manager_id == current_user[0].id,
                                                    Employee.is_active == True).all()
    if reporting_employees:
        teammates = reporting_employees
    else:
        if current_employee_details and current_employee_details.reporting_manager_id:
            teammates = db.query(Employee).filter(
                Employee.reporting_manager_id == current_user[0].reporting_manager_id,
                Employee.is_active == True
            ).all()
        else:
            teammates = []
    for key in teammates:
        attendance = db.query(EmployeeAttendance).filter(
            EmployeeAttendance.employees_id == key.id,
            cast(EmployeeAttendance.check_in, Date) == current_date
        ).first()
        status = "present" if attendance else "absent"
        query_for_profile_picture = db.query(EmployeeDocuments).filter(
            EmployeeDocuments.document_type == 'profile_picture',
            EmployeeDocuments.employee_id == key.id,
        ).order_by(desc(EmployeeDocuments.created_at)).first()
        profile_picture = None
        if query_for_profile_picture:
            profile_picture = S3ClientManager().fetch_presigned_url(query_for_profile_picture.document_key)
        team_attendance.append({
            "first_name": key.first_name,
            "last_name": key.last_name,
            "status": status,
            "profile_picture": profile_picture
        })

    leave_balance = (
        db.query(EmployeeLeavesType.name, func.sum(EmployeeLeavesBalance.balance).label('total_balance'))
        .join(EmployeeLeavesBalance, EmployeeLeavesType.id == EmployeeLeavesBalance.leave_type)
        .filter(EmployeeLeavesBalance.employees_id == current_user[0].id, EmployeeLeavesBalance.is_deleted == False)
        .group_by(EmployeeLeavesType.name)
        .all()
    )
    casual_leave_balance = 0
    sick_leave_balance = 0
    lwp_count = 0

    for leave in leave_balance:
        if leave.name == 'Casual Leave':
            casual_leave_balance = leave.total_balance
        elif leave.name == 'Sick Leave':
            sick_leave_balance = leave.total_balance
        elif leave.name == 'LWP':
            lwp_count = leave.total_balance

    if current_user[0].is_on_probation:
        total_leaves = casual_leave_balance + sick_leave_balance
    else:
        total_leaves = casual_leave_balance + sick_leave_balance + lwp_count
        casual_leave_balance = casual_leave_balance + lwp_count

    employee_leave_balance = [
        {'Casual Leave': casual_leave_balance if casual_leave_balance >= 0 else 0},
        {'Sick Leave': sick_leave_balance if sick_leave_balance >= 0 else 0},
        {'Total Balance': total_leaves if total_leaves >= 0 else 0},
        {'sick_leave_percent': round(sick_leave_balance / total_leaves * 100,
                                     2) if total_leaves > 0 and sick_leave_balance > 0 else 0}
    ]

    current_employee_attendance = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == current_user[0].id,
        cast(EmployeeAttendance.check_in, Date) == current_date
    ).first()

    seven_days_back = current_date - timedelta(days=7)
    past_week_attendance = db.query(EmployeeAttendance).filter(EmployeeAttendance.employees_id == current_user[0].id,
                                                               EmployeeAttendance.check_in >= seven_days_back,
                                                               EmployeeAttendance.check_in <= current_date).all()

    total_present_days = (
                             db.query(func.sum(case((EmployeeAttendance.is_half_day == True, 0.5), else_=1.0)))
                             .filter(
                                 EmployeeAttendance.attendance_date.cast(Date).between(start_of_month, current_date))
                             .filter(EmployeeAttendance.employees_id == current_user[0].id)
                             .scalar()
                         ) or 0

    return modifying_all_data(holiday_list, today_birthday_list, week_birthday_list, month_birthday_list,
                              today_work_anniversary_list, week_work_anniversary_list, month_work_anniversary_list,
                              new_joiners_list, today_leaves_list, week_leaves_list, month_leaves_list, Employee_list,
                              Employee_leaves_list, Employee_present_list, all_attendance, team_attendance,
                              employee_leave_balance, current_employee_attendance, past_week_attendance,
                              total_present_days)


# ------------------------------------------------------------------------------------------------------------------------


@router.get('/dashboard-alert')
def get_dashboard_alert(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    #Checkout Forgot warning
    today = datetime.today().date()
    record = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == current_user[0].id,
        EmployeeAttendance.attendance_date < today,
        EmployeeAttendance.check_in.isnot(None),
        EmployeeAttendance.check_out.is_(None)
    ).first()
    if record:
        return {
            "message": f"You forgot to checkout on {record.attendance_date.strftime('%d-%m-%Y')}"
        }

    return Response(status_code=status.HTTP_204_NO_CONTENT)
