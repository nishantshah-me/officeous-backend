import secrets
import string
from datetime import datetime
from datetime import timedelta

import pandas as pd
from sqlalchemy import func, Date, or_, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.api.employee.schemas import EmployeePersonalDetailSchema, EmployeeDocumentSchema, \
    EmployeeProfessionalDetailSchema, EmployeePayrollDetailSchema
from app.db.models import Employee, Department, SalaryHistory, EmployeeBankDetail, \
    EmployeeDocuments, Company, EmployeeAttendance, Holiday, EmployeeLeaves, EmployeeLeavesType, Address, \
    EmployeeRoles, Roles, EmployeeLeavesBalance, DepartmentTypeEnum, EmployeeCheckInType, WFHCheckInLog, CompanyRule
from app.service.s3 import S3ClientManager
from math import radians, cos, sin, asin, sqrt
import calendar
from app.service.email_service import EmailSender
import os


class EmployeeActionConstants:
    PERSONAL_DETAIL = "PERSONAL_DETAIL"
    PROFESSIONAL_DETAIL = "PROFESSIONAL_DETAIL"
    EDUCATION_DETAIL = "EDUCATION_DETAIL"
    PAYROLL_DETAIL = "PAYROLL_DETAIL"
    BANK_DETAIL = "BANK_DETAIL"
    DOCUMENTS = "DOCUMENTS"


def get_employee_personal_detail(db, employee_id):
    EmployeeDocumentsAlias = aliased(EmployeeDocuments, name="employee_documents_alias")
    user_data = db.query(
        Employee.first_name, Employee.middle_name, Employee.last_name, Employee.dob, Employee.gender,
        Employee.blood_group, Employee.email,
        Employee.personal_email, Employee.mobile_no, Employee.emergency_no, Employee.marital_Status, Employee.PAN,
        Employee.UAN, EmployeeDocumentsAlias.document_key
    ).outerjoin(EmployeeDocumentsAlias,
                and_(
                    Employee.id == EmployeeDocumentsAlias.employee_id,
                    EmployeeDocumentsAlias.created_at
                    == db.query(func.max(EmployeeDocuments.created_at)).filter(
                        EmployeeDocuments.employee_id == Employee.id
                    ).filter(EmployeeDocuments.employee_id == Employee.id,
                             EmployeeDocuments.document_type == 'profile_picture',
                             EmployeeDocuments.is_deleted == False),
                    EmployeeDocumentsAlias.document_type == "profile_picture",
                    EmployeeDocumentsAlias.is_deleted == False,
                ),
                ).filter(Employee.id == employee_id).first()
    if not user_data:
        return None

    employee_addresses = db.query(Address).filter(Address.employee_id == employee_id).all()
    current_address, permanent_address = None, None
    for address in employee_addresses:
        if address.address_type.value.upper() == 'CURRENT':
            current_address = {"home": address.home, "area": address.area, "street": address.street,
                               "landmark": address.landmark, "city": address.city, "state": address.state,
                               "country": address.country, "pin_code": address.pin_code,
                               "address_type": address.address_type.value
                               }
        elif address.address_type.value.upper() == 'PERMANENT':
            permanent_address = {"home": address.home, "area": address.area, "street": address.street,
                                 "landmark": address.landmark, "city": address.city, "state": address.state,
                                 "country": address.country, "pin_code": address.pin_code,
                                 "address_type": address.address_type.value
                                 }
    profile_picture = None
    if user_data.document_key:
        profile_picture = S3ClientManager().fetch_presigned_url(user_data.document_key)
    employee_personal_detail = EmployeePersonalDetailSchema(
        firstname=user_data.first_name,
        middlename=user_data.middle_name,
        lastname=user_data.last_name,
        gender=user_data.gender,
        dob=user_data.dob,
        blood_group=user_data.blood_group,
        marital_status=user_data.marital_Status,
        official_email=user_data.email,
        personal_email=user_data.personal_email,
        mobile_number=user_data.mobile_no,
        alternate_mobile_number=user_data.emergency_no,
        permanent_address=permanent_address,
        current_address=current_address,
        PAN=user_data.PAN,
        UAN=user_data.UAN,
        profile_picture=profile_picture
    )
    return employee_personal_detail


def get_employee_professional_detail(db, employee_id):
    user_data = (
        db.query(
            Employee.employee_id, Employee.doj, Employee.is_active, Employee.employment_type,
            Employee.job_title, Department.department, Employee.reporting_manager_id, Employee.is_on_probation,
            Employee.UAN, Employee.dol,
            Employee.company, Roles.name.label("role"), Employee.work_mode, Employee.allowed_wfh_day
        ).outerjoin(Department, Employee.department_id == Department.id)
        .outerjoin(EmployeeRoles, EmployeeRoles.employee_id == employee_id)
        .outerjoin(Roles, Roles.id == EmployeeRoles.role_id)
        .filter(Employee.id == employee_id).first()
    )
    if not user_data:
        return None
    if user_data.reporting_manager_id:
        reporting_manager_name = db.query(Employee).filter(
            Employee.id == user_data.reporting_manager_id
        ).first()
        reporting_manager_name = reporting_manager_name.first_name + " " + reporting_manager_name.last_name
    else:
        reporting_manager_name = None
    if user_data.company:
        company_obj = db.query(Company).filter(Company.id == user_data.company).first()
        company_name = company_obj.name
    else:
        company_name = None
    employee_professional_detail = EmployeeProfessionalDetailSchema(
        employee_id=user_data.employee_id,
        date_of_joining=user_data.doj,
        probation=user_data.is_on_probation,
        UAN=user_data.UAN,
        employment_type=user_data.employment_type,
        status=user_data.is_active,
        designation=user_data.job_title,
        department=user_data.department,
        role=user_data.role,
        reporting_manager=reporting_manager_name,
        company_name=company_name,
        work_mode=user_data.work_mode,
        allowed_wfh_day=user_data.allowed_wfh_day,
        dol=user_data.dol
    )
    return employee_professional_detail


