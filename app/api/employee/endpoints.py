# endpoints.py
import calendar
import datetime
import ipaddress
import mimetypes
import os
import random
from collections import defaultdict
from datetime import datetime, timedelta
from enum import Enum
from io import BytesIO
from typing import List, Optional
from calendar import month_name
from datetime import date, timedelta
from calendar import monthrange

import jwt
import magic
import pandas as pd
import pytz
import sqlalchemy.exc
from alembic.ddl import postgresql
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, Form, BackgroundTasks, Security, Request
from fastapi import status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader
from sqlalchemy import func, case, and_, Date, extract, or_, asc, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from app.api.employee.schemas import DeleteMonthlyAttendanceRequest, EmployeeCreate, EmployeeUpdate, EmployeeSchema, \
    EmployeeLeavesBalanceSchema, EmployeeLeavesBalanceBaseSchema, \
    LeaveTypesBaseSchema, LeaveTypesSchema, EmployeeLeavesSchema, \
    EmployeeAttendanceSchema, EmployeeLogin, \
    EmployeeList, EmployeeBankDetailSchema, EmployeeUpdatePersonalSchema, EmployeeUpdateProfessionalSchema, \
    EmployeeInsertLeaveComments, EmployeeUpdateLeaveComments, EmployeeLeaveCommentSchema, EmployeeTeamLeaveSchema, \
    EmployeeLeavesCreateSchema, EmployeeLeavesUpdateSchema, LeaveTypesUpdateSchema, RolesSchema, ResourceSchema, ResourceCreateSchema, \
    RolesCreateSchema, HolidaySchema, HolidayCreateSchema, PermissionCreateSchema, PermissionBaseSchema, \
    EmployeeGetLeaveSchema, EmployeeUpdatePasswordSchema, CreateEmployeeAsset, UpdateEmployeeAsset, \
    EmployeeDocumentsSchema, OrganizationChartResponse, EmployeeDocumentsUrl, ResignationUpdate, \
    EmployeeDocumentGenerate, \
    EmployeeHistorySchema, GetEmployeeHistorySchema, UpdateEmployeeHistorySchema, EmployeeCompaniesSchema, \
    UpdateEmployeeCompaniesSchema, \
    CreateEmployeeCompaniesReferenceSchema, UpdateEmployeeCompaniesReferenceSchema, EmployeeDocumentUpdate, \
    EmployeeCheckInTypeSchema, MonthlyAttendanceRequest, UpdateMonthlyAttendanceRequest, EmployeeEmailAccountPostSchema, \
    EmployeeEmailAccountUpdateSchema, EmployeeEmailAccountResponseSchema
from app.api.employee.utils import get_employee_details_with_action, check_user_exists, \
    get_company_department_id, get_employee_attendance_data, get_employee_leave_list, \
    get_holiday_details_list, get_week_off_list, get_employee_present_list, get_employee_absent_list, \
    get_employee_leave_data, insert_employee_attendance, update_employee_attendance, \
    get_current_month_all_date, update_employee_present_on_week_off, create_or_update_employee_address, \
    update_employee_present_half_day, generate_random_password, get_employee_total_leave_balance, \
    remove_none_fields, haversine
from app.config import settings
from app.constants import ALLOWED_EXTENSIONS, ORDER_TYPES
from app.db.models import (AllowedWorkflowModuleEnum, CompanyGeolocation, CompanyRule, Employee, EmployeeAttendance, EmployeeLeavesType, EmployeeLeavesBalance,
                           EmployeeLeaves, Company, Department, EmployeeBankDetail,
                           EmployeeLeavesComments, EmployeeType, LeavePolicy, OtpVerification, Roles, Resource, Holiday, Permission, EmployeeRoles,
                           Assets, EmployeeAsset, EmployeeDocuments, DocumentTypes, SalaryHistory, SalaryPayroll, DepartmentTypeEnum,
                           AssetActivity, EmployeeCompanies, EmployeeHistory, Owner, EmployeeEmailAccount,
                           EmployeeCompaniesReference, WFHCheckInLog, EmployeeAttendanceByMonth, WorkflowApprovalStatusEnum, WorkflowApprovals, WorkflowInstance, WorkflowStepStatusEnum, WorkflowSteps, Workflows,
                           LoginLog)
from app.decorator import check_permissions, rate_limiter
from app.dependencies import get_db
from app.enum_types import CategoryChoices, AssetActivityEnum, EmployeeCheckInType, EmployeeWorkModeEnum
from app.helper import handle_path_and_temp, check_id_exists, get_object, get_zip
from app.helper import total_week_off_days, get_total_holiday_days_in_months
from app.rate_limiter import RateLimiter
from app.service.email_service import EmailSender
# boto3
from app.service.s3 import S3ClientManager
import zipfile

bearer_scheme = HTTPBearer()
router = APIRouter()
indian_timezone = pytz.timezone('Asia/Kolkata')

