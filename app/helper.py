import calendar
import io
import os
import zipfile
from datetime import datetime, timedelta

import inflect
import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta
from sqlalchemy import func, Date, case

from app.db.models import EmployeeLeaves, EmployeeLeavesBalance, EmployeeLeavesType, SalaryHistory, SalaryComponents, \
    Holiday, EmployeeAttendance
from app.service.s3 import S3ClientManager


def get_working_days(year, month):
    start_date = datetime(year, month, 1)
    end_date = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)

    working_days = np.busday_count(start_date, end_date)

    return working_days


def count_days_in_month(month, year):
    first_day_of_month = datetime(year, month, 1)

    # Calculate the last day of the month by moving to the next month's first day and subtracting one day
    last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)

    # Extract the day component to get the total number of days in the month
    days_in_month = last_day_of_month.day

    print(f"days_in_month {days_in_month}")
    return days_in_month

def update_lwp(
        db, employee, pay_per_day, start_date, end_date, employee_lwp_list, total_deduction=0, deduction_breakout=[]
):
    if employee.is_on_probation:
        lwp_days = db.query(func.sum(EmployeeLeavesBalance.balance)).join(
            EmployeeLeavesType, EmployeeLeavesType.id == EmployeeLeavesBalance.leave_type).filter(
            EmployeeLeavesBalance.employees_id == employee.id,
            EmployeeLeavesBalance.is_deleted == False,
            ~EmployeeLeavesType.name.in_(['Casual Leave', 'Sick Leave'])
        ).scalar()
    else:
        lwp_days = db.query(func.sum(EmployeeLeavesBalance.balance)).join(
            EmployeeLeavesType, EmployeeLeavesType.id == EmployeeLeavesBalance.leave_type).filter(
            EmployeeLeavesBalance.employees_id == employee.id,
            EmployeeLeavesBalance.is_deleted == False
        ).scalar()
    if lwp_days is not None and lwp_days < 0:
        lwp_amount = pay_per_day * abs(lwp_days)
        deduction_breakout.append({
            "component": "LWP",
            "amount": lwp_amount
        })
        total_deduction += lwp_amount
        employee_lwp = EmployeeLeavesBalance(
            employees_id=employee.id,
            leave_type=4,
            credit_date=datetime.now(),
            balance=abs(lwp_days),
            comments=f"{calendar.month_name[start_date.month]} leave adjusted"
        )
        employee_lwp_list.append(employee_lwp)
    print(f"deduction_breakout, total_deduction, {deduction_breakout, total_deduction}")
    return deduction_breakout, total_deduction, abs(lwp_days) if lwp_days and lwp_days < 0 else 0, employee_lwp_list


def total_week_off_days(start_date, end_date):
    current_date = start_date
    total_week_off_days = 0
    while current_date <= end_date:
        # Determine the day of the week (Monday is 0, Sunday is 6)
        current_day_of_week = current_date.weekday()

        # Check if the current day is a week-off day (Saturday or Sunday)
        if current_day_of_week in [5, 6]:  # Assuming Saturday and Sunday are week-off days
            total_week_off_days += 1

        # Move to the next day
        current_date += timedelta(days=1)

    return total_week_off_days


def get_total_working_days(employee_leaves, attendance_records, start_date, end_date):
    total_week_off_count = total_week_off_days(start_date, end_date)
    return attendance_records + total_week_off_count + employee_leaves, total_week_off_count


def get_total_working_days_in_months(db, current_date, end_date):
    total_holidays = get_total_holiday_days_in_months(db, current_date, end_date)
    total_working_days = 0
    while current_date <= end_date:
        if current_date.weekday() < 5:  # Monday to Friday are considered working days (0 to 4)
            total_working_days += 1
        current_date += timedelta(days=1)
    for holidays in total_holidays:
        if holidays.date.weekday() < 5:
            total_working_days -= 1
    return total_working_days


def get_employee_total_leaves(db, employee_id, start_date, end_date):
    employee_leaves = (
        db.query(EmployeeLeaves).join(EmployeeLeavesType, EmployeeLeaves.leave_type == EmployeeLeavesType.id)
        .filter(EmployeeLeaves.employees_id == employee_id)
        .filter(EmployeeLeaves.leave_type.in_([1, 2]))
        .filter(
            ((EmployeeLeaves.start_date.cast(Date).between(start_date.date(), end_date.date())) |
             (EmployeeLeaves.end_date.cast(Date).between(start_date.date(), end_date.date())))
        )
        .all()
    )
    total_employee_leave = 0
    for employee_leave in employee_leaves:
        total_employee_leave += employee_leave.total_days

    return total_employee_leave


def get_monthly_or_yearly_component(component, amount, monthly_component, yearly_component, month_difference):
    monthly_component.append({
        "label": component,
        "value": round(amount / month_difference)
    })
    yearly_component.append({
        "label": component,
        "value": amount
    })
    return monthly_component, yearly_component