def get_employee_payroll_detail(db, employee_id):
    employee_payroll_detail = None
    user_data = db.query(
        SalaryHistory.base, SalaryHistory.HRA, SalaryHistory.leave_travel_allowance,
        SalaryHistory.conveyance, SalaryHistory.bonus, SalaryHistory.variable, SalaryHistory.pf,
        SalaryHistory.education
    ).filter(SalaryHistory.employees_id == employee_id).first()
    if user_data:
        employee_payroll_detail = EmployeePayrollDetailSchema(
            basic_salary=user_data.base,
            hra=user_data.HRA,
            travel_allowance=user_data.leave_travel_allowance,
            housing_allowance=user_data.conveyance,
            special_allowance=user_data.bonus,
            pf=user_data.pf,
            professional_tax="",
            other=user_data.variable,
        )
    return employee_payroll_detail


def get_employee_bank_detail(db, employee_id):
    employee_bank_detail = None
    user_data = db.query(
        EmployeeBankDetail.bank_name, EmployeeBankDetail.number,
        EmployeeBankDetail.ifsc_code, EmployeeBankDetail.branch_name
    ).filter(EmployeeBankDetail.employee_id == employee_id).first()
    if user_data:
        employee_bank_detail = {
            "account_number": user_data.number,
            "ifsc_code": user_data.ifsc_code,
            "bank_name": user_data.bank_name,
            "branch_name": user_data.branch_name
        }
    return employee_bank_detail


def get_employee_document_list(db, employee_id):
    documents = db.query(
        EmployeeDocuments.document_type, EmployeeDocuments.document_name,
        EmployeeDocuments.document_url
    ).filter(EmployeeDocuments.employee_id == employee_id).all()
    employee_document_lists = []
    for document in documents:
        document_data = EmployeeDocumentSchema(
            document_name=document.document_name,
            document_url=document.document_url
        )
        employee_document_lists.append(document_data)

    return employee_document_lists


def resolve_employee_db_id(db, employee_identifier):
    employee_obj = db.query(Employee.id).filter(
        or_(Employee.id == employee_identifier, Employee.employee_id == employee_identifier)
    ).first()
    return employee_obj.id if employee_obj else None


def get_employee_details_with_action(db, employee_id, action):
    employee_id = resolve_employee_db_id(db, employee_id)
    if not employee_id:
        return None

    employee_detail = None
    if action.upper() == EmployeeActionConstants.PERSONAL_DETAIL:
        employee_detail = get_employee_personal_detail(db, employee_id)
    elif action.upper() == EmployeeActionConstants.PROFESSIONAL_DETAIL:
        employee_detail = get_employee_professional_detail(db, employee_id)
    elif action.upper() == EmployeeActionConstants.EDUCATION_DETAIL:
        employee_detail = None
    elif action.upper() == EmployeeActionConstants.PAYROLL_DETAIL:
        employee_detail = get_employee_payroll_detail(db, employee_id)
    elif action.upper() == EmployeeActionConstants.BANK_DETAIL:
        employee_detail = get_employee_bank_detail(db, employee_id)
    elif action.upper() == EmployeeActionConstants.DOCUMENTS:
        employee_detail = get_employee_document_list(db, employee_id)

    return employee_detail


def check_user_exists(db, data):
    is_email_exists = db.query(Employee).filter(Employee.email == data.email).first() if data.email else None
    if is_email_exists:
        return "Email already exists."
    is_mobile_no_exists = db.query(Employee).filter(Employee.mobile_no == data.mobile_no).first() \
        if data.mobile_no else None
    if is_mobile_no_exists:
        return "Mobile_number already exists."
    is_employee_id_exists = db.query(Employee).filter(Employee.employee_id == data.employee_id).first() \
        if data.employee_id else None
    if is_employee_id_exists:
        return "Employee_id already exists."
    is_personal_email_exists = db.query(Employee).filter(Employee.personal_email == data.personal_email).first() \
        if data.email else None
    if is_personal_email_exists:
        return "personal_email already exists."
    is_username_exists = db.query(Employee).filter(Employee.username == data.username).first() if data.email else None
    if is_username_exists:
        return "Username already exists."

    return None


def get_company_department_id(db, company_name: str):
    company_id = db.query(Company).filter(Company.name == company_name).first() or None
    return company_id.id


def get_reporting_manager_id(db, employee_id: str):
    reporting_manager_id = db.query(Employee.id).filter(Employee.id == employee_id).first()
    return reporting_manager_id.id


def get_week_off_dates_list(start_date, end_date, weekdays=None):
    all_dates = pd.date_range(start_date, end_date, freq='D')
    # Filter for weekoff dates (e.g., Saturday and Sunday)
    if weekdays:
        week_off_dates = all_dates[all_dates.weekday.isin(weekdays)]  # 5 is Saturday, 6 is Sunday
    else:
        week_off_dates = all_dates[all_dates.weekday.isin([5, 6])] 
    week_off_dates_list = week_off_dates.date.tolist()
    return week_off_dates_list