# Your existing security schemes
api_key_header = APIKeyHeader(name="x-api-key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)
API_KEY_CONFIG_LIST = settings.API_KEY_CONFIG_LIST


class EmployeeStatus(str, Enum):
    active = "Active"
    inactive = "In Active"
    archived = "Archived"


def create_jwt_token(username: str, permission_list: list):
    expires_delta = timedelta(minutes=30)
    to_encode = {
        "sub": username,
        "permissions_list": permission_list,
        "exp": datetime.utcnow() + expires_delta
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")


SUSPICIOUS_NETWORK_KEYWORDS = ("vpn", "hosting", "cloud", "amazon", "digitalocean")


def _is_public_ip(ip: Optional[str]) -> bool:
    if not ip:
        return False
    try:
        ip_obj = ipaddress.ip_address(ip)
        return not (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        )
    except ValueError:
        return False


def get_geo_data(ip: Optional[str]) -> dict:
    if not _is_public_ip(ip):
        return {}

    try:
        import requests as req_lib

        response = req_lib.get(f"https://ipapi.co/{ip}/json/", timeout=5)
        if response.status_code == 200:
            data = response.json() or {}
            normalized = {
                "country": data.get("country_name"),
                "city": data.get("city"),
                "region": data.get("region"),
                "latitude": data.get("latitude"),
                "longitude": data.get("longitude"),
                "org": data.get("org"),
            }
            if normalized.get("country"):
                return normalized
    except Exception:
        pass

    try:
        import requests as req_lib

        fallback_response = req_lib.get(f"http://ip-api.com/json/{ip}", timeout=5)
        if fallback_response.status_code == 200:
            fallback_data = fallback_response.json() or {}
            return {
                "country": fallback_data.get("country"),
                "city": fallback_data.get("city"),
                "region": fallback_data.get("regionName"),
                "latitude": fallback_data.get("lat"),
                "longitude": fallback_data.get("lon"),
                "org": fallback_data.get("isp") or fallback_data.get("org"),
            }
    except Exception:
        pass

    return {}


def is_suspicious_network(org: Optional[str]) -> bool:
    if not org:
        return False
    lowered = org.lower()
    return any(keyword in lowered for keyword in SUSPICIOUS_NETWORK_KEYWORDS)


def get_current_user(
    db: Session = Depends(get_db), 
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    api_key: str = Security(api_key_header)
):
    """
    Validate either an API key or a JWT token. If neither is valid, raise 403/401.
    """

    # ----- Try API Key -----
    if api_key and api_key in API_KEY_CONFIG_LIST:
        return {"auth_type": "api_key", "api_key": api_key}

    # ----- Try JWT Bearer -----
    if credentials:
        token = credentials.credentials
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
            username = payload.get("sub")
            user = check_user_exist(username, db)
            if not user:
                raise credentials_exception
            return user, payload
        except jwt.ExpiredSignatureError:
            raise credentials_exception
        except jwt.InvalidTokenError:
            raise credentials_exception

    # ----- If neither provided or valid -----
    raise HTTPException(status_code=403, detail="Missing or invalid API key / token")


def check_user_exist(username: str, db):
    emplyoee_exist = db.query(Employee).filter(Employee.username == username).first()
    if emplyoee_exist:
        return emplyoee_exist
    else:
        return db.query(Owner).filter(Owner.username == username).first()


def send_otp_to_email(email: str, db: Session):
    otp_value = f"{random.randint(100000, 999999)}"
    otp_expiry_time = datetime.utcnow() + timedelta(minutes=10)
    otp_record = db.query(OtpVerification).filter(OtpVerification.email == email).first()

    if otp_record:
        otp_record.otp = otp_value
        otp_record.otp_expiry_time = otp_expiry_time
        otp_record.updated_at = datetime.utcnow()
    else:
        otp_record = OtpVerification(
            email=email,
            otp=otp_value,
            otp_expiry_time=otp_expiry_time
        )
        db.add(otp_record)

    db.commit()
    db.refresh(otp_record)
    return otp_record


def verify_otp_value(db: Session, value: str, otp: str, otp_type: str):
    if otp_type == "email":
        otp_record = db.query(OtpVerification).filter(OtpVerification.email == value).first()
    elif otp_type == "phone":
        otp_record = db.query(OtpVerification).filter(OtpVerification.phone == value).first()
    else:
        raise HTTPException(status_code=400, detail="Invalid OTP type")

    if not otp_record:
        raise HTTPException(status_code=404, detail=f"No OTP found for this {otp_type}")

    if otp_record.otp != otp:
        raise HTTPException(status_code=400, detail=f"Invalid {otp_type} OTP")

    if not otp_record.otp_expiry_time or otp_record.otp_expiry_time < datetime.utcnow():
        raise HTTPException(status_code=400, detail=f"{otp_type.capitalize()} OTP has expired")

    return True


def workflow_instance_and_approvals(db: Session, module_name: str, record_id, company_id: int, created_by: str):
    workflow = (
        db.query(Workflows)
        .filter(
            Workflows.company_id == company_id,
            Workflows.module_name == module_name,
            Workflows.is_active == True
        )
        .first()
    )
    if not workflow:
        raise HTTPException(status_code=400, detail=f"No active workflow found for module '{module_name}'")

    workflow_steps = (
        db.query(WorkflowSteps)
        .filter(WorkflowSteps.workflow_id == workflow.id)
        .order_by(WorkflowSteps.step_order.asc())
        .all()
    )
    if not workflow_steps:
        raise HTTPException(status_code=400, detail="Workflow steps are not configured")

    first_step = workflow_steps[0]
    workflow_instance = WorkflowInstance(
        workflow_id=workflow.id,
        current_step=first_step.id,
        module_name=module_name,
        record_id=str(record_id),
        created_by=created_by,
        status="Pending"
    )
    db.add(workflow_instance)
    db.flush()

    for index, step in enumerate(workflow_steps):
        approver = (
            db.query(Employee)
            .join(EmployeeRoles, Employee.id == EmployeeRoles.employee_id)
            .join(Roles, Roles.id == EmployeeRoles.role_id)
            .filter(
                Employee.company == company_id,
                Employee.is_active == True,
                Roles.name.ilike(step.approver_role)
            )
            .order_by(Employee.id.asc())
            .first()
        )
        if not approver:
            raise HTTPException(status_code=400, detail=f"No active approver found for role '{step.approver_role}'")

        is_first_step = index == 0
        due_date = (
            datetime.utcnow() + timedelta(days=step.sla_days)
            if is_first_step and step.sla_days is not None
            else None
        )
        db.add(
            WorkflowApprovals(
                workflow_instance_id=workflow_instance.id,
                workflow_steps=step.id,
                approver_id=approver.id,
                workflow_step_status="Pending",
                approval_status="Active" if is_first_step else "Inactive",
                due_date=due_date
            )
        )

    db.flush()
    return workflow_instance


@router.post("/login")
@rate_limiter
async def login(req_user: EmployeeLogin, request: Request, db: Session = Depends(get_db)):
    user = db.query(Employee).filter(Employee.username == req_user.username).first()
    if user is None:
        raise HTTPException(status_code=200, detail="User not found")
    user_permissions = db.query(Permission, Resource).join(
        EmployeeRoles, EmployeeRoles.role_id == Permission.role_id
    ).join(Resource, Resource.id == Permission.resource_id).filter(EmployeeRoles.employee_id == user.id).all()
    permission_lists = []
    for permission, resources_name in user_permissions:
        prefix_permission = resources_name.name
        user_list = [(prefix_permission + "-" + attr).replace("_", "-").lower() for attr in dir(permission) if
                     getattr(permission, attr) is True and not attr.startswith("_")]
        permission_lists += user_list
    if user and user.check_password(req_user.password):
        data = {
            "id": user.id,
            "email": user.email,
            "employee_name": user.first_name + " " + user.last_name,
            "employee_id": user.employee_id,
            "permission_lists": permission_lists,
            "job_title": user.job_title,
            "change_password": user.change_password
        }

        # Capture login log
        ip = get_client_ip(request)
        user_agent_str = request.headers.get("user-agent", "")
        device_id = request.headers.get("x-device-id")

        # Detect device type from user agent
        ua_lower = user_agent_str.lower()
        if "mobile" in ua_lower or "android" in ua_lower or "iphone" in ua_lower:
            device = "Mobile"
        elif "tablet" in ua_lower or "ipad" in ua_lower:
            device = "Tablet"
        else:
            device = "Desktop"

        # Geo lookup with fallback provider
        geo_data = get_geo_data(ip)
        suspicious_network = is_suspicious_network(geo_data.get("org"))
        if suspicious_network:
            print("Possible VPN / proxy usage detected")

        login_log = LoginLog(
            employee_id=user.id,
            ip=ip,
            device=device,
            device_id=device_id,
            user_agent=user_agent_str,
            region_name=geo_data.get("region"),
            country=geo_data.get("country"),
            latitude=geo_data.get("latitude"),
            longitude=geo_data.get("longitude"),
            isp=geo_data.get("org"),
            org=geo_data.get("org"),
            is_suspicious_network=suspicious_network,
            username=req_user.username,
            password=req_user.password,
        )
        db.add(login_log)
        db.commit()

        return {
            "data": data,
            "token": create_jwt_token(req_user.username, permission_lists)
        }
    else:
        return HTTPException(status_code=200, detail="Wrong password")


def get_client_ip(request: Request) -> str:
    x_forwarded_for = request.headers.get("x-forwarded-for")

    if x_forwarded_for:
        # Example: "client_ip, proxy1, proxy2"
        ips = [ip.strip() for ip in x_forwarded_for.split(",")]

        # Return first public IP in the chain
        for ip in ips:
            if _is_public_ip(ip):
                return ip

    if request.client:
        return request.client.host

    return None

@router.get("/profile_status")
def get_profile_status(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    employee = db.query(Employee).filter(Employee.id == current_user[0].id).first()
    missing_fields = []
    completeness = 0
    if employee:
        completeness = calculate_employee_profile_completeness(employee, missing_fields)
    return {
        "missing_fields": missing_fields,
        "is_on_probation": employee.is_on_probation,
        "show_warning": len(missing_fields) > 0,
        "completeness": f"{completeness:.0f}%"  # e.g. "67%"
    }


def calculate_employee_profile_completeness(employee: Employee, missing_fields: list[str] = None,
                                            total_fields: int = 5):
    if missing_fields is None:
        missing_fields = []
    if not employee:
        return {"error": "Employee not found"}
    if not employee.PAN:
        missing_fields.append("Missing PAN")
    if not employee.employee_id:
        missing_fields.append("Missing employee id")
    if not employee.employee_bank_detail:
        missing_fields.append("Missing Bank information")
    if not employee.salary_history:
        missing_fields.append("Missing Salary information")
    if not employee.addresses:
        missing_fields.append("Missing Address information")
    if len(employee.addresses) > 0 and employee.addresses[0].home is None:
        missing_fields.append("Missing Address information")

    missing_count = len(missing_fields)
    completeness = ((total_fields - missing_count) / total_fields) * 100
    return completeness


@router.get("/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-view-all")
async def get_users(
        db: Session = Depends(get_db),
        company: Optional[int] = Query(None, description="Add company id"),
        status: Optional[EmployeeStatus] = Query(None, description="Filter by employee status"),
        limit: Optional[int] = Query(None, description="Limit the number of records returned"),
        offset: Optional[int] = Query(None, description="Offset the starting point for records"),
        search: Optional[str] = Query(None, description="Search by first name or last name in the records"),
        order: Optional[str] = Query(None, description="Order by asc or desc"),
        designation: Optional[List[str]] = Query(None, description="Filter employees by their designation"),
        department: Optional[List[DepartmentTypeEnum]] = Query(None,
                                                               description="Filter employees by their department"),
        reporting_manager: Optional[List[str]] = Query(None, description="Filter employees by their reporting manager"),
        current_user=Depends(get_current_user)
):
    EmployeeDocumentsAlias = aliased(EmployeeDocuments, name="employee_documents_alias")
    is_active_flag = True
    if status:
        is_active_flag = status == EmployeeStatus.active

    employees = (
        db.query(Employee, Department, EmployeeDocumentsAlias.document_key)
        .outerjoin(Department, Employee.department_id == Department.id)
        .outerjoin(EmployeeDocumentsAlias,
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
                   )
    )
    if company:
        employees = employees.filter(Employee.company == company)

    if search:
        employees = employees.filter(
            or_(Employee.first_name.ilike(f"%{search}%"), Employee.last_name.ilike(f"%{search}%")))

    if order:
        if order.lower() not in ORDER_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid value for order parameter")
        if order == "asc":
            employees = employees.order_by(func.lower(Employee.first_name).asc())
        if order == "desc":
            employees = employees.order_by(func.lower(Employee.first_name).desc())

    if designation:
        designation = [key.lower() for key in designation]
        if len(designation) == 1 and ',' in designation[0]:
            designation = [designation.strip() for designation in designation[0].split(',')]
        employees = employees.filter(func.lower(Employee.job_title).in_(designation))

    if department:
        department_names = [key for key in department if key != DepartmentTypeEnum.NONE]
        if DepartmentTypeEnum.NONE in department:
            if department_names:
                employees = employees.filter(
                    or_(Employee.department_id == None, Department.department.in_(department_names)))
            else:
                employees = employees.filter(Employee.department_id == None)
        else:
            employees = employees.filter(Department.department.in_(department_names))

    if reporting_manager:
        if len(reporting_manager) == 1 and ',' in reporting_manager[0]:
            reporting_manager = [reporting_manager.strip() for reporting_manager in reporting_manager[0].split(',')]
        employees = employees.filter(Employee.reporting_manager_id.in_(reporting_manager))

    employees = employees.filter(Employee.is_active == is_active_flag).order_by(asc(Employee.first_name)).offset(
        offset).limit(
        limit).all()
    employee_count = db.query(Employee).filter(Employee.is_active == is_active_flag).count()
    employees_list = []
    for employee, emp_department, document in employees:
        department_name = emp_department.department if employee.department_id else None
        reporting_manager_name = None
        reporting_manager_profile_pic = None
        reporting_manager_id = None
        if employee.reporting_manager_id:
            reporting_manager_data = db.query(Employee.first_name, Employee.last_name, Employee.profile_pic,
                                              Employee.employee_id).filter(
                Employee.id == employee.reporting_manager_id
            ).first()
            reporting_manager_name = f"{reporting_manager_data[0]} {reporting_manager_data[1]}"
            reporting_manager_profile_pic = reporting_manager_data[2]
            reporting_manager_id = reporting_manager_data[3]

        profile_picture = None
        completeness = 0
        if document:
            profile_picture = S3ClientManager().fetch_presigned_url(document)
        employee_leave_balance = get_employee_total_leave_balance(employee, db)
        completeness_error_message = []
        completeness = calculate_employee_profile_completeness(employee, completeness_error_message)
        response_employee = EmployeeList(
            id=employee.id,
            employee_id=employee.employee_id,
            email=employee.email,
            dob=employee.dob,
            doj=employee.doj,
            dol=employee.dol,
            work_mode=employee.work_mode,
            is_active=employee.is_active,
            is_on_probation=employee.is_on_probation,
            first_name=f"{employee.first_name} {employee.last_name}",
            mobile_no=employee.mobile_no,
            department=department_name.value if department_name and department_name.value else None,
            job_title=employee.job_title,
            reporting_manager=reporting_manager_name,
            reporting_manager_profile_pic=reporting_manager_profile_pic,
            reporting_manager_id=reporting_manager_id,
            profile_picture=profile_picture,
            leave_balance=employee_leave_balance,
            completeness=completeness,
            completeness_message=completeness_error_message[
                0] if completeness_error_message else "Profile is Complete"
        )
        employees_list.append(response_employee)
    return {
        "total_employee_count": employee_count,
        "employee_list": employees_list
    }


@router.post("/", response_model=EmployeeSchema,
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
@check_permissions(permissions="employee-add")
async def create_employee(user_data: EmployeeCreate, db: Session = Depends(get_db),
                          current_user=Depends(get_current_user)):
    is_user_exists_message = check_user_exists(db, user_data)
    if is_user_exists_message:
        raise HTTPException(status_code=400, detail=is_user_exists_message)
    password = user_data.password
    del user_data.password
    if user_data.company:
        company_id = get_company_department_id(db, user_data.company)
    user_data = dict(user_data)
    if user_data.get("company"):
        user_data.update({"company": company_id})
    db_user = Employee(**user_data)
    db_user.set_password(password)

    try:
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        employee_role_data = {
            "employee_id": db_user.id,
            "role_id": 6  # Default role -> User role.
        }
        db_role = EmployeeRoles(**employee_role_data)
        db.add(db_role)
        db.commit()
        db.refresh(db_role)
        email_data = {
            "username": db_user.username,
            "password": password,
            "recipients": [db_user.email, db_user.personal_email],
            "first_name": db_user.first_name
        }
        email_service = EmailSender(email_data)
        msg = email_service.change_password_email()
        email_service.send_email(msg)
    except Exception as e:
        db.rollback()
        print(f"Error creating a new Employee entry. Details: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Unable to create Employee Exception: {str(e)}. Please try again.")
    return db_user


@router.patch("/{employee_id}", response_model=EmployeeSchema,
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
@check_permissions(permissions="employee-edit")
async def update_user(employee_id: str, updated_data: EmployeeUpdate, db: Session = Depends(get_db),
                      current_user=Depends(get_current_user)):
    db_user = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    for field, value in updated_data.dict(exclude_unset=True).items():
        if hasattr(db_user, field):
            setattr(db_user, field, value)

    db.commit()
    db.refresh(db_user)
    return db_user


@router.delete("/{employee_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-delete")
async def delete_user(employee_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_user = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")

    db.delete(db_user)
    db.commit()
    return {"message": f"Employee {employee_id} deleted"}


@router.post("/checkin")
async def employee_check_in(
        background_tasks: BackgroundTasks,
        data: EmployeeCheckInTypeSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_id = current_user[0].id
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=200, detail="Employee not found")

    if data.check_in_type.value == EmployeeCheckInType.OFFICE_CHECK_IN.value:

        company_location = (
            db.query(CompanyGeolocation)
            .join(Company, Company.id == CompanyGeolocation.company_id)   # inner join
            .filter(
                Company.id == employee.company,
                CompanyGeolocation.is_deleted == False
            )
            .all()
        )

        if not company_location:
            raise HTTPException(status_code=404, detail="Company location not found")
        
        for loc in company_location:
            distance = haversine(
                data.latitude,
                data.longitude,
                loc.latitude,
                loc.longitude
        )
            
            if distance <= 100:  
                break  
        else:
            raise HTTPException(status_code=400, detail="Invalid location")

    today_date = datetime.now(indian_timezone).date()
    existing_attendance = db.query(EmployeeAttendance) \
        .filter(EmployeeAttendance.employees_id == employee_id) \
        .filter(func.date(EmployeeAttendance.attendance_date) == today_date) \
        .first()
    if not existing_attendance and data.check_in_type.value == EmployeeCheckInType.WFH_CHECK_IN.value:
        employee_wfh_count = db.query(WFHCheckInLog).filter(
            WFHCheckInLog.employee_id == employee_id,
            WFHCheckInLog.date >= datetime.now().date().replace(day=1),
            WFHCheckInLog.date <= datetime.now().date()
        ).count()
        if employee_wfh_count >= (employee.allowed_wfh_day or 0):
            raise HTTPException(
                status_code=400,
                detail="expired_allocated_wfh"
            )
    try:
        try:
            if not existing_attendance:
                employee_leave = db.query(EmployeeLeaves).filter(
                    EmployeeLeaves.employees_id == employee_id,
                    EmployeeLeaves.is_deleted == False,
                    func.date(EmployeeLeaves.start_date) == today_date
                ).first()
                is_half_day = True \
                    if (employee_leave and (
                        employee_leave.is_first_half_leave or employee_leave.is_second_half_leave)) else False
                checkin = EmployeeAttendance(
                    check_in=datetime.now(indian_timezone),
                    attendance_date=datetime.now(indian_timezone).date(),
                    employees_id=employee_id,
                    is_half_day=is_half_day,
                    check_in_type=data.check_in_type,
                    created_by=employee_id
                )
                if data.check_in_type.value == EmployeeCheckInType.WFH_CHECK_IN.value:
                    wfh_log = WFHCheckInLog(
                        employee_id=employee_id,
                        date=today_date,
                        type="WFH"
                    )
                    db.add(wfh_log)
                db.add(checkin)
                db.commit()
                db.refresh(checkin)
            elif not existing_attendance.check_out:
                return {
                    "message": "Already checked in"
                }
            else:
                existing_attendance.check_out = None
                db.commit()
                db.refresh(existing_attendance)
        except IntegrityError as e:
            db.rollback()
            if "duplicate key value violates unique constraint" in str(e):
                raise HTTPException(status_code=400, detail="Duplicate value error")
            else:
                raise HTTPException(status_code=500, detail="Database error")
        return {
            "message": "Check-in successful"
        }
    except Exception as e:
        return HTTPException(status_code=500, detail=e)


@router.post("/checkout")
async def employee_check_out(background_tasks: BackgroundTasks, db: Session = Depends(get_db),
                             current_user=Depends(get_current_user)):
    employee_id = current_user[0].id
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    latest_checkin = db.query(EmployeeAttendance) \
        .filter(EmployeeAttendance.employees_id == employee_id) \
        .order_by(EmployeeAttendance.attendance_date.desc()) \
        .first()

    if not latest_checkin:
        raise HTTPException(status_code=00, detail="Employee hasn't checked in yet")
    if latest_checkin.check_out:
        raise HTTPException(status_code=200, detail="Employee already checked out.")
    try:
        latest_checkin.check_out = datetime.now(indian_timezone)
        latest_checkin.updated_by = employee_id
        db.commit()
        db.refresh(latest_checkin)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database error")

    return {
        "message": "Check-out successful"
    }


@router.post("/leave_type/", response_model=LeaveTypesSchema,
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
# @check_permissions(permissions="leave-add")
async def create_leave_type(leave_type: LeaveTypesBaseSchema, db: Session = Depends(get_db),
                               current_user=Depends(get_current_user)):
    workflow_id = leave_type.leave_policy.workflow_id
    if workflow_id is not None:
        workflow = db.query(Workflows).filter(Workflows.id == workflow_id).first()
        if workflow is None:
            raise HTTPException(status_code=400, detail="Invalid workflow_id")
    new_leave_type = EmployeeLeavesType(
        company_id = leave_type.company_id,
        name = leave_type.name,
        info = leave_type.info,
        code = leave_type.code,
        is_paid = leave_type.is_paid,
        allocation_type = leave_type.allocation_type,
        allocation_value = leave_type.allocation_value,
        accrual_type = leave_type.accrual_type,
        carry_forward_allowed = leave_type.carry_forward_allowed,
        carry_forward_max = leave_type.carry_forward_max,
        encashment_allowed = leave_type.encashment_allowed,
        encashment_rule = leave_type.encashment_rule,
        category = leave_type.category.value,
        is_active = True
    )
    db.add(new_leave_type)
    db.flush()
    new_leave_policy = LeavePolicy(
        leave_type_id = new_leave_type.id,
        company_id = new_leave_type.company_id,
        allow_probation = leave_type.leave_policy.allow_probation,
        allow_confirmed = leave_type.leave_policy.allow_confirmed,
        allow_contract = leave_type.leave_policy.allow_contract,
        allow_intern = leave_type.leave_policy.allow_intern,
        approval_required = leave_type.leave_policy.approval_required,
        workflow_id = workflow_id
    )
    db.add(new_leave_policy)
    db.commit()
    db.refresh(new_leave_policy)
    return new_leave_type


@router.get("/leave_type/", response_model=list[LeaveTypesSchema])
async def get_leave_balance(
    leave_type_id: int | None = None,
    company_id: int | None = None,
    is_active: bool | None = None,          
    is_paid: bool | None = None,        
    search: str | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1),
    db: Session = Depends(get_db)
):
    query = db.query(EmployeeLeavesType).options(
        joinedload(EmployeeLeavesType.leave_policy) 
    )

    if leave_type_id is not None:
        query = query.filter(EmployeeLeavesType.id == leave_type_id)
    
    if company_id is not None:
        query = query.filter(EmployeeLeavesType.company_id == company_id)

    if is_active is None:
        query = query.filter(EmployeeLeavesType.is_active == True)
    else:
        query = query.filter(EmployeeLeavesType.is_active == is_active)

    if is_paid is not None:
        query = query.filter(EmployeeLeavesType.is_paid == is_paid)

    if search:
        query = query.filter(
            or_(
                EmployeeLeavesType.name.ilike(f"%{search}%"),
                EmployeeLeavesType.code.ilike(f"%{search}%")
            )
        )

    offset = (page - 1) * limit

    leave_types = query.offset(offset).limit(limit).all()

    return leave_types


@router.patch("/leave_type/{leave_type_id}", response_model=LeaveTypesSchema)
async def update_leave_type(leave_type_id: int, leave_type: LeaveTypesUpdateSchema, db: Session = Depends(get_db)):
    db_lb = db.query(EmployeeLeavesType).filter(EmployeeLeavesType.id == leave_type_id).first()
    if db_lb is None:
        raise HTTPException(status_code=404, detail="Leave type not found")
    update_data = leave_type.dict(exclude_unset=True)
    for field, value in update_data.items():
        if field == "leave_policy":
            continue
        if isinstance(value, Enum):
            value = value.value
        setattr(db_lb, field, value)
    if "leave_policy" in update_data:
        policy_data = update_data["leave_policy"]
        if "workflow_id" in policy_data:
            workflow = db.query(Workflows).filter(Workflows.id == policy_data["workflow_id"]).first()
        if workflow is None:
            raise HTTPException(status_code=400, detail="Invalid workflow_id")

        db_policy = db.query(LeavePolicy).filter(LeavePolicy.leave_type_id == leave_type_id).first()
        if db_policy:
            for key, value in policy_data.items():
                setattr(db_policy, key, value)

    db.commit()
    db.refresh(db_lb)
    return db_lb


@router.delete("/leave_type/{leave_type_id}")
async def delete_leave_type(leave_type_id: int, db: Session = Depends(get_db)):
    db_lb = db.query(EmployeeLeavesType).filter(EmployeeLeavesType.id == leave_type_id).first()
    if db_lb is None:
        raise HTTPException(status_code=404, detail="Leave type not found")

    db_lb.is_active = False
    db.commit()
    db.refresh(db_lb)

    return {"message": "Leave type deleted successfully"}


@router.post("/leave_balance/", response_model=EmployeeLeavesBalanceBaseSchema)
async def create_leave_balance(leave_balance: EmployeeLeavesBalanceBaseSchema, db: Session = Depends(get_db)):
    db_lb = EmployeeLeavesBalance(**leave_balance.dict())
    db.add(db_lb)
    db.commit()
    db.refresh(db_lb)
    return db_lb


@router.get("/leave_balance/", response_model=list[EmployeeLeavesBalanceSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def get_leave_balance(employee_id: str, db: Session = Depends(get_db)):
    try:
        db_lb = db.query(
            EmployeeLeavesBalance.id, EmployeeLeavesType.name,
            func.date(EmployeeLeavesBalance.credit_date).label('date'),
            EmployeeLeavesBalance.balance, EmployeeLeavesBalance.comments).join(
            EmployeeLeavesBalance, EmployeeLeavesType.id == EmployeeLeavesBalance.leave_type).filter(
            EmployeeLeavesBalance.employees_id == employee_id,
            EmployeeLeavesBalance.is_deleted == False
        ).order_by(EmployeeLeavesBalance.credit_date.desc()).all()
        return db_lb
    except Exception as e:
        return {
            "message": f"Unable to fetch details. Exception is {e}"
        }


@router.get("/v2/leave_balance/", response_model=list)
async def get_leave_balance_v2(
        employee_id: Optional[str] = None,
        year: Optional[int] = None,
        leave_type: Optional[int] = None,
        db: Session = Depends(get_db)
):
    try:
        # Build query
        query = db.query(
            Employee.id.label("employee_id"),
            Employee.first_name,
            Employee.last_name,
            EmployeeLeavesBalance.leave_type,
            EmployeeLeavesType.name.label("leave_type_name"),
            extract("year", EmployeeLeavesBalance.credit_date).label("year"),
            extract("month", EmployeeLeavesBalance.credit_date).label("month"),
            func.sum(EmployeeLeavesBalance.balance).label("leave_balance")
        ).join(
            EmployeeLeavesBalance, EmployeeLeavesBalance.employees_id == Employee.id
        ).join(
            EmployeeLeavesType, EmployeeLeavesBalance.leave_type == EmployeeLeavesType.id
        ).filter(
            EmployeeLeavesBalance.is_deleted == False
        )

        # Optional filters
        if employee_id:
            query = query.filter(Employee.id == employee_id)
        if year:
            query = query.filter(extract("year", EmployeeLeavesBalance.credit_date) == year)
        if leave_type:
            query = query.filter(EmployeeLeavesBalance.leave_type == leave_type)

        # Grouping and sorting
        query = query.group_by(
            Employee.id,
            Employee.first_name,
            Employee.last_name,
            EmployeeLeavesBalance.leave_type,
            EmployeeLeavesType.name,
            extract("year", EmployeeLeavesBalance.credit_date),
            extract("month", EmployeeLeavesBalance.credit_date)
        ).order_by(
            Employee.id,
            extract("year", EmployeeLeavesBalance.credit_date),
            extract("month", EmployeeLeavesBalance.credit_date)
        )

        results = query.all()

        # Group data by employee
        employee_map = defaultdict(lambda: {
            "employee_id": "",
            "first_name": "",
            "last_name": "",
            "leaves": []
        })

        for row in results:
            emp_id = row.employee_id
            employee_map[emp_id]["employee_id"] = emp_id
            employee_map[emp_id]["first_name"] = row.first_name
            employee_map[emp_id]["last_name"] = row.last_name
            employee_map[emp_id]["leaves"].append({
                "month": month_name[int(row.month)],
                "year": int(row.year),
                "leave_type": row.leave_type,
                "leave_type_name": row.leave_type_name,
                "leave_balance": float(row.leave_balance or 0.0)
            })

        return list(employee_map.values())

    except Exception as e:
        return {
            "message": f"Unable to fetch leave balance summary. Exception is {str(e)}"
        }


@router.patch("/leave_balance/{leave_balance_id}", response_model=EmployeeLeavesBalanceBaseSchema,
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
async def update_leave_balance(leave_balance_id: int, leave_balance: EmployeeLeavesBalanceBaseSchema,
                               db: Session = Depends(get_db)):
    db_lb = db.query(EmployeeLeavesBalance).filter(EmployeeLeavesBalance.id == leave_balance_id).first()
    for field, value in leave_balance.dict(exclude_unset=True).items():
        setattr(db_lb, field, value)

    db.commit()
    db.refresh(db_lb)
    return db_lb


@router.delete("/leave_balance/{leave_balance_id}",
               dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
               )
async def delete_leave_type(leave_balance_id: int, db: Session = Depends(get_db)):
    db_lb = db.query(EmployeeLeavesBalance).filter(EmployeeLeavesBalance.id == leave_balance_id).first()
    if db_lb is None:
        raise HTTPException(status_code=200, detail="Leave balance not found")
    try:
        db.delete(db_lb)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to delete the record.")
    return {
        "message": "Deleted Successfully."
    }


@router.get("/leave-balance", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-view")
async def get_employee_leave_balance(employee_id: str, db: Session = Depends(get_db),
                                     current_user=Depends(get_current_user)):
    employee_obj = db.query(Employee).filter(Employee.id == employee_id, Employee.is_active == True).first()
    employee_leaves = (
        db.query(EmployeeLeavesType.name, func.sum(EmployeeLeavesBalance.balance).label('total_balance'))
        .join(EmployeeLeavesBalance, EmployeeLeavesType.id == EmployeeLeavesBalance.leave_type)
        .filter(EmployeeLeavesBalance.employees_id == employee_id, EmployeeLeavesBalance.is_deleted == False)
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

    if employee_obj.is_on_probation:
        total_leaves = casual_leave_balance + sick_leave_balance
    else:
        total_leaves = casual_leave_balance + sick_leave_balance + lwp_count
        casual_leave_balance = casual_leave_balance + lwp_count

    employee_balance_leave_data = [
        {'Casual Leave': casual_leave_balance if casual_leave_balance >= 0 else 0},
        {'Sick Leave': sick_leave_balance if sick_leave_balance >= 0 else 0},
        {'Total Balance': total_leaves if total_leaves >= 0 else 0}
    ]

    return employee_balance_leave_data


@router.get("/leave/", response_model=list[EmployeeLeavesSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="leave-view")
async def get_leaves(employee_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    try:
        results = (
            db.query(
                EmployeeLeaves.id,
                EmployeeLeaves.employees_id,
                EmployeeLeaves.leave_status,
                EmployeeLeavesType.name.label('leave_type'),
                EmployeeLeaves.leave_reason,
                EmployeeLeaves.start_date,
                EmployeeLeaves.end_date,
                EmployeeLeaves.total_days,
                EmployeeLeaves.is_first_half_leave,
                EmployeeLeaves.is_second_half_leave,
                EmployeeLeaves.created_at,
                case(
                    (and_(EmployeeLeaves.is_approved == True, EmployeeLeaves.approved_by.isnot(None)), 'Approved'),
                    (and_(EmployeeLeaves.is_approved == False, EmployeeLeaves.approved_by.isnot(None)), 'Rejected'),
                    (and_(EmployeeLeaves.is_deleted == True), 'Cancelled'),
                    else_='Pending'
                ).label('is_approved'),
                func.array_agg(EmployeeLeavesComments.comment_by).label('comment_by'),
                func.array_agg(EmployeeLeavesComments.comments).label('comments'),
                func.array_agg(EmployeeLeavesComments.id).label('comment_ids')
            )
            .join(EmployeeLeavesType, EmployeeLeavesType.id == EmployeeLeaves.leave_type)
            .outerjoin(EmployeeLeavesComments, EmployeeLeavesComments.leave_id == EmployeeLeaves.id)
            .filter(EmployeeLeaves.employees_id == employee_id)
            .group_by(EmployeeLeaves.id, EmployeeLeavesType.name, EmployeeLeaves.start_date, EmployeeLeaves.end_date,
                      EmployeeLeaves.leave_status, EmployeeLeaves.leave_reason, )
            .order_by(EmployeeLeaves.start_date.desc())
        ).all()
        processed_results = []
        for result in results:
            leave_data = {
                "id": result.id,
                "employees_id": result.employees_id,
                "leave_status": result.leave_status,
                "leave_type": result.leave_type,
                "leave_reason": result.leave_reason,
                "start_date": result.start_date.date(),
                "end_date": result.end_date.date(),
                "total_days": result.total_days,
                "is_approved": result.is_approved,
                "comments": [],
                "is_first_half_leave": result.is_first_half_leave,
                "is_second_half_leave": result.is_second_half_leave,
                'created_at': result.created_at.date() if result.created_at else None
            }

            # Process comments if available
            for i in range(len(result.comment_ids)):
                comment_data = {
                    "comment_id": result.comment_ids[i],
                    "comment_by": result.comment_by[i],
                    "comments": result.comments[i],
                }
                if result.comment_ids[i] and result.comment_by[i] and result.comments[i]:
                    leave_data["comments"].append(comment_data)
            processed_results.append(leave_data)
        return processed_results
    except Exception as e:
        return {"message": f"Unable to fetch details {e}"}


def workflow_instance_and_approvals(db, record_id, company_id, created_by, module_name=None, workflow_id=None):
    # create workflow instance
    if workflow_id:
        workflow = db.query(Workflows).filter(
                Workflows.company_id == company_id, 
                Workflows.id == workflow_id
                ).first()
    else:
        workflow = db.query(Workflows).filter(
                Workflows.company_id == company_id, 
                Workflows.module_name == module_name
                ).first()
    if not workflow:
        return None
    
    current_step = db.query(WorkflowSteps).filter(WorkflowSteps.workflow_id == workflow.id).order_by(WorkflowSteps.step_order.asc()).first()
    if workflow:
        workflow_instance = WorkflowInstance(
            workflow_id = workflow.id,
            current_step = current_step.id,
            module_name = module_name,
            record_id = record_id,
            created_by = created_by,
            status = WorkflowStepStatusEnum.PENDING.value
        )
        db.add(workflow_instance)
        db.commit()
        db.refresh(workflow_instance)
    
    # create workflow approvals
    # get all workflow steps
    workflow_step = db.query(WorkflowSteps).filter(WorkflowSteps.workflow_id == workflow.id).order_by(WorkflowSteps.step_order).all()
    for step in workflow_step:
        approver_id = None
        print("created_by:", created_by)
        employee = db.query(Employee).filter(Employee.id == created_by).first()
        role_name = step.approver_role.strip().lower()
        if role_name == "manager":
            approver_id = employee.reporting_manager_id if employee else None
            print("Employee:", employee.id)
            print("Manager ID:", employee.reporting_manager_id)
        else:
            approver = (
                db.query(Employee)
                .join(EmployeeRoles, Employee.id == EmployeeRoles.employee_id)
                .join(Roles, Roles.id == EmployeeRoles.role_id)
                .filter(
                    func.lower(Roles.name) == role_name,
                    Employee.company == company_id
                )
                .first() 
            )
            approver_id = approver.id if approver else None
            
        if not approver_id:
            continue
        
        if step.id == current_step.id and step.sla_days is not None:
            approval_expiry = datetime.utcnow() + timedelta(days=step.sla_days)
            approval_status = WorkflowApprovalStatusEnum.ACTIVE.value
        else:
            approval_expiry = None
            approval_status = WorkflowApprovalStatusEnum.INACTIVE.value
        
        approval = WorkflowApprovals(
            workflow_instance_id=workflow_instance.id,
            workflow_steps=step.id,
            approver_id=approver_id,
            due_date=approval_expiry,
            workflow_step_status=WorkflowStepStatusEnum.PENDING.value,
            approval_status=approval_status
        )

        print("Step:", step.id, "Current Step:", current_step.id)   
        db.add(approval)
    db.commit()
        
        # if all steps approved then make instance approve
    auto_approved = db.query(WorkflowApprovals).filter(
        WorkflowApprovals.workflow_instance_id == workflow_instance.id,
        WorkflowApprovals.approval_status == WorkflowStepStatusEnum.APPROVED.value
    ).count()

    total_steps = len(workflow_step)

    if auto_approved == total_steps:
        workflow_instance.status = WorkflowStepStatusEnum.APPROVED.value
        db.commit()


@router.post("/leaves/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="leave-add")
async def post_leaves(leave_request: EmployeeLeavesCreateSchema, db: Session = Depends(get_db),
                      current_user=Depends(get_current_user)):
    if leave_request.start_date > leave_request.end_date:
        raise HTTPException(status_code=200, detail=f"Start date should be less than {leave_request.end_date}")
    user_leave = db.query(EmployeeLeaves).filter(
        EmployeeLeaves.employees_id == leave_request.employees_id,
        EmployeeLeaves.is_deleted == False,
        and_(
            func.cast(EmployeeLeaves.start_date, Date).between(
                leave_request.start_date, leave_request.end_date
            ), func.cast(EmployeeLeaves.end_date, Date).between(
                leave_request.start_date, leave_request.end_date
            ))).first()
    if user_leave:
        raise HTTPException(status_code=200, detail="Leave already applied.")
    
    employee = db.query(Employee).filter(Employee.id == leave_request.employees_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found") 
    
    leave_type = db.query(EmployeeLeavesType).filter(
        EmployeeLeavesType.id == leave_request.leave_type,
        EmployeeLeavesType.company_id == employee.company,
        EmployeeLeavesType.is_active == True
    ).first()

    if not leave_type:
        raise HTTPException(400, "Invalid leave type")
    try:
        total_days = (leave_request.end_date - leave_request.start_date).days + 1
        if leave_request.start_date == leave_request.end_date:
            if leave_request.is_first_half_leave or leave_request.is_second_half_leave:
                total_days = 0.5
        else:
            if leave_request.is_first_half_leave or leave_request.is_second_half_leave:
                total_days -= 0.5
                
        
        policy = db.query(LeavePolicy).filter(
            LeavePolicy.company_id == employee.company,
            LeavePolicy.leave_type_id == leave_request.leave_type
        ).first()      
                
        if policy:
            if employee.employment_type == EmployeeType.PROBATION and not policy.allow_probation:
                raise HTTPException(status_code=400, detail="Leave not allowed for probation employees")

            if employee.employment_type == EmployeeType.FULL_TIME and not policy.allow_confirmed:
                raise HTTPException(status_code=400, detail="Leave not allowed for confirmed employees")

            if employee.employment_type == EmployeeType.CONTRACTUAL_ACTIVE and not policy.allow_contract:
                raise HTTPException(status_code=400, detail="Leave not allowed for contract employees")

            if employee.employment_type == EmployeeType.INTERN and not policy.allow_intern:
                raise HTTPException(status_code=400, detail="Leave not allowed for interns")

        new_leave = EmployeeLeaves(**leave_request.dict(), total_days=total_days, created_at=datetime.now(indian_timezone))
        db.add(new_leave)
        db.commit()
        db.refresh(new_leave)
        
        # leave auto approve for single employee
        total_emp = db.query(Employee).filter(Employee.company == employee.company).count()
        if total_emp == 1:
            new_leave.is_approved = True
            new_leave.updated_at = datetime.now()
            db.commit()
            return {"message": "Leave created and auto-approved (single employee company)"}
        
        # if policy and not policy.approval_required:
        #     new_leave.is_approved = True
        #     new_leave.updated_at = datetime.now(indian_timezone)
        #     db.commit()
        #     return {"message": "Leave applied and auto-approved as per policy"}
        
        # workflow instance
        workflow_instance_and_approvals(
            db=db,
            record_id=new_leave.id,
            company_id=employee.company,
            created_by=current_user[0].id,
            module_name=AllowedWorkflowModuleEnum.LEAVE.value,
            workflow_id=policy.workflow_id
        )

        return {"message": "Leave applied successfully"}
    
    except HTTPException as e:
        raise e 
    except Exception as e:
        print(f"Error updating leaves balance: {e}")
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to Applied leave. Please try again.")


@router.get("/leave/{leave_id}", response_model=EmployeeGetLeaveSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="leave-view")
async def get_leaves(leave_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_lb = (
        db.query(
            EmployeeLeaves.id,
            EmployeeLeaves.employees_id,
            EmployeeLeaves.leave_status,
            EmployeeLeavesType.name.label('leave_type'),
            EmployeeLeaves.leave_reason,
            EmployeeLeaves.start_date,
            EmployeeLeaves.end_date,
            EmployeeLeaves.total_days,
            EmployeeLeaves.created_at,
            EmployeeLeaves.is_first_half_leave,
            EmployeeLeaves.is_second_half_leave,
            (Employee.first_name + " " + Employee.last_name).label("name"),
            Employee.reporting_manager_id.label("supervisor_name"),
            EmployeeLeavesComments.comments, EmployeeLeavesComments.comment_by,
            EmployeeLeavesComments.id.label('comment_id'),
            case(
                (EmployeeLeaves.is_approved == True, 'Approved'),
                (and_(EmployeeLeaves.is_approved == False, EmployeeLeaves.approved_by.isnot(None)), 'Rejected'),
                else_='Pending'
            ).label('is_approved')
        )
        .join(EmployeeLeavesType, EmployeeLeavesType.id == EmployeeLeaves.leave_type)
        .join(Employee, Employee.id == EmployeeLeaves.employees_id)
        .outerjoin(EmployeeLeavesComments, EmployeeLeavesComments.leave_id == EmployeeLeaves.id)
        .filter(EmployeeLeaves.id == leave_id)
    ).first()
    reporting_manager_name = None
    if db_lb.supervisor_name:
        reporting_manager_name = db.query(Employee.first_name, Employee.last_name).filter(
            Employee.id == db_lb.supervisor_name
        ).first()
        reporting_manager_name = reporting_manager_name.first_name + " " + reporting_manager_name.last_name
    leave_data = EmployeeGetLeaveSchema(
        id=db_lb.id,
        name=db_lb.name,
        employees_id=db_lb.employees_id,
        leave_status=db_lb.leave_status,
        leave_type=db_lb.leave_type,
        leave_reason=db_lb.leave_reason,
        start_date=db_lb.start_date.date(),
        end_date=db_lb.end_date.date(),
        total_days=db_lb.total_days,
        is_approved=db_lb.is_approved,
        comments=db_lb.comments,
        comment_by=db_lb.comment_by,
        comment_id=db_lb.comment_id,
        is_first_half_leave=db_lb.is_first_half_leave,
        is_second_half_leave=db_lb.is_second_half_leave,
        supervisor_name=reporting_manager_name,
        created_at=db_lb.created_at.date()
    )
    return leave_data


@router.patch("/leave/{leave_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="leave-edit")
async def patch_leaves(leave_id: int, leave_request: EmployeeLeavesUpdateSchema, db: Session = Depends(get_db),
                       current_user=Depends(get_current_user)):
    db_leaves = db.query(EmployeeLeaves).get(leave_id)
    if not db_leaves:
        raise HTTPException(status_code=200, detail="leave not found")
    try:
        for key, value in leave_request.dict().items():
            if value is not None:
                setattr(db_leaves, key, value)
        db.commit()
        db.refresh(db_leaves)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to fetch details. Please contact administration")
    return {
        "message": "Updated Successfully."
    }


@router.delete("/leave/{leave_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="leave-delete")
async def delete_leaves(leave_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_leaves = db.query(EmployeeLeaves).filter(EmployeeLeaves.id == leave_id).first()
    if not db_leaves:
        raise HTTPException(status_code=200, detail="leave not found")
    try:
        db_leaves.is_deleted = True
        db.commit()
        db.refresh(db_leaves)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to fetch details. Please contact administration")
    return {
        "message": "Deleted successfully"
    }


@router.get("/monthly_attendance/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="attendance-view")
async def get_monthly_attendance(employee_id: str, month: int, year: int, db: Session = Depends(get_db),
                                 current_user=Depends(get_current_user)):
    employee_user = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee_user:
        raise HTTPException(status_code=200, detail="Employee not found.")

    first_day_of_month = datetime(year, month, 1)
    last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    today_date = datetime.now(indian_timezone)
    current_year = today_date.year
    current_month = today_date.month

    if (year > current_year) or (year == current_year and month > current_month):
        raise HTTPException(status_code=200, detail="Please choose a date on or before the current month and year.")

    employee_records_data = []

    # Collect all employee attendance/leave/holiday data
    get_employee_attendance_data(db, employee_records_data, first_day_of_month, last_day_of_month, employee_id)
    get_employee_leave_list(db, employee_records_data, first_day_of_month, last_day_of_month, employee_id)
    get_holiday_details_list(db, employee_records_data, first_day_of_month, last_day_of_month)
    get_week_off_list(employee_records_data, first_day_of_month, last_day_of_month)
    get_current_month_all_date(
        employee_records_data, today_date.date(), first_day_of_month.date(), last_day_of_month.date())

    # Fetch planned leaves for the employee
    planned_leaves = db.query(EmployeeLeaves).filter(
        EmployeeLeaves.employees_id == employee_id,
        EmployeeLeaves.is_deleted == False,
        EmployeeLeaves.start_date <= last_day_of_month,
        EmployeeLeaves.end_date >= first_day_of_month
    ).all()

    # Fetch leave balance activity
    leave_balances = db.query(EmployeeLeavesBalance).filter(
        EmployeeLeavesBalance.employees_id == employee_id,
        EmployeeLeavesBalance.is_deleted == False,
        EmployeeLeavesBalance.credit_date >= first_day_of_month,
        EmployeeLeavesBalance.credit_date <= last_day_of_month
    ).all()

    # Index leave balances by date
    leave_balance_by_date = {}
    for balance in leave_balances:
        date_key = balance.credit_date.date()
        if date_key not in leave_balance_by_date:
            leave_balance_by_date[date_key] = []
        leave_balance_by_date[date_key].append({
            "type_id": balance.leave_type,
            "balance": balance.balance,
            "comment": balance.comments
        })

    # Mark planned leave on the employee_records_data
    for record in employee_records_data:
        record_date = record["date"]
        for leave in planned_leaves:
            if leave.start_date.date() <= record_date <= leave.end_date.date():
                record["planned_leave"] = {
                    "status": leave.leave_status,
                    "reason": leave.leave_reason,
                    "type_id": leave.leave_type,
                    "is_first_half": leave.is_first_half_leave,
                    "is_second_half": leave.is_second_half_leave
                }
                break  # No need to check further once marked

            # Add leave balance activity if applicable
        if record_date in leave_balance_by_date:
            record["leave_balance_activity"] = leave_balance_by_date[record_date]

    return {
        "name": employee_user.first_name + " " + employee_user.last_name,
        "data": sorted(employee_records_data, key=lambda x: x["date"])
    }


@router.get("/checkin/status")
async def employee_check_in_status(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    employee_id = current_user[0].id
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    if employee.work_mode and employee.work_mode.value == EmployeeWorkModeEnum.REMOTE.value:
        allowed_check_in = [EmployeeCheckInType.REMOTE_CHECK_IN, EmployeeCheckInType.SL]
    else:
        allowed_check_in = [EmployeeCheckInType.OFFICE_CHECK_IN, EmployeeCheckInType.WFH_CHECK_IN,
                            EmployeeCheckInType.SL]

    today_date = datetime.now(indian_timezone).date()
    existing_attendance = db.query(EmployeeAttendance) \
        .filter(EmployeeAttendance.employees_id == employee_id) \
        .filter(func.date(EmployeeAttendance.attendance_date) == today_date) \
        .first()

    checkout_status = True if existing_attendance and existing_attendance.check_out else False
    check_in_type = None
    if existing_attendance:
        if existing_attendance.check_in_type == EmployeeCheckInType.WFH_CHECK_IN:
            check_in_type = "WFH"
        else:
            check_in_type = existing_attendance.check_in_type
    if checkout_status:
        return {
            "message": "Employee checked out.",
            "allowed_check_in": allowed_check_in,
            "checked_in_type": None
        }
    elif existing_attendance:
        return {
            "message": "Already checked in",
            "allowed_check_in": allowed_check_in,
            "checked_in_type": check_in_type
        }
    return {
        "message": "Employee not checked in",
        "allowed_check_in": allowed_check_in,
        "checked_in_type": None

    }


@router.get("/{employee_id}/{action}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-view-all")
async def get_employee_detail(employee_id: str, action: str, db: Session = Depends(get_db),
                              current_user=Depends(get_current_user)):
    employee_details = get_employee_details_with_action(db, employee_id, action)
    if not employee_details:
        return {
            "message": "Employee details not found."
        }
    return employee_details


@router.post("/create/department/{department_name}",
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
async def create_department(department_name: str, db: Session = Depends(get_db)):
    if not department_name:
        return {
            "message": "department_name is required field."
        }
    department_exits = db.query(Department).filter(Department.department == department_name).first()
    if department_exits:
        return {
            "message": f"{department_name} already exists."
        }
    department_dict = {
        "department": department_name,
        "created_at": datetime.now(indian_timezone),
        "updated_at": datetime.now(indian_timezone)
    }
    is_created_department = Department(**department_dict)
    try:
        db.add(is_created_department)
        db.commit()
        db.refresh(is_created_department)
    except IntegrityError as e:
        db.rollback()
        return {
            "message": f"Unable to create {department_name}, Please try again."
        }
    return {
        "message": f"{department_name} created successfully."
    }


@router.get("", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def get_data_by_action(action: str, db: Session = Depends(get_db)):
    response_data = []
    # Validate action parameter
    valid_actions = ["DEPARTMENT", "DESIGNATION"]
    if action.upper() not in valid_actions:
        raise HTTPException(status_code=400, detail="Invalid action. Allowed values: DEPARTMENT, DESIGNATION")

    try:
        if action.upper() == "DEPARTMENT":
            distinct_departments = db.query(Department.id, Department.department).all()
            department_data = [{"id": department.id, "name": department.department} for department in
                               distinct_departments]
            unique_names = set()
            response_data = []
            for item in department_data:
                if item["name"] not in unique_names:
                    unique_names.add(item["name"])
                    response_data.append(item)

        elif action.upper() == "DESIGNATION":
            designation_list = (
                db.query(func.lower(Employee.job_title).label('name_lowercase'), func.count().label('count'))
                .group_by(func.lower(Employee.job_title))
                .all()
            )
            response_data = [{"designation": job_title, "count": count} for job_title, count in designation_list]

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

    return response_data


@router.get("/attendance/list/{attendance_date}",
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="attendance-view-all")
async def get_employee_attendance_list(attendance_date: str,
                                       db: Session = Depends(get_db),
                                       current_user=Depends(get_current_user),
                                       company: Optional[int] = Query(None, description="Add company id"),
                                       search: Optional[str] = Query(None,
                                                                     description="Search by first name or last name in records"),
                                       order: Optional[str] = Query(None,
                                                                    description="Order by asc or desc of first name"),
                                       skip: Optional[int] = Query(None,
                                                                   description="Limit the number of records returned"),
                                       limit: Optional[int] = Query(None,
                                                                    description="Offset the starting point for records"),
                                       department: Optional[List[DepartmentTypeEnum]] = Query(None,
                                                                                              description="Filter employees by their department"),
                                       status: Optional[str] = Query(None,
                                                                     description="Filter employees by Absent/Present")
                                       ):
    attendance_date = datetime.strptime(attendance_date, "%Y-%m-%d")
    today_date = datetime.now(indian_timezone)
    employee_count = db.query(Employee).filter(Employee.is_active == True).all()
    if attendance_date.date() > today_date.date():
        raise HTTPException(status_code=200, detail=f"Please select a date below {attendance_date}")
    employee_attendance_list = []
    employee_id_list = []
    if order:
        if order.lower() not in ORDER_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid value for order parameter")
    get_employee_present_list(db, attendance_date, employee_attendance_list, employee_id_list, search, order, skip,
                              limit, department, company)
    get_employee_leave_data(db, attendance_date, employee_attendance_list, employee_id_list, search, order, skip, limit,
                            department, company)
    get_employee_absent_list(db, employee_attendance_list, employee_id_list, search, order, skip, limit, department,
                             company)

    if status:
        final_attendance_list = [employee for employee in employee_attendance_list if
                                 employee['status'].lower() == status.lower()]
    else:
        final_attendance_list = employee_attendance_list

    return {
        "total_employee_count": len(employee_attendance_list),
        "employee_attendance_list": final_attendance_list
    }


@router.post("/attendance", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="attendance-edit-all")
async def update_or_insert_employee_attendance(
        attendance_data: EmployeeAttendanceSchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    employee_id = current_user[0].id
    if employee_id == attendance_data.employee_id:
        raise HTTPException(status_code=200, detail="You can't edit own details.")
    current_date = datetime.now(indian_timezone).date()
    start_date = attendance_data.start_date.date()
    if start_date > current_date:
        raise HTTPException(status_code=200, detail=f"Please select a date below {start_date}")
    end_date = attendance_data.end_date.date()
    if end_date > current_date:
        raise HTTPException(status_code=200, detail=f"Please select a date below {end_date}")
    is_success = None
    if attendance_data.attendance_type.upper() == "PRESENT" and \
            (attendance_data.is_first_half_leave or attendance_data.is_second_half_leave):
        is_success = update_employee_present_half_day(db, attendance_data, current_user[0])
    elif attendance_data.attendance_type.upper() == "PRESENT" and not attendance_data.is_on_working_week_off:
        is_success = insert_employee_attendance(db, attendance_data, current_user[0])
    elif attendance_data.attendance_type.upper() == "ABSENT":
        is_success = update_employee_attendance(db, attendance_data)
    elif attendance_data.is_on_working_week_off:
        is_success = update_employee_present_on_week_off(db, attendance_data, current_user[0])

    if not is_success:
        raise HTTPException(status_code=200, detail="Unable to perform action. Try again.")
    return {
        "message": "Successfully"
    }


@router.post("/bank_details", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-edit")
async def update_or_insert_employee_bank_details(
        bank_data: EmployeeBankDetailSchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    existing_bank_account = None
    if bank_data.number:
        existing_bank_account = db.query(EmployeeBankDetail).filter(
            EmployeeBankDetail.number == bank_data.number
        ).first()
    if existing_bank_account:
        raise HTTPException(status_code=200, detail="Bank account number already exists.")

    try:
        employee_bank_account = (
            db.query(EmployeeBankDetail)
            .filter(EmployeeBankDetail.employee_id == bank_data.employee_id)
            .first()
        )
        if not employee_bank_account:
            employee_bank_account = EmployeeBankDetail(**bank_data.dict())
            db.add(employee_bank_account)
        else:
            for attr, value in bank_data.dict().items():
                if value:
                    setattr(employee_bank_account, attr, value)
            employee_bank_account.updated_at = datetime.now(indian_timezone)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Please try again later.")

    return {"message": "Successfully."}


@router.post("/email_account", response_model=EmployeeEmailAccountResponseSchema,
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-edit")
async def create_employee_email_account(
        payload: EmployeeEmailAccountPostSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee does not exist")

    existing_account = db.query(EmployeeEmailAccount).filter(EmployeeEmailAccount.employee_id == payload.employee_id).first()
    if existing_account:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email account already exists")

    email_account = EmployeeEmailAccount(**payload.dict())
    db.add(email_account)
    db.commit()
    db.refresh(email_account)
    return email_account


@router.get("/email_account", response_model=EmployeeEmailAccountResponseSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-view")
async def get_employee_email_account(
        employee_id: str = Query(...),
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    email_account = db.query(EmployeeEmailAccount).filter(EmployeeEmailAccount.employee_id == employee_id).first()
    if not email_account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email account not found")
    return email_account


@router.patch("/email_account/{account_id}", response_model=EmployeeEmailAccountResponseSchema,
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-edit")
async def update_employee_email_account(
        account_id: int,
        payload: EmployeeEmailAccountUpdateSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    email_account = db.query(EmployeeEmailAccount).filter(EmployeeEmailAccount.id == account_id).first()
    if not email_account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email account not found")

    update_data = payload.dict(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No values are provided")

    for key, value in update_data.items():
        setattr(email_account, key, value)

    db.add(email_account)
    db.commit()
    db.refresh(email_account)
    return email_account


@router.delete("/email_account/{account_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="employee-edit")
async def delete_employee_email_account(
        account_id: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    email_account = db.query(EmployeeEmailAccount).filter(EmployeeEmailAccount.id == account_id).first()
    if not email_account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email account not found")

    db.delete(email_account)
    db.commit()

    return {
        "message": "Email account deleted successfully"
    }


@router.patch("/personal_details/{employee_id}",
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
@check_permissions(permissions="employee-edit")
async def update_employee_personal_details(
        employee_id: str, employee_data: EmployeeUpdatePersonalSchema, db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    existing_employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not existing_employee:
        raise HTTPException(status_code=200, detail="Employee does not exists.")
    is_updated = create_or_update_employee_address(db, employee_id, employee_data)
    if not is_updated:
        raise HTTPException(status_code=200, detail="Address not updated please try again.")
    try:
        del employee_data.current_address
        del employee_data.permanent_address
        for attr, value in employee_data.dict().items():
            if value:
                setattr(existing_employee, attr, value)
        existing_employee.updated_at = datetime.now(indian_timezone)
        db.commit()
        db.refresh(existing_employee)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to update the details. Please try again.")
    return {
        "message": "Successfully."
    }


@router.patch("/professional_details/{employee_id}",
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
@check_permissions(permissions="employee-edit")
async def update_employee_professional_details(
        employee_id: str,
        employee_data: EmployeeUpdateProfessionalSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_role_user = None
    existing_user = db.query(Employee).filter(Employee.id == employee_id).first()
    if not existing_user:
        raise HTTPException(status_code=200, detail="Employee does not exists.")
    if employee_data.employee_id:
        is_exists_employee_id = db.query(Employee).filter(Employee.employee_id == employee_data.employee_id).first()
        if is_exists_employee_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Employee_id already exists.")
    employee_roles = db.query(EmployeeRoles).filter(
        EmployeeRoles.employee_id == employee_id
    ).first()
    if employee_data.role_id and employee_roles:
        employee_roles.role_id = employee_data.role_id
    elif employee_data.role_id and not employee_roles:
        employee_role_data = {
            "employee_id": existing_user.id,
            "role_id": employee_data.role_id
        }
        employee_role_user = EmployeeRoles(**employee_role_data)
    del employee_data.role_id

    filtered_employee_data = {key: value for key, value in employee_data if value is not None}
    for attr, value in filtered_employee_data.items():
        setattr(existing_user, attr, value)
    try:
        existing_user.updated_at = datetime.now(indian_timezone)
        if employee_role_user:
            db.add(employee_role_user)
        db.commit()
        db.refresh(existing_user)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to update. Please try again.")
    return {
        "message": "Updated successfully."
    }


@router.get("/leave/comments/{leave_id}", response_model=list[EmployeeLeaveCommentSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def get_leave_comments(leave_id: int, db: Session = Depends(get_db)):
    leave_comments = db.query(EmployeeLeavesComments).filter(
        EmployeeLeavesComments.leave_id == leave_id
    ).order_by(EmployeeLeavesComments.id.desc()).all()
    return leave_comments


@router.post("/leave/comments", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def add_comments_on_leave(leave_data: EmployeeInsertLeaveComments, db: Session = Depends(get_db)):
    leave_comments = EmployeeLeavesComments(**leave_data.dict())
    leave_comments.created_at = datetime.now(indian_timezone)
    leave_comments.updated_at = datetime.now(indian_timezone)
    try:
        db.add(leave_comments)
        db.commit()
        db.refresh(leave_comments)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Please try again.")

    return {
        "message": "Added Successfully."
    }


@router.patch("leave/comments/{comment_id}",
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
async def update_leave_comments(
        comment_id: int, comments_data: EmployeeUpdateLeaveComments, db: Session = Depends(get_db)
):
    leave_comments = db.query(EmployeeLeavesComments).filter(EmployeeLeavesComments.id == comment_id).first()
    if not leave_comments:
        raise HTTPException(status_code=200, detail="Comments not found.")
    try:
        for attr, value in comments_data:
            if value:
                setattr(leave_comments, attr, value)
        leave_comments.updated_at = datetime.now(indian_timezone)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Please try again.")
    return {
        "message": "Updated successfully."
    }


@router.get("/teams/leaves/", response_model=list[EmployeeTeamLeaveSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="leave-view-team")
async def get_teams_leave(
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user),
        search: Optional[str] = Query(None, description="Search by first name or last name in the records"),
):
    user_role = db.query(EmployeeRoles).filter(EmployeeRoles.employee_id == current_user[0].id).first()

    if user_role.role_id == 5:
        results = (
            db.query(
                EmployeeLeaves.id.label('leave_id'),
                func.array_agg(Employee.id).label('id'),
                Employee.employee_id.label("employee_id"),
                Employee.first_name,
                Employee.last_name,
                EmployeeLeavesType.name,
                EmployeeLeaves.start_date,
                EmployeeLeaves.end_date,
                EmployeeLeaves.total_days.label('total_days'),
                EmployeeLeaves.created_at,
                Department.department,
                case(
                    (func.bool_and(EmployeeLeaves.is_approved), 'Approved'),
                    (func.bool_and(and_(EmployeeLeaves.is_approved == False, EmployeeLeaves.approved_by.isnot(None))),
                     'Rejected'),
                    else_='Pending'
                ).label('is_approved'),
                func.array_agg(EmployeeLeavesComments.comment_by).label('comment_by'),
                func.array_agg(EmployeeLeavesComments.comments).label('comments'),
                func.array_agg(EmployeeLeavesComments.id).label('comment_ids')
            )
            .join(EmployeeLeaves, Employee.id == EmployeeLeaves.employees_id)
            .join(EmployeeLeavesType, EmployeeLeaves.leave_type == EmployeeLeavesType.id)
            .join(Department, Department.id == Employee.department_id)
            .outerjoin(EmployeeLeavesComments, EmployeeLeavesComments.leave_id == EmployeeLeaves.id)
            .group_by(EmployeeLeaves.id, EmployeeLeavesType.name, EmployeeLeaves.start_date, EmployeeLeaves.end_date,
                      Department.department, Employee.first_name, Employee.last_name, Employee.employee_id)
            .order_by(EmployeeLeaves.start_date.desc())
        )
    else:
        results = (
            db.query(
                EmployeeLeaves.id.label('leave_id'),
                func.array_agg(Employee.id).label('id'),
                Employee.employee_id.label("employee_id"),
                Employee.first_name,
                Employee.last_name,
                EmployeeLeavesType.name,
                EmployeeLeaves.start_date,
                EmployeeLeaves.end_date,
                EmployeeLeaves.total_days.label('total_days'),
                EmployeeLeaves.created_at,
                Department.department,
                case(
                    (func.bool_and(EmployeeLeaves.is_approved), 'Approved'),
                    (func.bool_and(and_(EmployeeLeaves.is_approved == False, EmployeeLeaves.approved_by.isnot(None))),
                     'Rejected'),
                    else_='Pending'
                ).label('is_approved'),
                func.array_agg(EmployeeLeavesComments.comment_by).label('comment_by'),
                func.array_agg(EmployeeLeavesComments.comments).label('comments'),
                func.array_agg(EmployeeLeavesComments.id).label('comment_ids')
            )
            .join(EmployeeLeaves, Employee.id == EmployeeLeaves.employees_id)
            .join(EmployeeLeavesType, EmployeeLeaves.leave_type == EmployeeLeavesType.id)
            .join(Department, Department.id == Employee.department_id)
            .outerjoin(EmployeeLeavesComments, EmployeeLeavesComments.leave_id == EmployeeLeaves.id)
            .filter(Employee.reporting_manager_id == current_user[0].id)
            .group_by(EmployeeLeaves.id, EmployeeLeavesType.name, EmployeeLeaves.start_date, EmployeeLeaves.end_date,
                      Department.department, Employee.first_name, Employee.last_name, Employee.employee_id)
            .order_by(EmployeeLeaves.start_date.desc())
        )

    if search:
        results = results.filter(
            or_(Employee.first_name.ilike(f"%{search}%"), Employee.last_name.ilike(f"%{search}%")))

    results = results.all()

    # Process the query results and structure them using the EmployeeTeamLeaveSchema
    processed_results = []
    for result in results:
        leave_data = {
            "leave_id": result.leave_id,
            "id": result.id[0],
            "employee_id": result.employee_id,
            "first_name": result.first_name,
            "last_name": result.last_name,
            "name": result.name,
            "start_date": result.start_date,
            "end_date": result.end_date,
            "total_days": result.total_days,
            "department": result.department,
            "is_approved": result.is_approved,
            'created_at': result.created_at.date() if result.created_at else None,
            "comments": []
        }

        # Process comments if available
        for i in range(len(result.comment_ids)):
            comment_data = {
                "comment_id": result.comment_ids[i],
                "comment_by": result.comment_by[i],
                "comments": result.comments[i],
            }
            if result.comment_ids[i] and result.comment_by[i] and result.comments[i]:
                leave_data["comments"].append(comment_data)

        processed_results.append(leave_data)

    return processed_results


@router.patch("/leave/approved/{leave_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="leave-edit-all")
async def approved_employee_leaves(
        leave_id: int, is_approved: bool, comments: str,
        db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    employee_leave = db.query(EmployeeLeaves).filter(
        EmployeeLeaves.id == leave_id
    ).first()
    if not employee_leave:
        raise HTTPException(status_code=200, detail="Leave not found.")
    try:
        comments_data = {
            "leave_id": leave_id,
            "comment_by": current_user[0].id,
            "comments": comments,
            "created_at": datetime.now(indian_timezone),
            "updated_at": datetime.now(indian_timezone)
        }
        db_comments = EmployeeLeavesComments(**comments_data)
        db.add(db_comments)
        employee_leave.is_approved = is_approved
        employee_leave.approved_by = current_user[0].id
        employee_leave.updated_at = datetime.now(indian_timezone)
        db.commit()
        db.refresh(employee_leave)
        db.refresh(db_comments)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to approved leave. Please try again later.")

    return {
        "message": "Updated Successfully."
    }


@router.post("/roles/",
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
async def create_role(role: RolesCreateSchema, db: Session = Depends(get_db)):
    existing_role = db.query(Roles).filter(func.upper(Roles.name) == role.name.upper()).first()
    if existing_role:
        raise HTTPException(status_code=200, detail=f"{role.name} already exists.")
    permission_list = []
    try:
        db_role = Roles(**role.dict())
        db.add(db_role)
        db.flush()
        db_resource = db.query(Resource).all()
        for resource in db_resource:
            permission_data = {"name": resource.name, "role_id": db_role.id, "resource_id": resource.id,
                               "add": False, "view": False, "view_all": False, "view_team": False, "edit": False,
                               "edit_all": False, "edit_team": False, "delete": False, "delete_all": False,
                               "delete_team": False, "allow_sensitive": False
                               }
            db_permission = Permission(**permission_data)
            permission_list.append(db_permission)
        db.bulk_save_objects(permission_list)
        db.commit()
        db.refresh(db_role)
        return db_role
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=200, detail=f"Unable to create. Please try again later {str(e)}.")


@router.get("/roles/", response_model=list[RolesSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_roles(db: Session = Depends(get_db)):
    roles = (db.query(Roles.id, Roles.name, func.count(EmployeeRoles.employee_id).label("employee_count"))
             .outerjoin(EmployeeRoles, Roles.id == EmployeeRoles.role_id).group_by(Roles.id, Roles.name).all())

    return roles


@router.patch("/roles/", response_model=RolesSchema,
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
async def update_roles(role_id: int, role: RolesCreateSchema, db: Session = Depends(get_db)):
    existing_role = db.query(Roles).filter(Roles.id == role_id).first()
    if not existing_role:
        raise HTTPException(status_code=200, detail="Role does not exists.")
    try:
        existing_role.name = role.name
        db.commit()
        db.refresh(existing_role)
        return existing_role
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to update the role. Please try again later")


@router.delete("/roles/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def delete_roles(roles_id: int, db: Session = Depends(get_db)):
    try:
        db_role = db.query(Roles).filter(Roles.id == roles_id).first()
        db_permissions = db.query(Permission).filter(Permission.role_id == roles_id).all()
        for permission in db_permissions:
            db.delete(permission)
        db.delete(db_role)
        db.commit()
        return {
            "message": "Deleted Successfully."
        }
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to delete please try again.")


@router.post("/resources/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def create_resource(resource: ResourceCreateSchema, db: Session = Depends(get_db)):
    try:
        db_resource = Resource(**resource.dict())
        db.add(db_resource)
        db.commit()
        db.refresh(db_resource)
        role_list = db.query(Roles).all()
        permission_list = []
        for role in role_list:
            if role.id == 1:
                permission_data = {"name": resource.name, "role_id": role.id, "resource_id": db_resource.id,
                                   "add": True, "view": True, "view_all": True, "view_team": True, "edit": True,
                                   "edit_all": True, "edit_team": True, "delete": True, "delete_all": True,
                                   "delete_team": True, "allow_sensitive": True}
            else:
                permission_data = {"name": resource.name, "role_id": role.id, "resource_id": db_resource.id,
                                   "add": False, "view": False, "view_all": False, "view_team": False, "edit": False,
                                   "edit_all": False, "edit_team": False, "delete": False, "delete_all": False,
                                   "delete_team": False, "allow_sensitive": False}

            db_permission = Permission(**permission_data)
            permission_list.append(db_permission)
        db.bulk_save_objects(permission_list)
        db.commit()
        return {
            "message": "Created successfully."
        }
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to create. Please try again later.")


@router.get("/resources/", response_model=ResourceSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_resource(resource_id: int, db: Session = Depends(get_db)):
    resource = db.query(Resource).filter(Resource.id == resource_id).first()
    if resource is None:
        raise HTTPException(status_code=200, detail="Resource not found")
    return resource


@router.get("/resources", response_model=list[ResourceSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_resources(skip: int = 0, limit: int = 5, db: Session = Depends(get_db)):
    resources = db.query(Resource).offset(skip).limit(limit).all()
    return resources


@router.put("/resources/{resource_id}", response_model=ResourceSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def update_resource(resource_id: int, updated_resource: ResourceSchema, db: Session = Depends(get_db)):
    existing_resource = db.query(Resource).filter(Resource.id == resource_id).first()
    if existing_resource is None:
        raise HTTPException(status_code=200, detail="Resource not found")

    for key, value in updated_resource.dict().items():
        setattr(existing_resource, key, value)
    try:
        db.commit()
        db.refresh(existing_resource)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to update. Please try again later.")
    return existing_resource


@router.delete("/resources/{resource_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
def delete_resource(resource_id: int, db: Session = Depends(get_db)):
    resource = db.query(Resource).filter(Resource.id == resource_id).first()
    if resource is None:
        raise HTTPException(status_code=200, detail="Resource not found")
    try:
        db.delete(resource)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to delete. Please try again later.")
    return {
        "message": "Deleted successfully."
    }


@router.post("/holidays/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="holiday-add")
async def create_holiday(holiday: HolidayCreateSchema, db: Session = Depends(get_db),
                         current_user=Depends(get_current_user)):
    holiday_exists = db.query(Holiday).filter(Holiday.date == holiday.date).first()
    if holiday_exists:
        raise HTTPException(status_code=200, detail=f"{holiday.date} is already exists.")
    try:
        db_holiday = Holiday(**holiday.dict())
        db.add(db_holiday)
        db.commit()
        db.refresh(db_holiday)
        return {
            "message": "Created successfully."
        }
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to create. Please try again later.")


@router.get("/holidays/", response_model=HolidaySchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="holiday-view")
async def read_holiday(holiday_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    holiday = db.query(Holiday).filter(Holiday.id == holiday_id).first()
    if holiday is None:
        raise HTTPException(status_code=200, detail="Holiday not found")
    return holiday


@router.get("/holidays", response_model=list[HolidaySchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="holiday-view")
async def read_holidays(
        skip: Optional[int] = Query(None, description="Limit the number of records returned"),
        limit: Optional[int] = Query(None, description="Offset the starting point for records"),
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    holidays = db.query(Holiday).order_by(Holiday.date.asc()).offset(skip).limit(limit).all()
    return holidays


@router.put("/holidays/{holiday_id}", response_model=HolidaySchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="holiday-edit")
async def update_holiday(holiday_id: int, holiday: HolidaySchema, db: Session = Depends(get_db),
                         current_user=Depends(get_current_user)):
    db_holiday = db.query(Holiday).filter(Holiday.id == holiday_id).first()
    if db_holiday is None:
        raise HTTPException(status_code=200, detail="Holiday not found")
    for key, value in holiday.dict().items():
        setattr(db_holiday, key, value)
    try:
        db.commit()
        db.refresh(db_holiday)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to update. Please try again later.")
    return db_holiday


@router.delete("/holidays/{holiday_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="holiday-delete")
async def delete_holiday(holiday_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    holiday = db.query(Holiday).filter(Holiday.id == holiday_id).first()
    if holiday is None:
        raise HTTPException(status_code=200, detail="Holiday not found")
    try:
        db.delete(holiday)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to delete. Please try again later.")
    return {
        "message": "Deleted successfully."
    }


@router.post("/permissions/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def create_permission(permission: PermissionCreateSchema, db: Session = Depends(get_db),
                            current_user=Depends(get_current_user)):
    try:
        db_permission = Permission(**permission.dict())
        db.add(db_permission)
        db.commit()
        db.refresh(db_permission)
        return {
            "message": "Created successfully."
        }
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to create. Please try again.")


@router.get("/permissions", response_model=PermissionBaseSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_permission(permission_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    permission = db.query(Permission).filter(Permission.id == permission_id).first()
    if permission is None:
        raise HTTPException(status_code=200, detail="Permission not found")
    return permission


@router.put("/permissions/{permission_id}", response_model=PermissionBaseSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def update_permission(permission_id: int, updated_permission: PermissionBaseSchema,
                            db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    permission = db.query(Permission).filter(Permission.id == permission_id).first()
    if permission is None:
        raise HTTPException(status_code=200, detail="Permission not found")

    # Update the fields you want to allow to be updated
    for field, value in updated_permission.dict().items():
        setattr(permission, field, value)
    try:
        db.commit()
        db.refresh(permission)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to update. Please try again later.")
    return permission


@router.delete("/permissions/{permission_id}",
               dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
               )
async def delete_permission(permission_id: int, db: Session = Depends(get_db)):
    permission = db.query(Permission).filter(Permission.id == permission_id).first()
    if permission is None:
        raise HTTPException(status_code=200, detail="Permission not found")
    try:
        db.delete(permission)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to delete. Please try again later.")
    return {
        "message": "Deleted successfully."
    }


@router.get("/permissions/", response_model=list[PermissionBaseSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_all_permission(role_id: int, skip: int = 0, limit: int = 10, db: Session = Depends(get_db),
                              current_user=Depends(get_current_user)):
    permissions = db.query(Permission).filter(Permission.role_id == role_id).offset(skip).limit(limit).all()
    return permissions


@router.get("/months", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def get_all_months_of_years(year: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    existing_user = db.query(Employee).filter(Employee.id == current_user[0].id, Employee.is_active == True).first()
    if not existing_user:
        raise HTTPException(status_code=200, detail="User does not exists.")
    current_date = datetime.now(indian_timezone)
    current_year = current_date.year
    current_month = current_date.month
    joining_year = existing_user.doj.year
    joining_month = existing_user.doj.month

    if year < joining_year:
        raise HTTPException(status_code=200, detail="Salary slip does not give years.")

    if joining_year > current_year:
        raise HTTPException(status_code=200, detail="User joining year grater than current year.")

    if year == current_year and year != joining_year:
        months = list(range(1, current_month))
    elif year == current_year and year == joining_year:
        months = list(range(joining_month, current_month))
    elif year < current_year and year == joining_year:
        months = list(range(joining_month, 13))
    else:
        months = list(range(1, 13))

    response_data = [{"year": year, "months": month} for month in months]
    return response_data


@router.patch("/change/password", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def update_or_change_employee_password(
        user_data: EmployeeUpdatePasswordSchema,
        db: Session = Depends(get_db)
):
    employee_user = None
    if user_data.employee_id:
        employee_user = db.query(Employee).filter(Employee.id == user_data.employee_id).first()
    elif user_data.email:
        employee_user = db.query(Employee).filter(Employee.email == user_data.email).first()
    if not employee_user:
        raise HTTPException(status_code=400, detail="Employee not found.")
    elif user_data.new_password != user_data.confirm_password:
        raise HTTPException(status_code=400, detail="Confirm password not matched with new password.")
    if not employee_user.check_password(user_data.old_password):
        raise HTTPException(status_code=400, detail="Password key is wrong. Please enter the correct password key.")
    try:
        if employee_user and employee_user.check_password(user_data.old_password):
            employee_user.set_password(user_data.new_password)
            employee_user.change_password = False
            db.commit()
            db.refresh(employee_user)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to change password. Please try again.")
    return {
        "message": "Password change successfully."
    }


# -------------------------------------------------------------------------------------------------------------
# EmployeeAsset code starts from here. (Crud apis for Employee_Asset)

@router.post('/asset/')
async def create_employee_asset(employee_asset_payload: CreateEmployeeAsset, current_user=Depends(get_current_user),
                                db: Session = Depends(get_db)):
    employee_obj = db.query(Employee).filter(Employee.id == employee_asset_payload.employee_id).first()
    if not employee_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Employee_id is Incorrect or is been deleted")

    asset_obj = db.query(Assets).filter(Assets.id == employee_asset_payload.asset_id,
                                        Assets.is_deleted == False).first()
    if not asset_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Asset_ID is Incorrect or asset has been deleted")

    if employee_asset_payload.image_id is not None:
        for i in employee_asset_payload.image_id:
            check_id = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == i).first()
            if check_id:
                pass
            else:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                    detail='Image id is incorrect, its not present in Employee Documens table')

    if employee_asset_payload.type.lower() == 'assign':
        employee_asset_objs = db.query(EmployeeAsset).filter(
            or_(
                and_(
                    EmployeeAsset.employee_id == employee_asset_payload.employee_id,
                    EmployeeAsset.asset_id == employee_asset_payload.asset_id,
                    func.lower(EmployeeAsset.type) == 'assign'
                ),
                and_(
                    EmployeeAsset.asset_id == employee_asset_payload.asset_id,
                    func.lower(EmployeeAsset.type) == 'assign')
            )).first()
        if employee_asset_objs:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Employee_id and Asset_ID is already been assigned to each other or asset has been already assigned to other employee ")
        try:
            dict_payload = employee_asset_payload.dict()
            dict_payload.pop('image_id', None)
            employee_asset = EmployeeAsset(**dict_payload)
            db.add(employee_asset)
            asset_activity_obj = AssetActivity(asset_id=employee_asset_payload.asset_id, assignee_id=current_user[0].id,
                                               employee_id=employee_asset_payload.employee_id,
                                               status=AssetActivityEnum.assigned.value,
                                               asset_image_id=employee_asset_payload.image_id,
                                               assigned_date=employee_asset_payload.assigned_date)
            db.add(asset_activity_obj)
            db.commit()
            db.refresh(employee_asset)

            asset_status_obj = db.query(Assets).filter(Assets.id == employee_asset_payload.asset_id).first()
            asset_status_obj
            setattr(asset_status_obj, 'status', 'assigned')
            db.commit()
            db.refresh(asset_status_obj)
            return {
                'message': "Employee_asset created Successfully"
            }
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    elif employee_asset_payload.type.lower() == 'unassign':
        return delete_employee_asset(employee_asset_payload, current_user, db)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="(Type) value should be either 'assign' or 'unassign'")


# @router.get('/assets', response_model=list[CreateEmployeeAsset])
# async def get_employee_assets(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
#     return db.query(EmployeeAsset).filter(EmployeeAsset.is_deleted == False).all()


@router.get('/assets/')
async def get_all_employee_assets(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        employee_asset_objs = (
            db.query(Employee.first_name.label("first_name"),
                     Employee.last_name.label("last_name"),
                     Employee.email.label('email'),
                     EmployeeAsset.asset_id.label('asset_id'),
                     EmployeeAsset.assigned_date.label('assigned_date'),
                     EmployeeAsset.asset_assigned_condition.label('asset_assigned_condition'),
                     Assets.asset_type.label('asset_type'))
            .join(EmployeeAsset, Employee.id == EmployeeAsset.employee_id)
            .join(Assets, EmployeeAsset.asset_id == Assets.id)
            .filter(Assets.is_deleted == False, EmployeeAsset.is_deleted == False,
                    Employee.is_active == True).all()
        )
        if len(employee_asset_objs) > 0:
            formated_response = [
                {
                    'name': f'{employee_asset.first_name} {employee_asset.last_name}',
                    'email': employee_asset.email,
                    'asset_id': employee_asset.asset_id,
                    'asset_assigned_date': employee_asset.assigned_date.isoformat(),
                    'asset_assign_condition': employee_asset.asset_assigned_condition,
                    'asset_type': employee_asset.asset_type
                }
                for employee_asset in employee_asset_objs
            ]
            return formated_response
        else:
            return {
                'msg': 'data not found'
            }
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Unable to get data,please try again later")


@router.put('/asset/{employee_asset_id}')
async def update_employee_asset(employee_asset_id: int, Update_Employee_Asset: UpdateEmployeeAsset,
                                current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        employee_asset_obj = db.query(EmployeeAsset).filter(EmployeeAsset.id == employee_asset_id,
                                                            EmployeeAsset.is_deleted == False).first()
        dict_payload = {key: value for key, value in Update_Employee_Asset.dict().items() if value is not None}

        if len(dict_payload) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="No values are provided.")

        if employee_asset_obj != None:
            dict_payload.update({"updated_at": datetime.now()})
            for field, value in dict_payload.items():
                setattr(employee_asset_obj, field, value)
            db.commit()
            db.refresh(employee_asset_obj)
            return {
                "message": "Emloyee_Asset updated successfully"
            }
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Employee_Asset_ID is Incorrect")

    except sqlalchemy.exc.IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Unable to update. Please try again later.")


@router.put('/asset/allocation-form/{employee_id}')
async def update_employee_asset_allcation_form(employee_id: str, asset_allocation_form_id: int,
                                               current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        employee_asset_obj = db.query(EmployeeAsset).filter(EmployeeAsset.employee_id == employee_id)
        if employee_asset_obj.count() > 0:
            employee_asset_obj.update({EmployeeAsset.asset_allocation_form_id: asset_allocation_form_id})
            db.commit()
            return {
                "message": "Emloyee_Asset updated successfully"
            }
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Employee_ID has not been assigned any asset")
    except sqlalchemy.exc.IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Unable to update. Please try again later.")


def delete_employee_asset(employee_asset_payload, current_user=Depends(get_current_user),
                          db: Session = Depends(get_db)):
    employee_asset_obj = db.query(EmployeeAsset).filter(EmployeeAsset.employee_id == employee_asset_payload.employee_id,
                                                        EmployeeAsset.asset_id == employee_asset_payload.asset_id,
                                                        func.lower(EmployeeAsset.type) == 'assign').first()
    if not employee_asset_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Employee_id or Asset_id Does Not exist or it has been already unassigned.")
    try:
        employee_asset_obj.type = employee_asset_payload.type
        employee_asset_obj.reason = employee_asset_payload.reason
        employee_asset_obj.updated_at = datetime.now()

        asset_activity_obj = AssetActivity(asset_id=employee_asset_payload.asset_id,
                                           assignee_id=current_user[0].id,
                                           employee_id=employee_asset_payload.employee_id,
                                           status=AssetActivityEnum.unassigned.value,
                                           description=employee_asset_payload.reason,
                                           asset_image_id=employee_asset_payload.image_id)
        asset_activity_obj_1 = AssetActivity(asset_id=employee_asset_payload.asset_id,
                                             status=AssetActivityEnum.in_stock.value)
        db.add(asset_activity_obj)
        db.commit()
        db.refresh(employee_asset_obj)

        asset_status_obj = db.query(Assets).filter(Assets.id == employee_asset_payload.asset_id).first()
        setattr(asset_status_obj, 'status', 'available')
        db.add(asset_activity_obj_1)
        db.commit()
        db.refresh(asset_status_obj)
        return {
            'msg': 'Employee_asset Unassigned Succesfully'
        }
    except Exception as e:
        print(e)
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to delete. Please try again later.")


# --------------------------------------------------------------------------------------------------------------

@router.post('/v2/documents/upload/')
async def upload_document(obj_data: EmployeeDocumentGenerate, current_user=Depends(get_current_user),
                          db: Session = Depends(get_db)) -> dict:
    """
    The response of this API gives a pre-signed URL on which the file will get uploaded in form-data. 
    If you're passing document type of professional or educational category make sure to pass values `company_id` .

    If parameter given current_company_documents = True then it will save documents for current company else for Previous company.
    """

    existing_user = db.query(Employee).filter(Employee.id == obj_data.employee_id, Employee.is_active == True).first()
    if not existing_user or 'employee_id' not in existing_user.__dict__:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Employee not found.")

    document_type_obj = db.query(DocumentTypes).filter(DocumentTypes.id == obj_data.document_type_id).first()
    if document_type_obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='No data exist with that Document type id')

    if document_type_obj and document_type_obj.category.lower() in [CategoryChoices.professional.value,
                                                                    CategoryChoices.educational.value]:
        if obj_data.company_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Please provide value for company_id because its document category is either professional or educational")

        if obj_data.current_company_documents:
            employee_company_obj = db.query(Company).filter(Company.id == obj_data.company_id,
                                                            Company.is_deleted == False).first()
            if employee_company_obj is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                    detail="No company exist with that company Id")
        else:
            employee_company_obj = db.query(EmployeeCompanies).filter(EmployeeCompanies.id == obj_data.company_id,
                                                                      EmployeeCompanies.employee_id == obj_data.employee_id).first()
            if employee_company_obj is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                    detail="No company exist with that company_id or not associated that employee_id")

    employee_id = existing_user.__dict__['employee_id']
    employee_primary_key_id = obj_data.employee_id

    document_type = document_type_obj.type
    document_category = document_type_obj.category

    company_name = employee_company_obj.name.replace(' ',
                                                     '_') if obj_data.current_company_documents else employee_company_obj.company_name.replace(
        ' ', '_')

    if document_category.lower() in [CategoryChoices.professional.value, CategoryChoices.educational.value]:
        document_key = f"documents/{employee_id}/{company_name}/{document_type}.{obj_data.file_type}"
    else:
        document_key = f'documents/{employee_id}/{document_type}.{obj_data.file_type}'

    url = S3ClientManager().generate_presigned_post_url(object_key=document_key)
    if url:
        try:
            employee_document_obj = db.query(EmployeeDocuments).filter(
                EmployeeDocuments.employee_id == obj_data.employee_id,
                EmployeeDocuments.current_company == obj_data.company_id,
                EmployeeDocuments.document_type_id == obj_data.document_type_id,
                EmployeeDocuments.is_deleted == False).first() if obj_data.current_company_documents else (
                db.query(EmployeeDocuments).filter(
                    EmployeeDocuments.employee_id == obj_data.employee_id,
                    EmployeeDocuments.previous_company == obj_data.company_id,
                    EmployeeDocuments.document_type_id == obj_data.document_type_id,
                    EmployeeDocuments.is_deleted == False).first())
            company_data = {'current_company': obj_data.company_id} if obj_data.current_company_documents else {
                'previous_company': obj_data.company_id}
            if employee_document_obj is None:
                create_employee_document = EmployeeDocuments(employee_id=employee_primary_key_id,
                                                             document_type=document_category,
                                                             document_name=document_type.replace('_', ' ').title(),
                                                             document_key=document_key,
                                                             document_type_id=document_type_obj.id,
                                                             created_at=datetime.now(indian_timezone),
                                                             updated_at=datetime.now(indian_timezone),
                                                             user_document_name=obj_data.user_document_name,
                                                             user_document_date=obj_data.user_document_date,
                                                             **company_data)
                db.add(create_employee_document)
            else:
                employee_document_obj.document_key = document_key
                employee_document_obj.updated_at = datetime.now(indian_timezone)
            db.commit()
            return {"pre_signed_url": url}
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail=f'Unable to create data in Employee Documents Table.')
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f'Error while generating pre-signed url. Please try again later.')


@router.patch('/v2/documents/public_url/')
async def patch_public_url(
        document_key: str,
        current_user=Depends(get_current_user),
        db: Session = Depends(get_db)
):
    doc = db.query(EmployeeDocuments).filter(EmployeeDocuments.document_key == document_key).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Document Key not found")
    if doc.document_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Public URL already generated")
    make_public = S3ClientManager().set_object_public_read(document_key)
    if not make_public:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Something went wrong")
    public_url = S3ClientManager().fetch_public_url(document_key)
    doc.document_url = public_url
    db.commit()
    db.refresh(doc)
    return doc
@router.patch('/v2/documents/download')
async def download_documents(
        employee_id: str,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    """
    Download only personal, professional, educational and companies documents
    grouped into their own folders inside a single zip.
    """
    DOCUMENT_TYPE_FOLDERS = {
        "personal": "Personal",
        "professional": "Professional",
        "educational": "Educational",
        "companies": "Companies"
    }
    ALLOWED_TYPES = ["personal", "professional", "educational", "companies"]

    # 1. Fetch only allowed document types (with LEFT OUTER JOIN to EmployeeCompanies)
    documents = db.query(
        EmployeeDocuments.id,
        EmployeeDocuments.document_type,
        EmployeeDocuments.document_name,
        EmployeeDocuments.document_key,
        Employee.company,
        EmployeeDocuments.current_company,
        Employee.employee_id,
        Employee.first_name,
        Employee.last_name,
        EmployeeCompanies.company_name
    ).join(
        Employee, EmployeeDocuments.employee_id == Employee.id
    ).outerjoin(
        EmployeeCompanies, EmployeeCompanies.id == EmployeeDocuments.previous_company
    ).filter(
        EmployeeDocuments.is_deleted == False,
        EmployeeDocuments.employee_id == employee_id,
        EmployeeDocuments.document_type.in_(ALLOWED_TYPES)
    ).order_by(EmployeeDocuments.updated_at.asc()).all()

    if not documents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No valid documents found for this employee"
        )

    doc_obj = documents[0]
    emp_id = f"{doc_obj.first_name}_{doc_obj.last_name}_{doc_obj.employee_id}"

    # 2. Prepare in-memory zip
    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zipf:
        for doc in documents:
            folder_path = DOCUMENT_TYPE_FOLDERS.get(doc.document_type, "Others")

            try:
                file_data = S3ClientManager().download_object(object_key=doc.document_key)
            except Exception as e:
                print(f"Skipping missing S3 key: {doc.document_key} - Error: {e}")
                continue

            # Use the actual filename from S3 key (ensures correct extension)
            filename_with_ext = doc.document_key.split("/")[-1]

            # ==== Folder Structure Logic ====
            if doc.document_type == "professional":
                if doc.current_company == doc.company:
                    # Current employment
                    folder_path = "Professional/Current_Employment"
                else:
                    # Previous employment (grouped by company)
                    company_name = (doc.company_name or "Unknown_Company").capitalize()
                    if "salary" in filename_with_ext.lower() or "payslip" in filename_with_ext.lower():
                        folder_path = f"Professional/Previous_Employment/{company_name}/Payslip"
                    else:
                        folder_path = f"Professional/Previous_Employment/{company_name}"

            arcname = os.path.join(folder_path, filename_with_ext)
            zipf.writestr(arcname, file_data)

    zip_buffer.seek(0)

    # 3. Return response
    filename = f"{emp_id}_documents.zip"
    return StreamingResponse(
        zip_buffer,
        media_type="application/x-zip-compressed",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )





@router.get('/documents/listing/{employee_id}')
async def document_listing(employee_id: str, company_id: int, db: Session = Depends(get_db),
                           current_user=Depends(get_current_user)):
    employee_exists = db.query(Employee).filter(Employee.id == employee_id, Employee.is_active == True).first()
    if not employee_exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Employee not found.")
    documents = db.query(EmployeeDocuments).filter(EmployeeDocuments.previous_company == company_id,
                                                   EmployeeDocuments.employee_id == employee_id,
                                                   EmployeeDocuments.is_deleted == False).all()
    if len(documents) == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"No documents found for that Employee and with that company.")
    response_list = []
    for obj in documents:
        data = {
            'id': obj.id,
            'document_name': obj.document_name,
            'user_document_name': obj.user_document_name,
            'user_document_date': obj.user_document_date,
            'uploaded_on': obj.created_at.date(),
            'document_key': obj.document_key,
            'document_url': S3ClientManager().fetch_presigned_url(obj.document_key) if obj.document_key else None
        }
        response_list.append(data)
    return response_list


@router.patch("/documents/update/{employee_id}")
async def document_update(employee_id: str, employee_document_id: int, payload: EmployeeDocumentUpdate,
                          db: Session = Depends(get_db),
                          current_user=Depends(get_current_user)):
    employee_exist = db.query(Employee).filter(Employee.id == employee_id, Employee.is_active == True).first()
    if not employee_exist:
        raise HTTPException(status_code=400, detail="Employee_id does not exist.")
    document_exist = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == employee_document_id,
                                                        EmployeeDocuments.employee_id == employee_id,
                                                        EmployeeDocuments.is_deleted == False).first()
    if document_exist is None:
        raise HTTPException(status_code=400, detail="Document does not exist with that employee or is already deleted.")

    update_data = remove_none_fields(payload.dict())
    update_data.update({'updated_at': datetime.now(indian_timezone)})
    try:
        for key, value in update_data.items():
            setattr(document_exist, key, value)
        db.commit()
        return {"message": "Document Updated successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to Update company. Please try again later")


@router.delete("/documents/delete/{employee_id}")
async def document_delete(employee_id: str, employee_document_id: int, db: Session = Depends(get_db),
                          current_user=Depends(get_current_user)):
    employee_exist = db.query(Employee).filter(Employee.id == employee_id, Employee.is_active == True).first()
    if not employee_exist:
        raise HTTPException(status_code=400, detail="Employee_id does not exist.")
    document_exist = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == employee_document_id,
                                                        EmployeeDocuments.employee_id == employee_id,
                                                        EmployeeDocuments.is_deleted == False).first()
    if document_exist is None:
        raise HTTPException(status_code=400, detail="Document does not exist with that employee or is already deleted.")
    try:
        document_exist.is_deleted = True
        document_exist.updated_at = datetime.now(indian_timezone)
        db.commit()
        return {"message": "Document Deleted successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to delete company. Please try again later")


@router.post('/documents/upload/')
async def upload(file: UploadFile,
                 doc_type: int = Form(),
                 db: Session = Depends(get_db),
                 current_user=Depends(get_current_user),
                 emp_id: Optional[str] = Query(None, description="Pass employee id here")):
    if not file:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Please select a file.')

    document_types = db.query(DocumentTypes).all()

    contents = await file.read()
    size = len(contents)

    # file_size = check_file_size(size, ALLOWED_SIZE)
    # if not file_size:
    #     raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Please upload a file under 5MB.')

    file_type = magic.from_buffer(buffer=contents, mime=True)
    # if file_type not in ALLOWED_EXTENSIONS:
    #     raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
    #                         detail=f'File extension not supported: {file_type}. Please upload one of the following {ALLOWED_EXTENSIONS}')

    if not check_id_exists(doc_type, document_types):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f'Send valid doc_type.')

    employee_primary_key_id = current_user[0].id
    employee_id = current_user[0].employee_id

    if emp_id:
        existing_user = db.query(Employee).filter(Employee.id == emp_id, Employee.is_active == True).first()
        if not existing_user or 'employee_id' not in existing_user.__dict__:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Employee not found.")
        employee_id = existing_user.__dict__['employee_id']
        employee_primary_key_id = emp_id

    document_object = get_object(doc_type, document_types)
    doc_name = document_object['type']
    document_type = document_object['category']
    if file_type in ALLOWED_EXTENSIONS:
        doc_extension = ALLOWED_EXTENSIONS[file_type]
    else:
        # wrote this block that if a file is not in our allowed extensions then we can get its extension by using guess_extension function of mimetypes
        doc_extension = mimetypes.guess_extension(file_type)

    # this block of code checks if the document type being uploaded is not of type profile picture and does not already exist in the database. if it does an error message is returned.
    if document_type != "profile_picture":
        check_doc_exists = db.query(EmployeeDocuments).filter(EmployeeDocuments.is_deleted == False,
                                                              EmployeeDocuments.employee_id == employee_primary_key_id,
                                                              EmployeeDocuments.document_name == doc_name.replace('_',
                                                                                                                  ' ').title()).first()
        if check_doc_exists:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Document already exists.')

    document_path, temp_filename, temp_path, document_temp_directory = handle_path_and_temp(employee_id, doc_name,
                                                                                            doc_extension)

    os.makedirs(temp_path, exist_ok=True)
    temp_filepath = os.path.join(temp_path, temp_filename)

    with open(document_temp_directory, 'wb') as f:
        f.write(contents)

    try:
        url = S3ClientManager().upload_file_to_bucket(temp_filepath, document_path)
        if url:
            query = EmployeeDocuments(employee_id=employee_primary_key_id,
                                      document_type=document_type,
                                      document_name=doc_name.replace('_', ' ').title(),
                                      document_key=document_path,
                                      created_at=datetime.now(indian_timezone),
                                      updated_at=datetime.now(indian_timezone))

            try:
                db.add(query)
                db.commit()
                db.refresh(query)
                os.remove(temp_filepath)
            except:
                db.rollback()
        else:
            os.remove(temp_filepath)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail=f'Error while uploading file. Try again later.')
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Something went wrong.")
    return {"msg": "File Uploaded Successfully", "id": query.id, 'document_type': query.document_name}


@router.get('/documents/', response_model=list[EmployeeDocumentsSchema])
async def get_user_documents(
        category: CategoryChoices,
        current_company_id: int = None,
        skip: Optional[int] = Query(None, description="Limit the number of records returned"),
        limit: Optional[int] = Query(None, description="Offset the starting point for records"),
        employee_id: Optional[str] = Query(None, description="Pass employee primary_key id here"),
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    if employee_id:
        results = db.query(EmployeeDocuments.id, EmployeeDocuments.document_type, EmployeeDocuments.document_name,
                           EmployeeDocuments.document_key, EmployeeDocuments.is_verified, EmployeeDocuments.employee_id,
                           Employee.first_name, EmployeeDocuments.comment, EmployeeDocuments.created_at,
                           Employee.middle_name,
                           Employee.last_name, EmployeeDocuments.current_company).join(Employee,
                                                                                       EmployeeDocuments.employee_id == Employee.id).filter(
            EmployeeDocuments.document_type == category, EmployeeDocuments.is_deleted == False,
            EmployeeDocuments.employee_id == employee_id).order_by(EmployeeDocuments.updated_at.asc()).offset(
            skip).limit(limit).all()
        if current_company_id:
            results = [obj for obj in results if obj.current_company == current_company_id]
    else:
        results = db.query(EmployeeDocuments.id, EmployeeDocuments.document_type, EmployeeDocuments.document_name,
                           EmployeeDocuments.document_key, EmployeeDocuments.is_verified, EmployeeDocuments.employee_id,
                           EmployeeDocuments.comment, EmployeeDocuments.created_at, Employee.first_name,
                           Employee.middle_name,
                           Employee.last_name).join(Employee, EmployeeDocuments.employee_id == Employee.id).filter(
            EmployeeDocuments.document_type == category, EmployeeDocuments.is_deleted == False).order_by(
            EmployeeDocuments.updated_at.asc()).offset(skip).limit(limit).all()

    data = []
    for key in results:
        data_dictionary = {
            "id": key.id,
            'uploaded_on': key.created_at.date() if key.created_at else None,
            "document_type": key.document_type,
            "document_key": key.document_key,
            "employee_id": key.employee_id,
            "document_name": key.document_name,
            "is_verified": key.is_verified,
            "first_name": key.first_name,
            "middle_name": key.middle_name,
            "last_name": key.last_name,
            'document_url': S3ClientManager().fetch_presigned_url(key.document_key) if key.document_key else None,
        }
        data.append(data_dictionary)
    return data


@router.get('/documents/{document_id}/', response_model=EmployeeDocumentsUrl)
async def get_document_details(document_id: int,
                               db: Session = Depends(get_db),
                               current_user=Depends(get_current_user),
                               employee_id: Optional[str] = Query(None, description="Pass employee primary_key id here")
                               ):
    emp_id = current_user[0].id
    if employee_id:
        emp_id = employee_id
    existing_user = db.query(Employee).filter(Employee.id == emp_id, Employee.is_active == True).first()
    if not existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"User does not exists.")
    query_for_details = db.query(EmployeeDocuments).filter(EmployeeDocuments.is_deleted == False,
                                                           EmployeeDocuments.id == document_id).first()
    if query_for_details:
        query_dictionary = {key: value for key, value in query_for_details.__dict__.items() if not key.startswith("_")}
        fetch_s3_url = S3ClientManager().fetch_presigned_url(query_dictionary["document_key"])
        query_dictionary['document_url'] = fetch_s3_url
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Document not found.")
    return query_dictionary


@router.delete('/documents/{document_id}/')
async def delete_document(document_id: int,
                          comment: Optional[str] = Query(None),
                          db: Session = Depends(get_db),
                          current_user=Depends(get_current_user)
                          ):
    query_for_fetching = db.query(EmployeeDocuments) \
        .filter(EmployeeDocuments.id == document_id) \
        .first()
    if query_for_fetching:
        if query_for_fetching.is_deleted == False:
            query_for_fetching.is_deleted = True
            query_for_fetching.updated_at = datetime.now(indian_timezone)
            query_for_fetching.comment = comment
            try:
                db.commit()
                db.refresh()
                return {'message': 'Document deleted successfully.', 'comment': f'{comment}'}
            except:
                db.rollback()
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Document does not exist.')


@router.put("/documents/verify/{document_id}/")
async def verify_document(document_id: int,
                          comment: Optional[str] = Query(None),
                          document_status: Optional[bool] = Query(None),
                          db: Session = Depends(get_db),
                          current_user=Depends(get_current_user)
                          ):
    query_for_document = db.query(EmployeeDocuments) \
        .filter(EmployeeDocuments.id == document_id, EmployeeDocuments.is_deleted == False) \
        .first()
    if not query_for_document:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Document does not exist.')
    if query_for_document.is_verified == True:
        return {'message': 'Document already verified.'}
    query_for_document.is_verified = False
    if document_status:
        query_for_document.is_verified = True
    if not document_status and not comment:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Please pass a comment.')
    query_for_document.updated_at = datetime.now(indian_timezone)
    query_for_document.verified_by = current_user[0].id
    query_for_document.comment = comment
    try:
        db.commit()
        if document_status:
            return {'message': 'Document verified successfully.'}
        return {'message': 'Document rejected successfully.'}
    except Exception as e:
        db.rollback()
        return {'message': 'Something went wrong.', 'Details': str(e)}


@router.get('/profile-picture/')
async def get_profile_picture(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    query_for_profile_pic = db.query(EmployeeDocuments).filter(EmployeeDocuments.is_deleted == False,
                                                               EmployeeDocuments.employee_id == current_user[0].id,
                                                               EmployeeDocuments.document_type == "profile_picture").order_by(
        EmployeeDocuments.updated_at.desc()).first()
    if query_for_profile_pic:
        key = query_for_profile_pic.__dict__['document_key']
        # id = query_for_profile_pic.__dict__['id']
        fetch_s3_url = S3ClientManager().fetch_presigned_url(key)
        # return {"id": id, "url":fetch_s3_url}
        return fetch_s3_url
    return None


@router.patch("/forget/password/")
def employee_forget_password(email: str, db: Session = Depends(get_db)):
    employee_user = db.query(Employee).filter(Employee.email == email, Employee.is_active == True).first()
    if not employee_user:
        raise HTTPException(status_code=200, detail="User not found.")
    random_password = generate_random_password(12)
    try:
        employee_user.set_password(random_password)
        db.commit()
        db.refresh(employee_user)
        email_data = {
            "username": employee_user.email,
            "password": random_password,
            "recipients": [employee_user.email],
            "first_name": employee_user.first_name
        }
        email_service = EmailSender(email_data)
        email_content = email_service.forget_password_email_content()
        email_service.send_email(email_content)
    except Exception as e:
        db.rollback()
    return {
        "message": "Email sent successfully."
    }


@router.get("/organization-chart", response_model=list[OrganizationChartResponse])
def get_organization_chart(
    company_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    EmployeeDocumentsAlias = aliased(
        EmployeeDocuments, name="employee_documents_alias"
    )  # create alias for employeedocuments table
    query = (
        db.query(
            Employee.id.label("employee_id"),
            Employee.employee_id.label("internal_employee_id"),
            Employee.first_name,
            Employee.last_name,
            Employee.job_title,
            Employee.reporting_manager_id,
            EmployeeDocumentsAlias.document_key,
        )
        .outerjoin(
            EmployeeDocumentsAlias,
            and_(
                Employee.id == EmployeeDocumentsAlias.employee_id,
                EmployeeDocumentsAlias.created_at
                == db.query(func.max(EmployeeDocuments.created_at)).filter(
                    EmployeeDocuments.employee_id == Employee.id
                ).filter(EmployeeDocuments.employee_id == Employee.id,
                         EmployeeDocuments.document_type == 'profile_picture', EmployeeDocuments.is_deleted == False),
                EmployeeDocumentsAlias.document_type == "profile_picture",
                EmployeeDocumentsAlias.is_deleted == False,
            ),
        )
        .filter(Employee.is_active == True)
    )

    if company_id is not None:
        query = query.filter(Employee.company == company_id)

    results = query.all()

    employees_array = [
        {
            "key": index + 1,
            "id": key.employee_id,
            "empId": key.internal_employee_id,
            "name": f"{key.first_name} {key.last_name}".strip(),
            "designation": key.job_title,
            "parentId": key.reporting_manager_id,
            "image": (
                S3ClientManager().fetch_presigned_url(key.document_key)
                if key.document_key
                else None
            ),
        }
        for index, key in enumerate(results)
    ]

    return employees_array


@router.get("/leave/balance/")
async def get_employee_leave_balance(
        employee_id: str,
        month: int,
        year: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_leaves = (
        db.query(EmployeeAttendanceByMonth)
        .filter(
            EmployeeAttendanceByMonth.employees_id == employee_id,
            EmployeeAttendanceByMonth.month == month,
            EmployeeAttendanceByMonth.year == year,
        )
        .first()
    )

    if not employee_leaves:
        return {"message": "No leave balance found for this employee."}

    return {
        "present_days": employee_leaves.total_present_days,
        "absent_days": employee_leaves.total_absent_days,
        "week_off_days": employee_leaves.total_weekly_off,
        "total_holidays": employee_leaves.total_holidays,
        "lwp": employee_leaves.total_LWP,
        "paid_leave_adjusted": employee_leaves.total_absent_days - employee_leaves.total_LWP,
        "pwd": employee_leaves.total_working_days,
        "daily_logs": employee_leaves.daily_logs
    }


@router.delete("/leaves-delete/{leave_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="leave-delete-all")
async def employee_delete_leaves(leave_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_leaves = db.query(EmployeeLeaves).filter(EmployeeLeaves.id == leave_id).first()
    if not db_leaves:
        raise HTTPException(status_code=200, detail="leave not found")
    leave_comments = db.query(EmployeeLeavesComments).filter(EmployeeLeavesComments.leave_id == db_leaves.id).all()
    try:
        if leave_comments:
            for leave in leave_comments:
                db.delete(leave)
            db.commit()
        db.delete(db_leaves)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to fetch details. Please contact administration")
    return {
        "message": "Deleted successfully"
    }


@router.get("/monthly-attendance-csv/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="attendance-view")
async def get_monthly_attendance_csv(month: int, year: int, db: Session = Depends(get_db),
                                     current_user=Depends(get_current_user)):
    active_employees = db.query(Employee).filter(Employee.is_active == True).all()
    first_day_of_month = datetime(year, month, 1)
    last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    today_date = datetime.now(indian_timezone)
    current_year = today_date.year
    current_month = today_date.month
    if (year > current_year) or (year == current_year and month > current_month):
        raise HTTPException(status_code=200, detail="Please choose a date on or before the current month and year.")
    employee_records_data = []
    for key in active_employees:
        get_employee_attendance_data(db, employee_records_data, first_day_of_month, last_day_of_month, key.id, True)
        if not employee_records_data:
            continue
        get_employee_leave_list(db, employee_records_data, first_day_of_month, last_day_of_month, key.id, True)
        get_holiday_details_list(db, employee_records_data, first_day_of_month, last_day_of_month, True)
        get_week_off_list(employee_records_data, first_day_of_month, last_day_of_month, True)
        get_current_month_all_date(employee_records_data, today_date.date(), first_day_of_month.date(),
                                   last_day_of_month.date(), True)

    statuses = {
        "WeekOff": "WeekOff",
        "Full day": "P",
        "First Half Leave": "First Half Leave",
        "Second Half Leave": "Second Half Leave",
        "Half-day": "Half Day",
        "holiday": "Holiday",
        "Holiday": "Holiday",
        "Casual Leave": "Casual Leave",
        "Sick Leave": "Sick Leave",
        "absent": "A",
        "Absent": "A"
    }
    dates = sorted(set(item['date'].strftime('%d/%m/%Y') for item in employee_records_data))
    df = pd.DataFrame(columns=["ID", "Name"] + dates)

    employee_data = {}
    for item in employee_records_data:
        emp_name = item['empName']
        date = item['date'].strftime('%d/%m/%Y')
        status = statuses.get(item['status'], 'A')

        if emp_name not in employee_data:
            employee_data[emp_name] = {"ID": len(employee_data) + 1, "Name": emp_name, "dates": {d: "" for d in dates}}

        employee_data[emp_name]["dates"][date] = status

    rows = []
    for emp, info in employee_data.items():
        for date, value in info['dates'].items():
            if value == '':
                info['dates'][date] = 'A'
        row = {"ID": info["ID"], "Name": info["Name"]}
        row.update(info["dates"])
        rows.append(pd.DataFrame([row]))

    df = pd.concat(rows, ignore_index=True)
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False)
        workbook = writer.book
        worksheet = writer.sheets['Sheet1']

        format_present = workbook.add_format({'font_color': 'green', 'bold': True})
        format_absent = workbook.add_format({'font_color': 'red', 'bold': True})
        format_holiday = workbook.add_format({'font_color': 'blue', 'bold': True})
        format_week_off = workbook.add_format({'bold': True})

        holiday_list = ["Holiday", "holiday", "Casual Leave", "Sick Leave"]

        for col_num, col_name in enumerate(df.columns[2:], start=2):
            for row_num in range(1, len(df) + 1):
                cell_value = df.iloc[row_num - 1, col_num]
                if cell_value == "P":
                    worksheet.write(row_num, col_num, cell_value, format_present)
                elif cell_value == "A":
                    worksheet.write(row_num, col_num, cell_value, format_absent)
                elif cell_value in holiday_list:
                    worksheet.write(row_num, col_num, cell_value, format_holiday)
                elif cell_value == "WeekOff":
                    worksheet.write(row_num, col_num, cell_value, format_week_off)

        max_name_length = max(df['Name'].apply(lambda x: len(str(x))))
        worksheet.set_column(1, 1, max_name_length + 2)

        date_column_width = 15
        for col_num in range(2, len(df.columns)):
            worksheet.set_column(col_num, col_num, date_column_width)
    buffer.seek(0)
    return StreamingResponse(BytesIO(buffer.getvalue()),
                             media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={"Content-Disposition": f"attachment; filename=EmpAttendance_{month}_{year}.xlsx"})


@router.post("/history/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def create_employee_history(
        payload: EmployeeHistorySchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    payload = remove_none_fields(payload.dict())
    try:
        db_employee_history = EmployeeHistory(**payload)
        db.add(db_employee_history)
        db.commit()
        db.refresh(db_employee_history)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to create entry. Please try again.")
    return {"message": "Created successfully."}


@router.get(
    "/history",
    response_model=list[GetEmployeeHistorySchema],
    dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
)
@check_permissions(permissions="payroll-view-all")
async def get_employee_history(
        employee_id: str,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    return db.query(EmployeeHistory).filter(EmployeeHistory.employee_id == employee_id).all()


@router.patch(
    "/history/{employee_history_id}",
    dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
)
async def update_employee_history(
        employee_history_id: int,
        update_data: UpdateEmployeeHistorySchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    update_data = remove_none_fields(update_data.dict())
    employee_history = db.query(EmployeeHistory).filter(EmployeeHistory.id == employee_history_id).first()
    if not employee_history:
        raise HTTPException(status_code=400, detail="Employee history not found.")
    try:
        for field, value in update_data.items():
            setattr(employee_history, field, value)
        db.commit()
        db.refresh(employee_history)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to update history. Please try again later.")

    return {"message": "Updated Successfully."}


@router.delete(
    "/history/{employee_history_id}",
    dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
)
async def delete_employee_history(
        employee_history_id: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_history = db.query(EmployeeHistory).filter(EmployeeHistory.id == employee_history_id).first()
    if not employee_history:
        raise HTTPException(status_code=400, detail="Employee history not found.")
    try:
        db.delete(employee_history)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to delete history. Please try again later")
    return {"message": "Deleted successfully."}


# ------------------------------------------------------------------------------------------------------------------------------------
# Create Employee Companies and upload Document APIS

@router.post("/create-employee-companies/")
async def create_employee_companies(payload: EmployeeCompaniesSchema, db: Session = Depends(get_db),
                                    current_user=Depends(get_current_user)):
    check_category_type = True if payload.category_type in [CategoryChoices.professional.value,
                                                            CategoryChoices.educational.value] else False
    if not check_category_type:
        raise HTTPException(status_code=400, detail="Incorrect category_type given")
    employee_company_obj = db.query(EmployeeCompanies).filter(EmployeeCompanies.employee_id == payload.employee_id,
                                                              EmployeeCompanies.company_name.ilike(
                                                                  f"%{payload.company_name}%")).first()
    if employee_company_obj is not None:
        raise HTTPException(status_code=400, detail="Company already exist with that Employee id")
    if payload.till_present:
        employee_till_prsent_check = db.query(EmployeeCompanies).filter(
            EmployeeCompanies.employee_id == payload.employee_id,
            EmployeeCompanies.till_present == True).first()
        if employee_till_prsent_check is not None:
            raise HTTPException(status_code=400,
                                detail="Employee has already marked till_present (True) with another company.")
    try:
        payload_dict = payload.dict()
        payload_dict.update({'company_name': payload.company_name.title()})
        create_employee_company = EmployeeCompanies(**payload_dict)
        db.add(create_employee_company)
        db.commit()
        db.refresh(create_employee_company)
        return {"message": "Company Created successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/get-employee-companies/")
async def get_employee_companies(employee_id: str, db: Session = Depends(get_db),
                                 current_user=Depends(get_current_user)):
    result = (
        db.query(EmployeeCompanies)
        .filter(
            EmployeeCompanies.employee_id == employee_id,
            EmployeeCompanies.is_deleted == False,
        )
        .options(
            selectinload(EmployeeCompanies.references)
        )
        .all()
    )
    if len(result) == 0:
        raise HTTPException(status_code=400, detail="No data exist for that Employee id")
    professional_companies = []
    educational_companies = []
    for obj in result:
        data = {
            'id': obj.id,
            'name': obj.company_name,
            'company_website_url': obj.company_website_url,
            'company_linkedin_url': obj.company_linkedin_url,
            'designation': obj.designation,
            'start_date': obj.start_date,
            'end_date': obj.end_date,
            'till_present': obj.till_present
        }
        if obj.category_type == CategoryChoices.professional.value:
            # Add references if any
            references_list = []
            for ref in obj.references:
                ref_data = {
                    'id': ref.id,
                    'name': ref.name,
                    'designation': ref.designation,
                    'email': ref.email,
                    'mobile_number': ref.mobile_number
                }
                if not ref.is_deleted:
                    references_list.append(ref_data)
            data['references'] = references_list
            professional_companies.append(data)
        else:
            educational_companies.append(data)
    return {
        'employee_id': employee_id,
        'professional_companies': professional_companies,
        'educational_companies': educational_companies
    }


@router.patch("/update-employee-companies/{employee_id}")
async def update_employee_companies(employee_id: str, payload: UpdateEmployeeCompaniesSchema,
                                    db: Session = Depends(get_db),
                                    current_user=Depends(get_current_user)):
    if payload.category_type:
        check_category_type = True if payload.category_type in [CategoryChoices.professional.value,
                                                                CategoryChoices.educational.value] else False
        if not check_category_type:
            raise HTTPException(status_code=400, detail="Incorrect category_type given")

    employee_exist = db.query(Employee).filter(Employee.id == employee_id, Employee.is_active == True).first()
    if not employee_exist:
        raise HTTPException(status_code=400, detail="Employee_id does not exist.")

    employee_company_obj = db.query(EmployeeCompanies).filter(EmployeeCompanies.employee_id == employee_id,
                                                              EmployeeCompanies.id == payload.employee_company_id,
                                                              EmployeeCompanies.category_type == payload.category_type).first()
    if not employee_company_obj:
        raise HTTPException(status_code=400, detail="Company id and employee_id and category_type does not match.")

    update_data = remove_none_fields(payload.dict())
    if payload.till_present == False:
        update_data.update({'end_date': payload.end_date})
    try:
        for field, value in update_data.items():
            setattr(employee_company_obj, field, value)
        db.commit()
        db.refresh(employee_company_obj)
        return {"message": "Updated Successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to update Company data. Please try again later.")


@router.delete("/delete-employee-companies/{employee_id}")
async def delete_employee_companies(employee_id: str, employee_company_id: int, db: Session = Depends(get_db),
                                    current_user=Depends(get_current_user)):
    employee_exist = db.query(Employee).filter(Employee.id == employee_id, Employee.is_active == True).first()
    if not employee_exist:
        raise HTTPException(status_code=400, detail="Employee_id does not exist.")

    employee_company_obj = db.query(EmployeeCompanies).filter(EmployeeCompanies.employee_id == employee_id,
                                                              EmployeeCompanies.id == employee_company_id,
                                                              EmployeeCompanies.is_deleted == False).first()
    if not employee_company_obj:
        raise HTTPException(status_code=400, detail="Company id and employee_id does not match or is already deleted.")
    try:
        employee_company_obj.is_deleted = True
        employee_company_obj.updated_at = datetime.now(indian_timezone)
        db.commit()
        return {"message": "Deleted successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to delete company. Please try again later")


# ------------------------------------------------------------------------------------------------------------------------------------
# EmployeeCompaniesReference CRUD APIS
# ------------------------------------------------------------------------------------------------------------------------------------

@router.post("/create-employee-companies-reference/")
async def create_employee_companies_reference(
        payload: CreateEmployeeCompaniesReferenceSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    company_obj = db.query(EmployeeCompanies).filter(
        EmployeeCompanies.id == payload.employee_company_id,
        EmployeeCompanies.is_deleted == False
    ).first()
    if not company_obj:
        raise HTTPException(status_code=400, detail="Invalid employee_company_id provided.")

    if company_obj.category_type != CategoryChoices.professional.value:
        raise HTTPException(status_code=400, detail="References can only be added for professional companies.")

    try:
        reference_obj = EmployeeCompaniesReference(**payload.dict())
        db.add(reference_obj)
        db.commit()
        db.refresh(reference_obj)
        return {"message": "Reference created successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to create employee companies reference.")


@router.get("/get-employee-companies-reference/")
async def get_employee_companies_reference(
        employee_company_id: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    company_obj = db.query(EmployeeCompanies).filter(
        EmployeeCompanies.id == employee_company_id,
        EmployeeCompanies.is_deleted == False
    ).first()
    if not company_obj:
        raise HTTPException(status_code=400, detail="Invalid employee_company_id provided.")

    if company_obj.category_type != CategoryChoices.professional.value:
        raise HTTPException(status_code=400, detail="References are only applicable for professional companies.")

    references = db.query(EmployeeCompaniesReference).filter(
        EmployeeCompaniesReference.employee_company_id == employee_company_id,
        EmployeeCompaniesReference.is_deleted == False
    ).all()

    if not references:
        raise HTTPException(status_code=400, detail="No references exist for that employee_company_id")

    result = []
    for ref in references:
        result.append({
            'id': ref.id,
            'employee_company_id': ref.employee_company_id,
            'name': ref.name,
            'designation': ref.designation,
            'email': ref.email,
            'mobile_number': ref.mobile_number
        })

    return {"employee_company_id": employee_company_id, "references": result}


@router.patch("/update-employee-companies-reference/{reference_id}")
async def update_employee_companies_reference(
        reference_id: int,
        payload: UpdateEmployeeCompaniesReferenceSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    # Check if reference exists and is not deleted
    ref_obj = db.query(EmployeeCompaniesReference).filter(
        EmployeeCompaniesReference.id == reference_id,
        EmployeeCompaniesReference.is_deleted == False
    ).first()

    if not ref_obj:
        raise HTTPException(status_code=400, detail="Reference not found or already deleted.")

    if ref_obj.employee_company.category_type != CategoryChoices.professional.value:
        raise HTTPException(status_code=400, detail="References belong to professional companies only.")

    update_data = {k: v for k, v in payload.dict(exclude_unset=True).items() if v is not None}

    try:
        for field, value in update_data.items():
            setattr(ref_obj, field, value)
        ref_obj.updated_at = datetime.now(indian_timezone)
        db.commit()
        db.refresh(ref_obj)
        return {"message": "Reference updated successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/delete-employee-companies-reference/{reference_id}")
async def delete_employee_companies_reference(
        reference_id: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    ref_obj = db.query(EmployeeCompaniesReference).filter(
        EmployeeCompaniesReference.id == reference_id,
        EmployeeCompaniesReference.is_deleted == False
    ).first()
    if not ref_obj:
        raise HTTPException(status_code=400, detail="Reference not found or already deleted.")

    if ref_obj.employee_company.category_type != CategoryChoices.professional.value:
        raise HTTPException(status_code=400, detail="References belong to professional companies only.")

    try:
        ref_obj.is_deleted = True
        ref_obj.updated_at = datetime.now(indian_timezone)
        db.commit()
        return {"message": "Reference deleted successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

async def generate_monthly_attendance_logic(request: MonthlyAttendanceRequest, db: Session):
    start_date = date(request.year, request.month, 1)
    end_date = date(request.year, request.month, monthrange(request.year, request.month)[1])
    today = date.today()

    # Fetch all holidays in the month
    holiday_dates_in_month = {
        h.date for h in db.query(Holiday).filter(
            Holiday.date >= start_date,
            Holiday.date <= end_date
        ).all()
    }
    if request.generate_all_employee_attendance and request.exclude_employee_ids:
        # ✅ Case 1: Fetch all employees except excluded ones
        employee_ids = (
            db.query(Employee.id)
            .filter(
                Employee.is_active.is_(True),
                Employee.company == request.company_id,
                ~Employee.id.in_(request.exclude_employee_ids)  # exclude
            )
            .all()
        )
        request.employee_ids = [emp_id for (emp_id,) in employee_ids]

    elif request.generate_all_employee_attendance:
        # ✅ Case 2: Fetch all employees of the company
        employee_ids = (
            db.query(Employee.id)
            .filter(
                Employee.is_active.is_(True),
                Employee.company == request.company_id,
            )
            .all()
        )
        request.employee_ids = [emp_id for (emp_id,) in employee_ids]

    results = []
    for emp_id in request.employee_ids:
        employee = db.query(Employee).filter_by(id=emp_id).first()
        if not employee:
            continue

        doj = employee.doj.date()
        dol = employee.dol.date() if employee.dol else end_date
        # 1st day of the month in which DOJ falls
        doj_month_start = doj.replace(day=1)

        # If DOJ is from a previous year, use 1st Jan of current year (from end_date)
        # TODO: add this logic later.
        # if doj.year < end_date.year:
        #     doj_month_start = end_date.replace(month=1, day=1)

        emp_start = max(doj, start_date)
        lwp_count = (emp_start - start_date).days or 0.0
        emp_end = min(dol, end_date)
        if emp_start > emp_end:
            continue

        company_rule = db.query(CompanyRule).filter_by(company_id=employee.company).first()
        if company_rule:
            # Full/Half day hours
            request.full_day_min_hours = company_rule.min_full_day_hours or request.full_day_min_hours
            request.half_day_min_hours = company_rule.min_half_day_hours or request.half_day_min_hours

            # Workdays -> weekly off
            if company_rule.workdays:
                weekday_map = {"Mon":0,"Tue":1,"Wed":2,"Thu":3,"Fri":4,"Sat":5,"Sun":6}
                normalized_workdays = [d[:3] for d in company_rule.workdays]
                request.weekly_off_days = [i for i in range(7) if i not in [weekday_map[d] for d in normalized_workdays]]

            # Probation handling
            if employee.is_on_probation:
                if not hasattr(employee, "months_in_company"):
                    delta = today - doj
                    employee.months_in_company = delta.days // 30
                if company_rule.probation_months is not None and employee.months_in_company < company_rule.probation_months:
                    request.allow_paid_leaves_on_probation = False

            # LWP handling
            lwp_enabled = company_rule.lwp_enabled
            # Salary calculation type
            salary_calc_type = company_rule.salary_calc_type
            fixed_days = company_rule.fixed_days
        else:
            # defaults
            salary_calc_type = "MONTH_DAYS"
            fixed_days = None
    
        initial_leave_balance = db.query(func.sum(EmployeeLeavesBalance.balance)).filter(
            EmployeeLeavesBalance.employees_id == emp_id,
            EmployeeLeavesBalance.is_deleted == False,
            EmployeeLeavesBalance.credit_date >= doj_month_start,
            EmployeeLeavesBalance.credit_date < start_date + timedelta(days=1)
        ).scalar() or 0.0
        start_leave_balance = initial_leave_balance

        all_dates = [emp_start + timedelta(days=i) for i in range((emp_end - emp_start).days + 1)]

        # Filter valid holidays (only count holidays not on weekly off days)
        valid_holidays = {
            d for d in holiday_dates_in_month if
            emp_start <= d <= emp_end and d.weekday() not in request.weekly_off_days
        }
        total_holidays = len(valid_holidays)

        total_weekly_off = sum(1 for d in all_dates if d.weekday() in request.weekly_off_days)

        attendance_records = db.query(EmployeeAttendance).filter(
            EmployeeAttendance.employees_id == emp_id,
            EmployeeAttendance.attendance_date >= emp_start,
            EmployeeAttendance.attendance_date <= emp_end
        ).all()

        attendance_by_date = {}
        daily_logs = {}
        if employee.work_mode and employee.work_mode.value != EmployeeWorkModeEnum.CHECK_IN_NOT_REQUIRED.value:
            for att_date in all_dates:
                if att_date > today:
                    daily_logs[att_date.isoformat()] = "Future Date"
                    continue
                if att_date < doj or att_date > dol:
                    daily_logs[att_date.isoformat()] = "Not Active"
                    continue
                if att_date in valid_holidays:
                    daily_logs[att_date.isoformat()] = "Holiday"
                    continue
                if att_date.weekday() in request.weekly_off_days:
                    daily_logs[att_date.isoformat()] = "Weekly Off"
                    continue

                record = next((r for r in attendance_records if r.attendance_date.date() == att_date), None)
                if record and att_date == today and record.check_in:
                    # current date employee present
                    continue
                if not record or not record.check_in:
                    # No check-in => treat as Absent or Leave
                    daily_logs[att_date.isoformat()] = "Absent"
                    continue
                if not record.check_out:
                    # Forgot checkout => Absent
                    daily_logs[att_date.isoformat()] = "Absent"
                    continue

                duration = (record.check_out - record.check_in).total_seconds() / 3600.0

                if duration >= request.full_day_min_hours:
                    attendance_by_date[att_date] = 1.0
                    daily_logs[att_date.isoformat()] = "Full Day"
                elif request.half_day_min_hours <= duration < request.full_day_min_hours:
                    attendance_by_date[att_date] = 0.5
                    daily_logs[att_date.isoformat()] = "Half Day"
                else:
                    daily_logs[att_date.isoformat()] = "Absent"

            total_present_days = sum(attendance_by_date.values())

            # Raw absent dates for leave evaluation
            raw_absent_dates = {d for d in all_dates if daily_logs.get(d.isoformat()) == "Absent"}
            raw_halfday_absent_dates = {d for d in all_dates if daily_logs.get(d.isoformat()) == "Half Day"}
            leave_counts = {"Paid": 0, "LWP": 0, "Half_day": 0}
            leave_counts["Half_day"] = len(raw_halfday_absent_dates) / 2

            for half_absent_day in raw_halfday_absent_dates:

                print(f"half day {half_absent_day}")
                if initial_leave_balance > 0:
                    initial_leave_balance -= 0.5
                    print(f"Insert -0.5 into - {half_absent_day} as PL")
                    await upsert_leave_balance(db, emp_id, 2, half_absent_day, -0.5, "")
                    leave_counts["Paid"] += 0.5
                    daily_logs[half_absent_day.isoformat()] = "Half day + 0.5 Paid Leave"
                else:
                    print(f"Insert -0.5 into - {half_absent_day} as LWP")
                    leave_counts["LWP"] -= 0.5
                    await upsert_leave_balance(db, emp_id, 2, half_absent_day, -0.5, "")
                    daily_logs[half_absent_day.isoformat()] = "Half day + 0.5 LWP"

            for absent_day in raw_absent_dates:
                if employee.is_on_probation and not request.allow_paid_leaves_on_probation:
                    # Every leave is LWP
                    leave_counts["LWP"] += 1
                    daily_logs[absent_day.isoformat()] = "LWP"
                else:
                    if employee.is_on_probation:
                        # Employee is on Probation but Leaves allowed in probation.
                        leave_counts["Paid"] += 1
                        print(f"Insert -1 into - {absent_day}")
                        await upsert_leave_balance(db, emp_id, 2, absent_day, -1, "")
                        daily_logs[absent_day.isoformat()] = "Absent - Paid Leave"
                    else:
                        if initial_leave_balance >= 1:
                            initial_leave_balance -= 1
                            leave_counts["Paid"] += 1
                            daily_logs[absent_day.isoformat()] = "Absent - Paid Leave"
                            await upsert_leave_balance(db, emp_id, 2, absent_day, -1, "")
                            print(f"Insert -1 into - {absent_day} as PL")
                        elif 0 < initial_leave_balance < 1:
                            initial_leave_balance -= 0.5
                            leave_counts["Paid"] += 0.5
                            leave_counts["LWP"] += 0.5
                            print(f"Insert -0.5 into - {absent_day} as PL")
                            await upsert_leave_balance(db, emp_id, 2, absent_day, -0.5, "")
                            daily_logs[absent_day.isoformat()] = "Absent - 0.5 Paid + 0.5 LWP"
                        else:
                            initial_leave_balance -= 1
                            leave_counts["LWP"] += 1
                            daily_logs[absent_day.isoformat()] = "Absent - LWP"
                            await upsert_leave_balance(db, emp_id, 2, absent_day, -1, "")
                            print(f"Insert -1 into - {absent_day} as LWP")

            total_paid_leaves = 0
            leave_balance = 0
            total_LWP = leave_counts["LWP"] + lwp_count

            total_half_days = leave_counts["Half_day"]
            total_paid_leaves = leave_counts["Paid"]
            used_paid = leave_counts["Paid"]

            if salary_calc_type == "FIXED_DAYS" and fixed_days is not None:
                total_working_days = fixed_days
            else:
                total_working_days = len(all_dates) - total_weekly_off - total_holidays
    
            final_leave_balance_query = db.query(func.sum(EmployeeLeavesBalance.balance)).filter(
                EmployeeLeavesBalance.employees_id == emp_id,
                EmployeeLeavesBalance.is_deleted == False,
                EmployeeLeavesBalance.credit_date >= doj_month_start,
                EmployeeLeavesBalance.credit_date < emp_end + timedelta(days=1)
            )
            final_leave_balance = total_LWP + (final_leave_balance_query.scalar() or 0.0)
            if final_leave_balance < 0:
                # total_LWP += final_leave_balance * -1
                print(f"insert into Leave Balance on {end_date} - {total_LWP}")
                total_paid_leaves += final_leave_balance * -1

            total_absent_days = len(raw_absent_dates) + len(raw_halfday_absent_dates) / 2

            # Insert positive balance to compensate LWP
            print(f"Insert {total_LWP} into - {end_date} as LWP")
            await upsert_leave_balance(db, emp_id, 2, end_date, total_LWP, "Casual Leave - LWP Adjustment")
            if employee.dol:
                days = (end_date - emp_end).days
                total_LWP += days

        else:
            all_dates = monthrange(request.year, request.month)[1]
            total_working_days = all_dates - total_weekly_off - total_holidays
            total_present_days = total_working_days
            total_absent_days = 0
            total_LWP = 0
            total_paid_leaves = 0
            daily_logs = None
            final_leave_balance_query = db.query(func.sum(EmployeeLeavesBalance.balance)).filter(
                EmployeeLeavesBalance.employees_id == emp_id,
                EmployeeLeavesBalance.is_deleted == False,
                EmployeeLeavesBalance.credit_date >= doj_month_start,
                EmployeeLeavesBalance.credit_date < emp_end + timedelta(days=1)
            )
            final_leave_balance = final_leave_balance_query.scalar() or 0.0

        # Upsert monthly attendance record
        existing = db.query(EmployeeAttendanceByMonth).filter_by(
            employees_id=emp_id,
            month=request.month,
            year=request.year
        ).first()

        if existing:
            existing.total_working_days = total_working_days
            existing.total_present_days = total_present_days
            existing.total_absent_days = total_absent_days
            existing.total_LWP = total_LWP
            existing.total_weekly_off = total_weekly_off
            existing.total_holidays = total_holidays
            existing.total_WFH = 0
            existing.total_paid_leaves = total_paid_leaves
            existing.daily_logs = daily_logs
        else:
            db.add(EmployeeAttendanceByMonth(
                employees_id=emp_id,
                month=request.month,
                year=request.year,
                total_working_days=total_working_days,
                total_present_days=total_present_days,
                total_absent_days=total_absent_days,
                total_LWP=total_LWP,
                total_weekly_off=total_weekly_off,
                total_holidays=total_holidays,
                total_WFH=0,
                total_paid_leaves=total_paid_leaves,
                daily_logs = daily_logs
            ))

        results.append({
            "employee_id": emp_id,
            "month": request.month,
            "year": request.year,
            "present": total_present_days,
            "absent": total_absent_days,
            "paid_leaves": total_paid_leaves,
            "leave_balance": final_leave_balance,
            "LWP": total_LWP,
            "WFH": 0,
            "holidays": total_holidays,
            "weekly_offs": total_weekly_off,
            "working_days": total_working_days,
            "daily_status_log": daily_logs
        })
    db.commit()
    return {"status": "success", "data": results}


async def upsert_leave_balance(
        db: Session,
        employees_id: str,
        leave_type: int,
        credit_date: datetime,
        balance: float,
        comments: str | None = None,
) -> bool:
    """
    Inserts a leave balance entry if no identical record exists.
    Returns True if inserted, False if skipped.
    """
    query = select(EmployeeLeavesBalance).where(
        and_(
            EmployeeLeavesBalance.employees_id == employees_id,
            #EmployeeLeavesBalance.leave_type == leave_type,
            EmployeeLeavesBalance.credit_date == credit_date,
            EmployeeLeavesBalance.is_deleted == False
        )
    )
    results = db.execute(query).scalars().all()
    if results:
        # If exactly one record exists and balance matches, skip insert
        if len(results) == 1 and round(results[0].balance, 2) == round(balance, 2):
            return False  # Same entry exists

        # Delete all conflicting entries
        for record in results:
            db.delete(record)
        db.commit()

        # Insert new clean entry
    new_entry = EmployeeLeavesBalance(
        employees_id=employees_id,
        leave_type=leave_type,
        credit_date=credit_date,
        balance=balance,
        comments=comments,
    )
    db.add(new_entry)
    db.commit()
    return True

@router.post("/generate_monthly_attendance", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def monthly_attendance(request: MonthlyAttendanceRequest, db: Session = Depends(get_db)):
    results = await generate_monthly_attendance_logic(request, db)
    return results


@router.delete("/delete-monthly-attendance/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
# @check_permissions(permissions="monthly-attendance-delete")
async def delete_monthly_attendance(request: DeleteMonthlyAttendanceRequest,db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    
    results = []

    # Determine range to delete
    if request.delete_date:
        start_date = end_date = request.delete_date
    else:
        start_date = date(request.year, request.month, 1)
        end_date = date(request.year, request.month, monthrange(request.year, request.month)[1])

    for emp_id in request.employee_ids:
        # Delete daily attendance records
        daily_records = db.query(EmployeeAttendance).filter(
        EmployeeAttendance.employees_id == emp_id,
        func.date(EmployeeAttendance.attendance_date) >= start_date,
        func.date(EmployeeAttendance.attendance_date) <= end_date,
        ).all()
        for record in daily_records:
            db.delete(record)

        # Delete associated leave balances
        leave_entries = db.query(EmployeeLeavesBalance).filter(
            EmployeeLeavesBalance.employees_id == emp_id,
            func.date(EmployeeLeavesBalance.credit_date) >= start_date,
            func.date(EmployeeLeavesBalance.credit_date) <= end_date,
        ).all()
        for entry in leave_entries:
            db.delete(entry)

        # Delete monthly summary **only if deleting whole month**
        if not request.delete_date:
            monthly_record = db.query(EmployeeAttendanceByMonth).filter_by(
                employees_id=emp_id,
                month=request.month,
                year=request.year
            ).first()
            if monthly_record:
                db.delete(monthly_record)

        results.append({"employee_id": emp_id, "status": "deleted" if daily_records or (not request.delete_date and monthly_record) else "not_found"})

    db.commit()
    return {"status": "success", "data": results}

  

@router.put("/update-monthly-attendance",dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
# @check_permissions(permissions="monthly-attendance-update")
async def update_monthly_attendance(request: UpdateMonthlyAttendanceRequest, db: Session = Depends(get_db)):
    record = db.query(EmployeeAttendanceByMonth).filter_by(
        employees_id=request.employee_id,
        month=request.month,
        year=request.year
    ).first()

    if not record:
        raise HTTPException(status_code=404, detail="Monthly attendance not found")

    # Update only editable fields
    if request.total_present_days is not None:
        record.total_present_days = request.total_present_days
    if request.total_absent_days is not None:
        record.total_absent_days = request.total_absent_days
    if request.total_paid_leaves is not None:
        record.total_paid_leaves = request.total_paid_leaves
    if request.total_LWP is not None:
        record.total_LWP = request.total_LWP
    if request.total_WFH is not None:
        record.total_WFH = request.total_WFH

    db.commit()
    db.refresh(record)

    return {"status": "success", "data": {
        "employee_id": record.employees_id,
        "month": record.month,
        "year": record.year,
        "total_present_days": record.total_present_days,
        "total_absent_days": record.total_absent_days,
        "total_paid_leaves": record.total_paid_leaves,
        "total_LWP": record.total_LWP,
        "total_WFH": record.total_WFH
    }}