def get_or_create_employee_payroll(db, salary_data):
    try:
        total_ctc = salary_data.amount
        variable = salary_data.variable
        ctc = total_ctc - variable
        employees_id = salary_data.employees_id
        salary_breakdown = {}
        total_earnings = 0
        total_deduction = 0
        monthly_breakdown = []
        yearly_breakdown = []
        salary_components = db.query(SalaryComponents).all()
        for salary_component in salary_components:
            if salary_component.is_fixed:
                amount = round(ctc * (salary_component.percentage / 100), 2)
                salary_breakdown.update({
                    salary_component.component: amount
                })
                monthly_breakdown, yearly_breakdown = get_monthly_or_yearly_component(
                    salary_component.component, amount, monthly_breakdown, yearly_breakdown)
                total_earnings += amount
            else:
                amount = ctc * (salary_component.percentage / 100)
                salary_breakdown.update({
                    salary_component.name: amount
                })
                monthly_breakdown, yearly_breakdown = get_monthly_or_yearly_component(
                    salary_component.component, amount, monthly_breakdown, yearly_breakdown)
                total_deduction += amount

        salary_breakdown.update({
            "CTC": total_ctc,
            "variable": variable,
            "employees_id": employees_id,
            "salary_start_date": salary_data.start_date,
            "salary_end_date": salary_data.end_date,
            "company_data": salary_data.company_data
        })
        try:
            db_salary = SalaryHistory(**salary_breakdown)
            db.add(db_salary)
            db.commit()
            db.refresh(db_salary)
        except:
            db.rollback()
            return False

        return {
            "db_salary": db_salary,
            "monthly_breakdown": monthly_breakdown,
            "yearly_breakdown": yearly_breakdown,
            "total_earnings": total_earnings,
            "total_deduction": total_deduction
        }
    except Exception as e:
        print(f"Unable to generate the payroll {str(e)}")
        return None


def number_to_words(number):
    p = inflect.engine()
    words = p.number_to_words(number)
    return words


def get_employee_salary_history(db, employee):
    employee_history = []
    salaries_history = db.query(SalaryHistory).filter(
        SalaryHistory.employees_id == employee.id, SalaryHistory.is_deleted == False
    ).order_by(SalaryHistory.id.desc()).all()
    for salary_history in salaries_history:
        data = {
            "id": salary_history.id,
            "company_name": salary_history.company_data,
            "ctc": salary_history.CTC,
            "variable": salary_history.variable,
            "start_date": salary_history.salary_start_date,
            "end_date": salary_history.salary_end_date,
            "is_active_salary": salary_history.is_active_salary,
            'month': salary_history.month_difference,
            'fixed_amount': salary_history.CTC - salary_history.variable
        }
        employee_history.append(data)

    return employee_history


def get_total_holiday_days_in_months(db, start_date, end_date):
    total_holidays = db.query(Holiday).filter(Holiday.date.between(start_date, end_date)).all()
    return total_holidays


def get_week_off_dates_list(start_date, end_date):
    all_dates = pd.date_range(start_date, end_date, freq='D')
    week_off_dates = all_dates[all_dates.weekday.isin([5, 6])]  # 5 is Saturday, 6 is Sunday
    week_off_dates_list = week_off_dates.date.tolist()
    return week_off_dates_list


def get_employee_extra_day_working_day(db, employee_id, start_date, end_date):
    holidays = get_total_holiday_days_in_months(db, start_date, end_date)
    non_working_date_list = [holiday.date for holiday in holidays]
    week_off_date = get_week_off_dates_list(start_date, end_date)
    non_working_date_list = non_working_date_list + week_off_date
    count = (
        db.query(func.sum(case((EmployeeAttendance.is_half_day == True, 0.5), else_=1.0)))
        .filter(func.cast(EmployeeAttendance.attendance_date, Date).in_(non_working_date_list),
                EmployeeAttendance.employees_id == employee_id)
        .scalar()
    )
    return count if count else 0


def check_file_size(file_size, supported_size):
    if not 0 < file_size <= supported_size:
        return False
    return True


def handle_path_and_temp(employee_id, doc_name, doc_extension):
    document_path = "documents/" + employee_id + "/" + doc_name + "." + doc_extension
    temp_filename = f"{employee_id}+{doc_name}+.+{doc_extension}"
    temp_path = "temp/documents/"

    os.makedirs(temp_path, exist_ok=True)
    temp_filepath = os.path.join(temp_path, temp_filename)

    return document_path, temp_filename, temp_path, temp_filepath


def asset_invoice_handle_path_and_temp(doc_name, doc_extension):
    d = datetime.now()
    s = d.strftime('%Y%m%d_%H.%M.%S')

    document_path = f'assets/{s}_{doc_name}.{doc_extension}'
    temp_filename = f"{s}_{doc_name}.{doc_extension}"
    temp_path = "temp/assets/"

    os.makedirs(temp_path, exist_ok=True)
    temp_filepath = os.path.join(temp_path, temp_filename)

    return [document_path, temp_filename, temp_path, temp_filepath]


def check_id_exists(id, array_of_dicts):
    return any(key.id == id for key in array_of_dicts)


def get_object(id_to_check, array_of_dicts):
    for key in array_of_dicts:
        if key.id == id_to_check:
            return key.__dict__

def get_zip(keys):
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        for key in keys:
            file_data = S3ClientManager().download_object(object_key=key)
            zf.writestr(key.split('/')[-1], file_data)
    zip_buffer.seek(0)
    return zip_buffer

def get_month_difference(date1, date2):
    difference = relativedelta(date2, date1)
    months = difference.years * 12 + difference.months
    return months


def check_attendance_half_day(checkout, check_in, current_date):
    if check_in.date() == current_date:
        return 1
    if checkout and check_in:
        work_duration_timedelta = (checkout - check_in)
        output_map = {
            lambda x: x.total_seconds() < 4.5 * 3600: 0,
            lambda x: x.total_seconds() < 7.5 * 3600: 0.5,
        }
        status = next((status for condition, status in output_map.items() if condition(work_duration_timedelta)), 1)
        return status
    return 0