def get_employee_attendance_data(db, employee_list, start_date, end_date, employee_id, master=False):
    CreatedBy = aliased(Employee)
    UpdatedBy = aliased(Employee)
    attendance_data = db.query(EmployeeAttendance, Employee, CreatedBy, UpdatedBy). \
        join(Employee, EmployeeAttendance.employees_id == Employee.id). \
        outerjoin(CreatedBy, EmployeeAttendance.created_by == CreatedBy.id).\
        outerjoin(UpdatedBy, EmployeeAttendance.updated_by == UpdatedBy.id).\
        filter(func.cast(EmployeeAttendance.attendance_date, Date).between(start_date.date(), end_date.date()),
               EmployeeAttendance.employees_id == employee_id
               ).all()
    for item, employee, creator, updater in attendance_data:
        checkout = item.check_out if item.check_out else None
        work_duration = "-"
        status = "-"
        if checkout:
            work_duration_timedelta = ((checkout - item.check_in))
            try:
                work_duration_datetime = datetime(1, 1, 1) + work_duration_timedelta
                work_duration = work_duration_datetime.strftime("%H:%M")
            except:
                total_seconds = work_duration_timedelta.total_seconds()
                hours = int(total_seconds // 3600)
                minutes = int((total_seconds % 3600) // 60)
                work_duration = f"{hours:02}:{minutes:02}"
            output_map = {
                lambda x: x.total_seconds() < 4.5 * 3600: "Absent",
                lambda x: x.total_seconds() < 7.5 * 3600: "Half-day",
            }
            status = next((status for condition, status in output_map.items() if condition(work_duration_timedelta)),
                          "Full day")

        if item.is_half_day:
            employee_leave = db.query(EmployeeLeaves).filter(
                EmployeeLeaves.employees_id == item.employees_id,
                func.cast(EmployeeLeaves.start_date, Date) == item.attendance_date.date()
            ).first()
            if employee_leave and employee_leave.is_first_half_leave:
                status = "First Half Leave"
            elif employee_leave and employee_leave.is_second_half_leave:
                status = "Second Half Leave"
        check_in_type = "-"
        if item.check_in_type:
            check_in_type = "WFH" if item.check_in_type == EmployeeCheckInType.WFH_CHECK_IN else item.check_in_type

        record = {
            'date': item.attendance_date.date(),
            'status': status,
            'inTime': item.check_in,
            'outTime': item.check_out,
            'workDuration': work_duration,
            "check_in_type": check_in_type,
            "created_by": item.created_by,
            "created_by_name": (
                creator.first_name + " " + creator.last_name
                if creator else None
            ),
            "created_by_profile_pic": (
                creator.profile_pic if creator else None
            ),

            "updated_by": item.updated_by,
            "updated_by_name": (
                updater.first_name + " " + updater.last_name
                if updater else None
            ),
            "updated_by_profile_pic": (
                updater.profile_pic if updater else None
            ),
        }
        if master:
            record['empName'] = employee.first_name + " " + employee.last_name
        employee_list.append(record)

    return employee_list


def get_holiday_details_list(db, employee_list, start_date, end_date, master=False):
    holiday_date_lists = db.query(Holiday).filter(Holiday.date.between(start_date.date(), end_date.date())).all()
    week_off_dates_list = get_week_off_dates_list(start_date, end_date)
    employee_attendance_date = [employee.get("date") for employee in employee_list]
    for holiday in holiday_date_lists:
        if holiday.date not in week_off_dates_list and holiday.date not in employee_attendance_date:
            record = {
                'date': holiday.date,
                'status': 'holiday',
                'holiday_name': holiday.name,
                'inTime': '-',
                'outTime': '-',
                'workDuration': '-',
                'check_in_type': '-',
                "created_by": None,
                "created_by_name": None,
                "created_by_profile_pic": None,
                "updated_by": None,
                "updated_by_name": None,
                "updated_by_profile_pic": None,
            }
            if master:
                record['empName'] = employee_list[0]['empName']
            employee_list.append(record)

    return employee_list


def get_employee_leave_list(db, employee_list, start_date, end_date, employee_id, master=False):
    leave_types = ['Sick Leave', 'Casual Leave']
    week_off_dates_list = get_week_off_dates_list(start_date, end_date)
    employee_attendance_date = [employee.get("date") for employee in employee_list]
    employee_leave_data = (
        db.query(EmployeeLeaves, EmployeeLeavesType)
        .join(EmployeeLeavesType, EmployeeLeaves.leave_type == EmployeeLeavesType.id)
        .filter(
            EmployeeLeaves.start_date.between(start_date, end_date),
            EmployeeLeaves.end_date.between(start_date, end_date),
            EmployeeLeaves.employees_id == employee_id,
            EmployeeLeavesType.name.in_(leave_types),
            EmployeeLeaves.is_deleted == False
        )
        .all()
    )

    for leave, leave_type in employee_leave_data:
        start_date = leave.start_date
        end_date = leave.end_date
        if leave.is_first_half_leave:
            status = "First Half Leave"
        elif leave.is_second_half_leave:
            status = "Second Half Leave"
        else:
            status = leave_type.name
        while start_date <= end_date:
            if start_date.date() not in week_off_dates_list and start_date.date() not in employee_attendance_date:
                record = {
                    'date': start_date.date(),
                    'status': status,
                    'inTime': '-',
                    'outTime': '-',
                    'workDuration': '-',
                    'check_in_type': '-',
                    "created_by": None,
                    "created_by_name": None,
                    "created_by_profile_pic": None,
                    "updated_by": None,
                    "updated_by_name": None,
                    "updated_by_profile_pic": None,
                }
                if master:
                    if isinstance(employee_list, list):
                        record['empName'] = employee_list[0]["empName"]
                    else:
                        record['empName'] = employee_list["first_name"] + " " + employee_list["last_name"]
                employee_list.append(record)
            start_date = start_date + timedelta(days=1)

    return employee_list


def get_week_off_list(employee_list, start_date, end_date, master=False):
    week_off_dates_list = get_week_off_dates_list(start_date, end_date)
    employee_attendance_date = [employee.get("date") for employee in employee_list]
    for week_off in week_off_dates_list:
        if week_off not in employee_attendance_date:
            record = {
                'date': week_off,
                'status': 'WeekOff',
                'inTime': '-',
                'outTime': '-',
                'workDuration': '-',
                'check_in_type': '-',
                "created_by": None,
                "created_by_name": None,
                "created_by_profile_pic": None,
                "updated_by": None,
                "updated_by_name": None,
                "updated_by_profile_pic": None,
            }
            if master:
                record['empName'] = employee_list[0]['empName']
            employee_list.append(record)
    return employee_list


def get_employee_present_list(db, attendance_date, employee_attendance_list, employee_id_list, search, order, skip,
                              limit, department, company):
    employee_attendance_data = (
        db.query(Employee, Department, EmployeeAttendance)
        .outerjoin(Department, Employee.department_id == Department.id)
        .join(EmployeeAttendance, EmployeeAttendance.employees_id == Employee.id)
        .filter(func.date(EmployeeAttendance.attendance_date) == attendance_date, Employee.is_active == True)
    )
    if company:
        employee_attendance_data = employee_attendance_data.filter(Employee.company == company)

    if search:
        employee_attendance_data = employee_attendance_data.filter(
            or_(Employee.first_name.ilike(f"%{search}%"), Employee.last_name.ilike(f"%{search}%")))

    if order:
        if order == "asc":
            employee_attendance_data = employee_attendance_data.order_by(func.lower(Employee.first_name.asc()))
        if order == "desc":
            employee_attendance_data = employee_attendance_data.order_by(func.lower(Employee.first_name.desc()))

    if department:
        department_names = [key for key in department if key != DepartmentTypeEnum.NONE]
        if DepartmentTypeEnum.NONE in department:
            if department_names:
                employee_attendance_data = employee_attendance_data.filter(
                    or_(Employee.department_id == None, Department.department.in_(department_names)))
            else:
                employee_attendance_data = employee_attendance_data.filter(Employee.department_id == None)
        else:
            employee_attendance_data = employee_attendance_data.filter(Department.department.in_(department_names))

    employee_attendance_data = employee_attendance_data.offset(skip).limit(limit).all()

    for employee, department, attendance in employee_attendance_data:
        work_duration = str(attendance.check_out - attendance.check_in).split('.')[0].rsplit(':', 1)[0] \
            if attendance.check_out else "-"

        record = {
            "id": employee.id,
            "employee_id": employee.employee_id,
            "department": department.department if department else None,
            "name": employee.first_name + " " + employee.last_name,
            "status": "Present" if attendance.attendance_date else "Absent",
            "inTime": attendance.check_in,
            "outTime": attendance.check_out,
            "workDuration": work_duration,
            "check_in_type": "WFH" if attendance.check_in_type == EmployeeCheckInType.WFH_CHECK_IN else attendance.check_in_type,
            "job_title": employee.job_title
        }
        employee_id_list.append(employee.id)
        employee_attendance_list.append(record)

    return employee_attendance_data, employee_id_list


def get_employee_leave_data(db, attendance_date, employee_attendance_list, employee_id_list, search, order, skip, limit,
                            department, company):
    leave_employee_data = (
        db.query(Employee, EmployeeLeaves, Department)
        .join(EmployeeLeaves, EmployeeLeaves.employees_id == Employee.id)
        .outerjoin(Department, Employee.department_id == Department.id)
        .filter(
            EmployeeLeaves.start_date.between(attendance_date, attendance_date),
            EmployeeLeaves.end_date.between(attendance_date, attendance_date),
            Employee.is_active == True
        )
    )
    if company:
        leave_employee_data = leave_employee_data.filter(Employee.company == company)

    if search:
        leave_employee_data = leave_employee_data.filter(
            or_(Employee.first_name.ilike(f"%{search}%"), Employee.last_name.ilike(f"%{search}%")))

    if order:
        if order == "asc":
            leave_employee_data = leave_employee_data.order_by(func.lower(Employee.first_name.asc()))
        if order == "desc":
            leave_employee_data = leave_employee_data.order_by(func.lower(Employee.first_name.desc()))

    if department:
        department_names = [key for key in department if key != DepartmentTypeEnum.NONE]
        if DepartmentTypeEnum.NONE in department:
            if department_names:
                leave_employee_data = leave_employee_data.filter(
                    or_(Employee.department_id == None, Department.department.in_(department_names)))
            else:
                leave_employee_data = leave_employee_data.filter(Employee.department_id == None)
        else:
            leave_employee_data = leave_employee_data.filter(Department.department.in_(department_names))

    leave_employee_data = leave_employee_data.offset(skip).limit(limit).all()
    for employee, attendance, department in leave_employee_data:
        start_date = attendance.start_date
        end_date = attendance.end_date
        while start_date <= end_date:
            if start_date.date() == attendance_date:
                record = {
                    "id": employee.id,
                    "employee_id": employee.employee_id,
                    "department": department.department if department else None,
                    "name": employee.first_name + " " + employee.last_name,
                    "status": "On leave",
                    "inTime": "-",
                    "outTime": "-",
                    "workDuration": "-",
                    "check_in_type": "-",
                    "job_title": employee.job_title

                }
                employee_id_list.append(employee.id)
                employee_attendance_list.append(record)
            start_date = start_date + timedelta(days=1)
    return employee_attendance_list, employee_id_list


def get_employee_absent_list(db, employee_attendance_list, employee_id_list, search, order, skip, limit, department,
                             company):
    employee_absent_data = (
        db.query(Employee, Department).outerjoin(Department, Department.id == Employee.department_id)
        .filter(Employee.id.notin_(employee_id_list), Employee.is_active == True)
    )
    if company:
        employee_absent_data = employee_absent_data.filter(Employee.company == company)

    if search:
        employee_absent_data = employee_absent_data.filter(
            or_(Employee.first_name.ilike(f"%{search}%"), Employee.last_name.ilike(f"%{search}%")))

    if order:
        if order == "asc":
            employee_absent_data = employee_absent_data.order_by(func.lower(Employee.first_name.asc()))
        if order == "desc":
            employee_absent_data = employee_absent_data.order_by(func.lower(Employee.first_name.desc()))

    if department:
        department_names = [key for key in department if key != DepartmentTypeEnum.NONE]
        if DepartmentTypeEnum.NONE in department:
            if department_names:
                employee_absent_data = employee_absent_data.filter(
                    or_(Employee.department_id == None, Department.department.in_(department_names)))
            else:
                employee_absent_data = employee_absent_data.filter(Employee.department_id == None)
        else:
            employee_absent_data = employee_absent_data.filter(Department.department.in_(department_names))

    employee_absent_data = employee_absent_data.offset(skip).limit(limit).all()
    for employee, department in employee_absent_data:
        record = {
            "id": employee.id,
            "employee_id": employee.employee_id,
            "department": department.department if department else None,
            "name": employee.first_name + " " + employee.last_name if employee.first_name and employee.last_name else None,
            "status": "Absent",
            "inTime": "-",
            "outTime": "-",
            "workDuration": "-",
            "check_in_type": "-",
            "job_title": employee.job_title
        }
        employee_attendance_list.append(record)
    return employee_attendance_list


def mark_absent_to_present_employee_attendance(db, employee_absent_list, employee_data, employee_attendance, current_user):
    data = {
        "employees_id": employee_data.employee_id,
        "check_in": employee_data.start_date,
        "check_out": employee_data.end_date,
        "attendance_date": employee_data.start_date,
        "check_out_comment": employee_data.comment,
        "updated_by": current_user.id,
        "updated_at": datetime.now()
    }
    if employee_data.check_in_type:
        data["check_in_type"] = employee_data.check_in_type
    if employee_data.check_in_type == EmployeeCheckInType.WFH:
        wfh_log = WFHCheckInLog(
                employee_id=employee_data.employee_id,
                date=employee_data.start_date.date(),
                type="WFH"
            )
        db.add(wfh_log)
    if employee_attendance:
        employee_attendance.check_out = employee_data.end_date
        employee_attendance.updated_by = current_user.id
        employee_attendance.updated_at = datetime.now()
    old_check_in = employee_attendance.check_in if employee_attendance and employee_attendance.check_in else None
    old_check_out = employee_attendance.check_out if employee_attendance and employee_attendance.check_out else None
    try:
        if employee_absent_list:
            for record in employee_absent_list:
                db.delete(record)
        if not employee_attendance:
            db_user = EmployeeAttendance(**data)
            db.add(db_user)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        return False
    try:
        send_attendance_update_email(
            db=db,
            employee_id=employee_data.employee_id,
            start_date=employee_data.start_date,
            end_date=employee_data.end_date,
            old_check_in=old_check_in,
            old_check_out=old_check_out,
            current_user=current_user
        )
    except Exception as e:
        print(f"Getting error {str(e)}")
    return True


def bulk_insert_employee_attendance(db, employee_data, company_rules=None, current_user=None):
    start_date = employee_data.start_date.date()
    end_date = employee_data.end_date.date()
    employee_id = employee_data.employee_id
    comment = employee_data.comment
    all_days = list(calendar.day_name)  # ['Monday', 'Tuesday', ..., 'Sunday']
    day_to_index = {day: idx for idx, day in enumerate(all_days)}
    weekdays = [idx for day, idx in day_to_index.items() if day not in company_rules.workdays]
    week_off_dates_list = get_week_off_dates_list(start_date, end_date, weekdays)
    employee_attendance_list = []
    employee_attendance = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == employee_id,
        func.cast(EmployeeAttendance.attendance_date, Date).between(start_date, end_date)
    ).all()
    employee_attendance_dates = [
        attendance.attendance_date.date() for attendance in employee_attendance
    ]
    holidays = db.query(Holiday).filter(Holiday.date.between(start_date, end_date)).all()
    holiday_list = [holiday.date for holiday in holidays]
    attendance_start_date = employee_data.start_date
    attendance_end_date = employee_data.end_date
    while attendance_start_date <= attendance_end_date:
        if attendance_start_date.date() not in week_off_dates_list and \
                attendance_start_date.date() not in employee_attendance_dates and \
                attendance_start_date.date() not in holiday_list:
            data = EmployeeAttendance(
                employees_id=employee_id,
                check_in=attendance_start_date,
                check_out=attendance_start_date + timedelta(hours=9),
                attendance_date=attendance_start_date,
                check_out_comment=comment,
                created_by=current_user.id,
            )
            employee_attendance_list.append(data)
        attendance_start_date = attendance_start_date + timedelta(days=1)
    try:
        if employee_attendance_list:
            db.bulk_save_objects(employee_attendance_list)
            db.commit()
    except IntegrityError as e:
        db.rollback()
        return False
    try:
        if len(employee_attendance_list) >=1:
            old_check_in = employee_attendance.check_in if employee_attendance and employee_attendance.check_in else None
            old_check_out = employee_attendance.check_out if employee_attendance and employee_attendance.check_out else None
            send_attendance_update_email(
                db=db,
                employee_id=employee_data.employee_id,
                start_date=employee_data.start_date,
                end_date=employee_data.end_date,
                old_check_in=old_check_in,
                old_check_out=old_check_out,
                current_user=current_user
            )
    except Exception as e:
        print(f"Error while sending email {str(e)}")
    return True


def insert_employee_attendance(db, employee_data, current_user):
    employee_absent_list = db.query(EmployeeLeaves).filter(
        EmployeeLeaves.employees_id == employee_data.employee_id,
        func.cast(EmployeeLeaves.start_date, Date) == employee_data.start_date.date()
    ).all()
    employee_attendances = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == employee_data.employee_id,
        func.cast(EmployeeAttendance.attendance_date, Date) == employee_data.start_date.date()
    ).first()
    if employee_absent_list:
        is_updated = mark_absent_to_present_employee_attendance(
            db, employee_absent_list, employee_data, employee_attendances, current_user
        )
    elif employee_attendances and not employee_absent_list:
        employee_attendances.check_in = employee_data.start_date
        employee_attendances.check_out = employee_data.end_date
        employee_attendances.updated_by = current_user.id
        employee_attendances.updated_at = datetime.now()

        try:
            db.commit()
            db.refresh(employee_attendances)
            is_updated = True
        except:
            db.rollback()
            is_updated = False
        try:
            old_check_in = employee_attendances.check_in if employee_attendances and employee_attendances.check_in else None
            old_check_out = employee_attendances.check_out if employee_attendances and employee_attendances.check_out else None
            send_attendance_update_email(
                db=db,
                employee_id=employee_data.employee_id,
                start_date=employee_data.start_date,
                end_date=employee_data.end_date,
                old_check_in=old_check_in,
                old_check_out=old_check_out,
                current_user=current_user
            )
        except Exception as e:
            print(f"Getting error {str(e)}")
        
    else:
        company_rules = db.query(CompanyRule).join(
            Employee, Employee.company == CompanyRule.company_id
        ).filter(
            Employee.id == employee_data.employee_id
        ).first()
        is_updated = bulk_insert_employee_attendance(db, employee_data, company_rules, current_user)
    return is_updated


def update_employee_attendance(db, employee_data):
    start_date = employee_data.start_date
    end_date = employee_data.end_date
    employee_id = employee_data.employee_id
    leave_type_id = None
    if employee_data.leave_type:
        leave_type = db.query(EmployeeLeavesType).filter(
            EmployeeLeavesType.name == employee_data.leave_type
        ).first()
        leave_type_id = leave_type.id
    comment = employee_data.comment
    employee_attendance = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == employee_id,
        func.cast(EmployeeAttendance.attendance_date, Date).between(start_date.date(), end_date.date())
    ).first()
    if employee_data.is_first_half_leave or employee_data.is_second_half_leave:
        total_days = 0.5
    else:
        total_days = (end_date.date() - start_date.date()).days + 1
        db.delete(employee_attendance)
    leave_data = {
        "employees_id": employee_id,
        "leave_type": leave_type_id,
        "start_date": start_date,
        "end_date": end_date,
        "total_days": total_days,
        "leave_reason": comment,
        "is_first_half_leave": employee_data.is_first_half_leave,
        "is_second_half_leave": employee_data.is_second_half_leave
    }
    try:
        user_leave = EmployeeLeaves(**leave_data)
        db.add(user_leave)
        db.commit()
        db.refresh(user_leave)
    except IntegrityError as e:
        db.rollback()
        return False
    return True


def update_employee_present_on_week_off(db, employee_data, current_user):
    employee_attendance = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == employee_data.employee_id,
        func.cast(EmployeeAttendance.attendance_date, Date).between(
            employee_data.start_date.date(), employee_data.end_date.date()
        )).all()
    old_check_in = employee_attendance.check_in if employee_attendance and employee_attendance.check_in else None
    old_check_out = employee_attendance.check_out if employee_attendance and employee_attendance.check_out else None
    try:
        if not employee_attendance:
            data = {
                "employees_id": employee_data.employee_id,
                "check_in": employee_data.start_date,
                "check_out": employee_data.end_date,
                "attendance_date": employee_data.start_date,
                "check_out_comment": employee_data.comment,
                "created_by": current_user.id,
                "updated_at": datetime.now()
            }
            if employee_data.check_in_type:
                data["check_in_type"] = employee_data.check_in_type
            db_user = EmployeeAttendance(**data)
            db.add(db_user)
            db.commit()
            db.refresh(db_user)
    except IntegrityError as e:
        db.rollback()
        return False
    try:
        send_attendance_update_email(
            db=db,
            employee_id=employee_data.employee_id,
            start_date=employee_data.start_date,
            end_date=employee_data.end_date,
            old_check_in=old_check_in,
            old_check_out=old_check_out,
            current_user=current_user
        )
    except Exception as e:
        print(f"Getting error {str(e)}")
    
    return True


def get_current_month_all_date(employee_list, current_date, start_date, end_date, master=False):
    employee_attendance_date = [employee.get("date") for employee in employee_list]
    while start_date <= end_date:
        if start_date not in employee_attendance_date and current_date >= start_date:
            record = {
                'date': start_date,
                'status': 'absent',
                'inTime': '-',
                'outTime': '-',
                'workDuration': '-',
                'check_in_type': '-',
                "created_by": None,
                "created_by_name": None,
                "created_by_profile_pic": None,
                "updated_by": None,
                "updated_by_name": None,
                "updated_by_profile_pic": None,
            }
            if master:
                record['empName'] = employee_list[0]['empName']
            employee_list.append(record)
        elif start_date not in employee_attendance_date and current_date < start_date:
            record = {
                'date': start_date,
                'status': '-',
                'inTime': '-',
                'outTime': '-',
                'workDuration': '-',
                'check_in_type': '-',
                "created_by": None,
                "created_by_name": None,
                "created_by_profile_pic": None,
                "updated_by": None,
                "updated_by_name": None,
                "updated_by_profile_pic": None,
            }
            if master:
                record['empName'] = employee_list[0]['empName']
            employee_list.append(record)

        start_date = start_date + timedelta(days=1)
    return employee_list


def update_or_create_employee_current_address(db, employee_id, address_type, address_data):
    existing_address = db.query(Address).filter(
        Address.employee_id == employee_id, Address.address_type == address_type.upper()
    ).first()
    try:
        address_data.update({"address_type": address_type.upper(), "employee_id": employee_id})
        if existing_address:
            for key, value in address_data.items():
                setattr(existing_address, key, value)
        else:
            db_address = Address(**address_data, created_at=datetime.now())
            db.add(db_address)
        db.commit()
        db.refresh(existing_address) if existing_address else db.refresh(db_address)
        return True
    except IntegrityError as e:
        db.rollback()
        return False


def create_or_update_employee_address(db, employee_id, employee_data):
    is_updated = False
    if employee_data.current_address:
        is_updated = update_or_create_employee_current_address(
            db, employee_id, 'Current', employee_data.current_address
        )
    if employee_data.permanent_address:
        is_updated = update_or_create_employee_current_address(
            db, employee_id, 'Permanent', employee_data.permanent_address
        )
    return is_updated


def update_employee_present_half_day(db, employee_data, current_user):
    try:
        start_date = employee_data.start_date
        end_date = employee_data.end_date
        employee_id = employee_data.employee_id
        comment = employee_data.comment

        employee_attendance = db.query(EmployeeAttendance).filter(
            EmployeeAttendance.employees_id == employee_id,
            func.cast(EmployeeAttendance.attendance_date, Date) == start_date.date()
        ).first()
        old_check_in = employee_attendance.check_in if employee_attendance and employee_attendance.check_in else None
        old_check_out = employee_attendance.check_out if employee_attendance and employee_attendance.check_out else None
        attendance_data = None
        if not employee_attendance:
            attendance_data = {
                "employees_id": employee_data.employee_id,
                "check_in": employee_data.start_date,
                "check_out": employee_data.end_date,
                "attendance_date": employee_data.start_date,
                "check_out_comment": employee_data.comment,
                "is_half_day": employee_data.is_first_half_leave or employee_data.is_second_half_leave,
                "updated_by": current_user.id,
                "updated_at": datetime.now()
            }
            if employee_data.check_in_type:
                attendance_data["check_in_type"] = employee_data.check_in_type
            if employee_data.check_in_type == EmployeeCheckInType.WFH:
                wfh_log = WFHCheckInLog(
                        employee_id=employee_id,
                        date=employee_data.start_date.date(),
                        type="WFH"
                    )
                db.add(wfh_log)
        elif employee_attendance and (
                employee_data.is_first_half_leave or employee_data.is_second_half_leave):
            employee_attendance.is_half_day = True
            employee_attendance.check_in = employee_data.start_date
            employee_attendance.check_out = employee_data.end_date
            employee_attendance.updated_by = current_user.id
            employee_attendance.updated_at = datetime.now()

        if employee_data.is_first_half_leave or employee_data.is_second_half_leave:
            total_days = 0.5
        else:
            total_days = (end_date.date() - start_date.date()).days + 1

        leave_data = {
            "employees_id": employee_id,
            "leave_type": 2,
            "start_date": start_date,
            "end_date": end_date,
            "total_days": total_days,
            "leave_reason": comment,
            "is_first_half_leave": employee_data.is_first_half_leave,
            "is_second_half_leave": employee_data.is_second_half_leave,
            "is_approved": True,
            "approved_by": current_user.id
        }

        # user_balance_leave = EmployeeLeavesBalance(**leave_balance_data)
        # db.add(user_balance_leave)
        user_leave = EmployeeLeaves(**leave_data)
        db.add(user_leave)

        if attendance_data:
            employee_attendance = EmployeeAttendance(**attendance_data)
            db.add(employee_attendance)

        db.commit()
        db.refresh(user_leave)
        db.refresh(employee_attendance)
        try:
            send_attendance_update_email(
                db=db,
                employee_id=employee_id,
                start_date=start_date,
                end_date=end_date,
                old_check_in=old_check_in,
                old_check_out=old_check_out,
                current_user=current_user
            )
        except Exception as e:
            print(f"Getting error {str(e)}")
        return True

    except IntegrityError as e:
        db.rollback()
        return False


def generate_random_password(length):
    alphabet = string.ascii_letters + string.digits
    password = ''.join(secrets.choice(alphabet) for i in range(length))
    return password


def get_employee_total_leave_balance(employee, db):
    employee_leaves = (
        db.query(EmployeeLeavesType.name, func.sum(EmployeeLeavesBalance.balance).label('total_balance'))
        .join(EmployeeLeavesBalance, EmployeeLeavesType.id == EmployeeLeavesBalance.leave_type)
        .filter(EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.is_deleted == False)
        .group_by(EmployeeLeavesType.name)
        .all()
    )
    casual_leave_balance = 0
    sick_leave_balance = 0
    lwp_count = 0

    for leave in employee_leaves:
        if leave.name == 'Casual Leave':
            casual_leave_balance = leave.total_balance
        elif leave.name == 'Sick Leave':
            sick_leave_balance = leave.total_balance
        elif leave.name == 'LWP':
            lwp_count = leave.total_balance

    if employee.is_on_probation:
        total_leaves = casual_leave_balance + sick_leave_balance
    else:
        total_leaves = casual_leave_balance + sick_leave_balance + lwp_count

    return total_leaves if total_leaves > 0 else 0


def remove_none_fields(data: dict):
    data = {key: value for key, value in data.items() if value not in [None, ""]}
    return data


def haversine(lat1, lon1, lat2, lon2):
    # Convert decimal degrees to radians
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])

    # Haversine formula
    dlat = lat2 - lat1 
    dlon = lon2 - lon1 
    a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
    c = 2 * asin(sqrt(a)) 
    r = 6371000  # Radius of Earth in meters
    return c * r

def format_attendance_email(
    employee_name,
    check_in,
    check_out,
    old_check_in,
    old_check_out,
    updated_by,
):
    day_name = check_in.strftime("%a")        # Tue
    date_part = check_in.strftime("%d %b")    # 03 Feb

    # OLD format (handle None safely)
    if old_check_in is None and old_check_out is None:
        old_format = f"{employee_name} - {day_name} - {date_part}/xxxx - xxxx"
    elif old_check_in and old_check_out is None:
        old_time = old_check_in.strftime("%I:%M %p")
        old_format = f"{employee_name} - {day_name} - {date_part}/{old_time} - xxxx"
    else:
        old_time = old_check_in.strftime("%I:%M %p")
        old_checkout_time = old_check_out.strftime("%I:%M %p")
        old_format = f"{employee_name} - {day_name} - {date_part}/{old_time} - {old_checkout_time}"

    # NEW format
    new_check_in = check_in.strftime("%I:%M %p")    # 10 AM
    new_check_out = check_out.strftime("%I:%M %p")  # 7 PM
    new_format = (
        f"{employee_name} - {day_name} - "
        f"{date_part}/{new_check_in} - {new_check_out}"
    )

    return {
        "employee_name": employee_name,
        "old_attendance_format": old_format,
        "new_attendance_format": new_format,
        "updated_by": updated_by,
    }

def send_attendance_update_email(
    db,
    employee_id,
    start_date,
    end_date,
    current_user,
    old_check_in=None,
    old_check_out=None,
):
    try:
        # Fetch employee
        employee = (
            db.query(Employee)
            .filter(Employee.id == employee_id)
            .first()
        )
        if not employee:
            return

        # Fetch reporting manager
        manager = (
            db.query(Employee)
            .filter(Employee.id == employee.reporting_manager_id)
            .first()
        )

        # Decide recipients
        recipients = ["nishant.shah@hexafoldtech.com"]
        if manager and manager.email:
            recipients.insert(0, manager.email)

        # Prepare email data
        email_data = format_attendance_email(
            employee_name=f"{employee.first_name} {employee.last_name}",
            check_in=start_date,
            check_out=end_date,
            old_check_in=old_check_in,
            old_check_out=old_check_out,
            updated_by=f"{current_user.first_name} {current_user.last_name}"
        )

        attendance_html_path = os.path.abspath(
            "app/template/attendance_update_notification.html"
        )

        email_service = EmailSender()

        msg = email_service.create_message_container(
            recipients,
            f"Attendance Updated - {email_data.get('employee_name')}",
            attendance_html_path,
            email_data,
        )

        email_service.send_email(msg)

    except Exception as exc:
        # Silent fail (log if logger exists)
        print(f"[Attendance Email Error] {str(exc)}")
        return
