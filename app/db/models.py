# models.py
import enum
import uuid
from datetime import datetime
from enum import Enum as PythonEnum

from passlib.hash import pbkdf2_sha256
from pydantic import ConfigDict
from sqlalchemy import Column, Integer, Text, String, ForeignKey, Double, DateTime, Boolean, Enum, JSON, func, Date, \
    Float, \
    ARRAY, UniqueConstraint, BigInteger
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

from app.dependencies import get_db
from app.enum_types import TodoTaskTypeEnum, TodoPriorityEnum, AssetStatusEnum, AssetActivityEnum, StatusEnum
from app.security.crypto import decrypt_secret, encrypt_secret

Base = declarative_base()


class EmployeeType(PythonEnum):
    # order will be alphabetic: contractor, part_time, full_time
    FULL_TIME = "Full Time"
    PART_TIME = "Part Time"
    CONTRACTOR = "Contractor"
    INTERN = "Intern"
    PROBATION = "Probation"
    NOTICE_PERIOD = "Notice Period"
    RELEASED = "Released"
    TERMINATED = "Terminated"
    ABSCONDED = "Absconded"
    CONTRACTUAL_ACTIVE = "Contractual Active"
    CONTRACTUAL_EXPIRED = "Contractual Expired"


class LeaveTypeEnum(PythonEnum):
    SICK_LEAVE = "Sick Leave"
    PAID_LEAVE = "Paid Leave"
    LWP = "Leave Without Pay"
    MATERNITY_LEAVE = "Maternity Leave"
    PATERNITY_LEAVE = "Paternity Leave"


class AddressTypeEnum(PythonEnum):
    RENTED = "RENTED"
    PG = "PG"
    PERMANENT = "Permanent"
    CURRENT = "Current"
    HOSTEL = "Hostel"


class PayStatusEnum(PythonEnum):
    ON_HOLD = "On Hold"
    PAID = "PAID"
    PENDING = "PENDING"
    FINAL_SETTLEMENT = "F&F"  # Assuming F&F stands for Final Settlement


class DepartmentTypeEnum(PythonEnum):
    IT = 'Information Technology'
    HR = 'Human Resources'
    ACCOUNTS = 'Accounts'
    ADMIN = 'Admin'
    SALES = 'Sales'
    MARKETING = 'Marketing'
    CORE = 'Core'
    NONE = 'None'


class EmployeeWorkModeEnum(PythonEnum):
    REMOTE = "REMOTE"
    WFO = "WFO"
    HYBRID = "HYBRID"
    CHECK_IN_NOT_REQUIRED = "CHECK IN NOT REQUIRED"


class EmployeeCheckInType(PythonEnum):
    OFFICE_CHECK_IN = "OFFICE CHECK IN"
    REMOTE_CHECK_IN = "REMOTE CHECK IN"
    WFH_CHECK_IN = "WFH_CHECK_IN"
    WFH = "WFH"


class SalaryCalculationType(PythonEnum):
    MONTH_DAYS = "month_days"
    FIXED_DAYS = "fixed_days"


class EmployeeCountEnum(PythonEnum):
    RANGE_1_TO_50 = "1-50"
    RANGE_51_TO_100 = "51-100"
    RANGE_101_TO_500 = "101-500"
    RANGE_501_TO_1000 = "501-1000"
    ABOVE_1000 = "1000+"


class IndustryTypeEnum(PythonEnum):
    IT_SERVICES = "IT Services"
    HEALTHCARE = "Healthcare"
    FINANCE = "Finance"
    EDUCATION = "Education"
    MANIFACTURING = "Manufacturing"
    OTHERS = "Others"


class SMTPEncryptionEnum(PythonEnum):
    TLS = "TLS"
    SSL = "SSL"
    NONE = "None"
    
    
class AllowedWorkflowModuleEnum(str, PythonEnum):
    ATTENDANCE = 'Attendance'
    LEAVE = 'Leave'
    DOCUMENTS = 'Documents'
    SALARY_REVISION = 'Salary Revision'
    PAYROLL_GENERATION = 'Payroll Generation'
    ASSET = 'Asset'
    
class ApprovalActionEnum(str, PythonEnum):
    APPROVE = 'Approve'
    REJECT = 'Reject'
    
    
class WorkflowStepNameEnum(PythonEnum):
    HR = 'HR'
    MANAGER = 'Manager'
    TEAM_LEAD = 'Team Lead'
    FINANCE = 'Finance'
    OWNER = 'Owner'
    
class WorkflowStepStatusEnum(PythonEnum):
    PENDING = 'Pending'
    APPROVED = 'Approved'
    REJECTED = 'Rejected'
    SKIPPED = 'Skipped'

class WorkflowApprovalStatusEnum(PythonEnum):
    ACTIVE = "Active"
    INACTIVE = "Inactive"
    COMPLETED = "Completed"
    
class ApprovalType(PythonEnum):
    OPTIONAL = 'Optional'
    MANDATORY = 'Mandatory'
    
class AttendanceType(PythonEnum):
    FIRST_HALF_DAY = "First Half Day"
    SECOND_HALF_DAY = "Second Half Day"
    FULL_DAY = "Full Day"
    
    
class LeaveCategory(PythonEnum):
    SHORT_TERM_LEAVE = "Short Term Leave"
    LONG_TERM_LEAVE = "Long Term Leave"
    
class LeaveEnum(PythonEnum):
    CASUAL_LEAVE = "Casual Leave"
    SICK_LEAVE = "Sick Leave"
    LWP = "LWP"
    ANNUAL_LEAVE = "Annual Leave"
    
class Department(Base):
    __tablename__ = "departments"
    model_config = ConfigDict(arbitrary_types_allowed=True)
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    department = Column(Enum(DepartmentTypeEnum))
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    created_by = Column(String, ForeignKey('employees.id'))
    is_deleted = Column(Boolean, default=False)
    company_id = Column(Integer, ForeignKey('companies.id'))

    @classmethod
    def role_exist(cls, name):
        with get_db() as db_session:
            result = (
                db_session.query(cls).filter(cls.name == name).first()
            )
        return result


class Designation(Base):
    __tablename__ = "designations"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    department = Column(Integer, ForeignKey('departments.id'), nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    created_by = Column(String, ForeignKey('employees.id'))
    is_deleted = Column(Boolean, default=False)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False)


class Address(Base):
    __tablename__ = "addresses"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey('employees.id'))
    home = Column(String)
    street = Column(String)
    area = Column(String)
    landmark = Column(String)
    city = Column(String)
    state = Column(String)
    country = Column(String)
    pin_code = Column(String)
    address_type = Column(Enum(AddressTypeEnum))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    employee = relationship("Employee", back_populates="addresses")


class EmployeeDocuments(Base):
    __tablename__ = "employees_documents"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey('employees.id'))
    document_type_id = Column(Integer, ForeignKey('document_types.id'))
    document_type = Column(String)
    document_name = Column(String)
    document_key = Column(String, nullable=True)
    is_verified = Column(Boolean, default=False)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    document_url = Column(String, nullable=True)
    user_document_name = Column(String)
    user_document_date = Column(DateTime)
    previous_company = Column(Integer, ForeignKey('employee_companies.id'), nullable=True)
    previous_designation = Column(Integer, ForeignKey('employee_designations.id'), nullable=True)
    comment = Column(String)
    verified_by = Column(String, ForeignKey('employees.id'))
    current_company = Column(Integer, ForeignKey('companies.id'))


class EmployeeCompanies(Base):
    __tablename__ = 'employee_companies'
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    employee_id = Column(String, ForeignKey('employees.id'), nullable=False)
    company_name = Column(String, index=True, nullable=False)
    company_website_url = Column(String)
    company_linkedin_url = Column(String)
    category_type = Column(String, nullable=False)
    designation = Column(String)
    start_date = Column(Date)
    end_date = Column(Date)
    till_present = Column(Boolean, default=False)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    references = relationship("EmployeeCompaniesReference", back_populates="employee_company")


class EmployeeDesignations(Base):
    __tablename__ = 'employee_designations'
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    employee_company_id = Column(Integer, ForeignKey('employee_companies.id'))
    designation_title = Column(String, index=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class EmployeeTenure(Base):
    __tablename__ = 'employee_tenure'
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    employee_id = Column(String, ForeignKey('employees.id'))
    designation_id = Column(Integer, ForeignKey('employee_designations.id'))
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    duration_in_days = Column(Integer)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class Workspace(Base):
    __tablename__ = 'workspaces'
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    subdomain = Column(String, unique=True, index=True)
    is_verified = Column(Boolean, default=False)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class Employee(Base):
    __tablename__ = "employees"
    model_config = ConfigDict(arbitrary_types_allowed=True)
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    employee_id = Column(String, unique=True, index=True)
    username = Column(String(20), unique=True, index=True)
    email = Column(String(50), unique=True, index=True)
    personal_email = Column(String(50))
    employment_type = Column(Enum(EmployeeType))
    password_hash = Column(String)
    blood_group = Column(String)
    change_password = Column(Boolean, default=True)
    password_expiry = Column(DateTime)
    first_name = Column(String(15))
    middle_name = Column(String(15))
    last_name = Column(String(15))
    gender = Column(String(10))
    marital_Status = Column(String(15))
    mobile_no = Column(String)
    emergency_name = Column(String)
    emergency_relationship = Column(String)
    emergency_no = Column(String)
    profile_pic = Column(String)
    bio = Column(String)
    job_title = Column(String)
    dob = Column(DateTime)
    PAN = Column(String)
    UAN = Column(String)
    is_active = Column(Boolean)
    doj = Column(DateTime)
    dol = Column(DateTime)
    ignore_attendance = Column(Boolean)
    department_id = Column(Integer, ForeignKey('departments.id'))
    company = Column(Integer, ForeignKey('companies.id'))
    reporting_manager_id = Column(String, ForeignKey('employees.id'))
    is_on_probation = Column(Boolean, default=True)
    probation_end_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    leaving_reason = Column(String)
    work_mode = Column(Enum(EmployeeWorkModeEnum))
    allowed_wfh_day = Column(Float, default=0.0)
    is_deleted = Column(Boolean, default=False)

    addresses = relationship("Address", back_populates="employee", cascade="all, delete-orphan")

    # One-to-one / one-to-many relationships
    employee_bank_detail = relationship(
        "EmployeeBankDetail",
        uselist=False,  # One-to-one
        back_populates="employee",
        cascade="all, delete-orphan"
    )
    employee_email_account = relationship(
        "EmployeeEmailAccount",
        uselist=False,
        back_populates="employee",
        cascade="all, delete-orphan"
    )
    assets = relationship("EmployeeAsset", back_populates="employee")
    todos_as_assignee = relationship("ToDo", foreign_keys="[ToDo.assignee]", back_populates="assignee_employee")
    todos_as_reporter = relationship("ToDo", foreign_keys="[ToDo.reporter]", back_populates="reporter_employee")
    todos_as_watcher = relationship("ToDo", foreign_keys="[ToDo.watcher]", back_populates="watcher_employee")
    notifications_received = relationship("Notifications", foreign_keys="[Notifications.notification_to]",
                                          back_populates="recipient")
    notifications_sent = relationship("Notifications", foreign_keys="[Notifications.notification_from]",
                                      back_populates="sender")
    salary_history = relationship("SalaryHistory", back_populates="employee")
    login_logs = relationship("LoginLog", back_populates="employee")
    # One-to-many: manager → subordinates
    subordinates = relationship(
        "Employee",
        back_populates="manager",
        foreign_keys="[Employee.reporting_manager_id]"
    )

    # Many-to-one: employee → manager
    manager = relationship(
        "Employee",
        remote_side="[Employee.id]",
        back_populates="subordinates",
        foreign_keys="[Employee.reporting_manager_id]"
    )

    def set_password(self, password):
        self.password_hash = pbkdf2_sha256.hash(password)

    def check_password(self, password):
        return pbkdf2_sha256.verify(password, self.password_hash)

    @classmethod
    def admin_exist(cls, role_id):
        with get_db() as db_session:
            result = (
                db_session.query(cls).filter(cls.department_id == role_id).first()
            )
        return result


class Company(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    owner_id = Column(String, ForeignKey('owner.id'))
    name = Column(String, unique=True, index=True, nullable=False)
    registered_name = Column(String, nullable=True)
    logo = Column(Integer, ForeignKey('employees_documents.id'), nullable=True)
    banner_image = Column(Integer, ForeignKey('employees_documents.id'), nullable=True)
    about = Column(String, nullable=True)
    website = Column(String)
    phone = Column(String, nullable=True)
    email = Column(String)
    PAN = Column(String, nullable=True)
    GST = Column(String, nullable=True)
    office_address = Column(String)
    founding_date = Column(Date, nullable=True)
    is_deleted = Column(Boolean, default=False)
    employee_count = Column(Enum(EmployeeCountEnum, name="employeecountenum"))
    industry_type = Column(Enum(IndustryTypeEnum, name="industrytypeenum"))
    # Relationships
    email_config = relationship("CompanyEmailConfig", back_populates="company", uselist=False)
    storage_config = relationship("CompanyStorageConfig", back_populates="company", uselist=False)
    payroll_rules = relationship("CompanyRule", back_populates="company")
    owner = relationship("Owner", back_populates="companies")
    social_accounts = relationship("CompanySocialAccount")



class CompanyLeaders(Base):
    __tablename__ = "company_leaders"
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey('companies.id'))
    employee_id = Column(String, ForeignKey('employees.id'))
    profile_image_id = Column(Integer, ForeignKey('employees_documents.id'))


class SalaryComponents(Base):
    __tablename__ = "salary_components"
    id = Column(Integer, primary_key=True, index=True)
    component = Column(String, unique=True, index=True)
    percentage = Column(Double)
    is_deduction = Column(Boolean)
    is_fixed = Column(Boolean)
    company_salary_structure_id = Column(Integer, ForeignKey('company_salary_structure.id'))
    salary_structure = relationship("CompanySalaryStructure", back_populates="components")

class EmployeeLeavesComments(Base):
    __tablename__ = "employee_leaves_comments"
    id = Column(Integer, primary_key=True, index=True)
    leave_id = Column(Integer, ForeignKey('employee_leaves.id'))
    comment_by = Column(String, ForeignKey('employees.id'))
    comments = Column(String)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class EmployeeAttendance(Base):
    __tablename__ = "employee_attendance"
    id = Column(Integer, primary_key=True, index=True)
    check_in = Column(DateTime)
    check_out = Column(DateTime)
    check_out_comment = Column(String)
    attendance_date = Column(DateTime)
    employees_id = Column(String, ForeignKey('employees.id'))
    is_half_day = Column(Boolean, default=False)
    is_web_checkin = Column(Boolean, default=False)
    is_office_checkin = Column(Boolean, default=False)
    check_in_type = Column(Enum(EmployeeCheckInType))
    updated_at=Column(DateTime, server_default=func.now())
    created_at=Column(DateTime, server_default=func.now())
    created_by=Column(String, ForeignKey('employees.id'))
    updated_by=Column(String, ForeignKey('employees.id'))


class EmployeeAttendanceByMonth(Base):
    __tablename__ = "employee_attendance_by_month"
    id = Column(Integer, primary_key=True, index=True)
    employees_id = Column(String, ForeignKey('employees.id'))
    month = Column(Integer)
    year = Column(Integer)
    total_working_days = Column(Float)
    total_present_days = Column(Float)
    total_absent_days = Column(Float)
    total_LWP = Column(Float)
    total_weekly_off = Column(Float)
    total_holidays = Column(Float)
    total_WFH = Column(Float)
    total_paid_leaves = Column(Float)
    daily_logs = Column(JSON, default={})

    __table_args__ = (
        UniqueConstraint("employees_id", "month", "year", name="uq_employee_month_year"),
    )


class ResignationStatus(enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"
    RETAINED = "RETAINED"
    RELEASED = "RELEASED"


class ReleaseType(enum.Enum):
    STANDARD = "STANDARD"  # Released on planned last working day
    EARLY = "EARLY"  # Released before planned last working day
    TERMINATED = "TERMINATED"  # Forceful/disciplinary release, op


class EmployeeResignation(Base):
    __tablename__ = "employee_resignation"
    id = Column(Integer, primary_key=True, index=True)
    employees_id = Column(String, ForeignKey('employees.id'))
    resignation_date = Column(Date, nullable=False)  # Date when resignation was submitted
    last_working_day = Column(Date, nullable=True)
    reason = Column(Text, nullable=True)  # Reason provided by employee
    status = Column(Enum(ResignationStatus), default=ResignationStatus.PENDING)
    feedback = Column(Text, nullable=True)  # Exit feedback if any
    created_at = Column(Date, nullable=False)  # When resignation was created
    updated_at = Column(Date, nullable=True)  # Last updated timestamp
    approved_by = Column(String, ForeignKey('employees.id'), nullable=True)  # Who approved
    # Retention-related fields
    retained_on = Column(Date, nullable=True)  # Date when retention decision was made
    retention_reason = Column(Text, nullable=True)  # Why the employee was retained
    retained_by = Column(String, ForeignKey('employees.id'), nullable=True)  # Who convinced them to stay
    # Release-related fields
    release_type = Column(Enum(ReleaseType), nullable=True)  # Type of release
    actual_release_date = Column(Date, nullable=True)  # Actual release date
    release_approved_by = Column(String, ForeignKey('employees.id'), nullable=True)
    early_release_reason = Column(Text, nullable=True)  # If early released, why?

    # Add the relationship
    employee = relationship("Employee", foreign_keys=[employees_id], backref="resignations")


class EmployeeDailyTimeLog(Base):
    __tablename__ = "employee_daily_timelog"
    id = Column(Integer, primary_key=True, index=True)
    attendance_date = Column(DateTime)
    employees_id = Column(String, ForeignKey('employees.id'))
    task_title = Column(String, nullable=True)
    spent_hours = Column(Float, nullable=True)
    status = Column(String, default="created")
    tasks = Column(String, ForeignKey("tasks.id"), nullable=True)
    sub_tasks = Column(String, ForeignKey("subtasks.id"), nullable=True)
    info = Column(String)
    project_id = Column(Integer, ForeignKey('projects.id'))


class EmployeeLeavesType(Base):
    __tablename__ = "employee_leaves_type"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    info = Column(String)
    code = Column(String, nullable=True)
    is_paid = Column(Boolean, default=False)
    allocation_type = Column(String, nullable=True)
    allocation_value = Column(Integer, nullable=True)
    accrual_type = Column(String, nullable=True)
    carry_forward_allowed = Column(Boolean, default=False)
    carry_forward_max = Column(Integer, nullable=True)
    encashment_allowed = Column(Boolean, default=False)
    encashment_rule = Column(String)
    is_active = Column(Boolean, default=True)
    category = Column(String)
    company_id = Column(Integer, ForeignKey('companies.id'))
    leave_policy = relationship("LeavePolicy", back_populates="employee_leaves_type", uselist=False, cascade="all, delete-orphan")


class EmployeeLeavesBalance(Base):
    __tablename__ = "employee_leaves_balance"
    id = Column(Integer, primary_key=True, index=True)
    employees_id = Column(String, ForeignKey('employees.id'))
    leave_type = Column(Integer, ForeignKey('employee_leaves_type.id'))
    credit_date = Column(DateTime)
    balance = Column(Double)
    comments = Column(String)
    is_deleted = Column(Boolean, default=False)


class EmployeeLeaves(Base):
    __tablename__ = "employee_leaves"
    id = Column(Integer, primary_key=True, index=True)
    employees_id = Column(String, ForeignKey('employees.id'))
    leave_status = Column(String, default="Applied")
    leave_type = Column(Integer, ForeignKey('employee_leaves_type.id'))
    leave_reason = Column(String)
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    total_days = Column(Double)
    is_approved = Column(Boolean, default=False)
    approved_by = Column(String, ForeignKey('employees.id'))
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    is_first_half_leave = Column(Boolean, default=False)
    is_second_half_leave = Column(Boolean, default=False)


class SalaryPayroll(Base):
    __tablename__ = "salary_payroll"
    id = Column(Integer, primary_key=True, index=True)
    employees_id = Column(String, ForeignKey('employees.id'))
    batch_id = Column(Integer, ForeignKey("salary_payroll_report.id"))
    payment_date = Column(DateTime)
    days_paid = Column(Double)
    days_present = Column(Double)
    days_absent = Column(Double)
    deducted_paid_leaves = Column(Double, default=0)
    balance_leave = Column(Double)
    LWP = Column(Double)
    holidays = Column(Double)
    week_off_count = Column(Double)
    total_earnings = Column(Double)
    total_deduction = Column(Double)
    pay_status = Column(Enum(PayStatusEnum))
    earnings_breakdown = Column(JSON)
    deduction_breakdown = Column(JSON)
    is_approved = Column(Boolean, default=False)
    is_calculated = Column(Boolean, default=False)
    approved_by = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime)
    comment = Column(String)
    daily_ctc = Column(Double)
    divide_by_days = Column(Integer)

    # ✅ use class name, not table name
    batch = relationship("SalaryPayrollReport", back_populates="payrolls")


class SalaryPayrollReport(Base):
    """
        Represents one payroll run for a company in a given month/year.
        Example: Sept 2025 payroll for Company X
        """
    __tablename__ = "salary_payroll_report"
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey('companies.id'))
    total_employees = Column(Integer)
    processed_employees = Column(Integer, default=0)
    failed_employees = Column(Integer, default=0)
    earnings = Column(Double)
    month = Column(Integer)
    year = Column(Integer)
    deduction = Column(Double)
    earnings_breakdown = Column(JSON)
    deduction_breakdown = Column(JSON)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime)

    # ✅ reverse relation
    payrolls = relationship("SalaryPayroll", back_populates="batch")


class SalaryHistory(Base):
    __tablename__ = "salary_history"
    id = Column(Integer, primary_key=True, index=True)
    company_data = Column(JSON)
    employees_id = Column(String, ForeignKey('employees.id'))
    CTC = Column(Double)
    base = Column(Double)
    HRA = Column(Double)
    leave_travel_allowance = Column(Double)
    variable = Column(Double)
    variable_comment = Column(String)
    bonus = Column(Double)
    bonus_comment = Column(String)
    medical = Column(Double)
    education = Column(Double)
    conveyance = Column(Double)
    pf = Column(Double, default=0)
    gratuity = Column(Double, default=0)
    salary_start_date = Column(DateTime)
    salary_end_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime)
    is_deleted = Column(Boolean, default=False)
    is_active_salary = Column(Boolean, default=False)
    is_salary_verified = Column(Boolean, default=False)
    month_difference = Column(Integer, default=0)
    employee = relationship("Employee", back_populates="salary_history")
    company_salary_structure_id = Column(Integer, ForeignKey("company_salary_structure.id"), nullable=True)

class EmployeeBankDetail(Base):
    __tablename__ = "employee_bank_details"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey('employees.id'))
    ifsc_code = Column(String(12))
    number = Column(String(18), unique=True, index=True)
    bank_name = Column(String(50))
    branch_name = Column(String(50))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())

    employee = relationship("Employee", back_populates="employee_bank_detail")


class EmployeeEmailAccount(Base):
    __tablename__ = "employee_email_accounts"

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey('employees.id'), unique=True, index=True, nullable=False)
    email = Column(String(100), nullable=False)
    password = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    employee = relationship("Employee", back_populates="employee_email_account")


class Holiday(Base):
    __tablename__ = "holidays"
    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, index=True)
    name = Column(String)


class Roles(Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    company_id = Column(Integer, ForeignKey('companies.id'))
    description = Column(String, nullable=True)
    permissions = relationship("Permission", back_populates="role",cascade="all, delete-orphan")

class EmployeeRoles(Base):
    __tablename__ = "employees_roles"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey('employees.id'))
    role_id = Column(Integer, ForeignKey('roles.id'))


class Resource(Base):
    __tablename__ = "resources"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    is_menu = Column(Boolean)


class RolesResource(Base):
    __tablename__ = "roles_resources"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    role_id = Column(Integer, ForeignKey('roles.id'))
    resource_id = Column(Integer, ForeignKey('resources.id'))


class Permission(Base):
    __tablename__ = "permission"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    add = Column(Boolean, default=False)
    view = Column(Boolean, default=False)
    view_all = Column(Boolean, default=False)
    view_team = Column(Boolean, default=False)
    edit = Column(Boolean, default=False)
    edit_all = Column(Boolean, default=False)
    edit_team = Column(Boolean, default=False)
    delete = Column(Boolean, default=False)
    delete_all = Column(Boolean, default=False)
    delete_team = Column(Boolean, default=False)
    allow_sensitive = Column(Boolean, default=False)
    resource_id = Column(Integer, ForeignKey('resources.id'))
    role_id = Column(Integer, ForeignKey('roles.id'))
    role = relationship("Roles", back_populates="permissions")
    resource = relationship("Resource")

class Assets(Base):
    __tablename__ = "assets"
    id = Column(Integer, primary_key=True, index=True)
    asset_invoice_number = Column(String)
    asset_number = Column(String)
    asset_purchase = Column(Date)
    asset_serial_number = Column(String)
    asset_type = Column(Integer, ForeignKey('asset_type.id'))
    asset_warranty_expires_date = Column(Date)
    asset_invoice_id = Column(Integer, ForeignKey('employees_documents.id'))
    asset_image_id = Column(Integer, ForeignKey('employees_documents.id'))
    asset_model = Column(String)
    asset_brand = Column(String)
    asset_company_name = Column(String)
    asset_config = Column(String)
    asset_cost = Column(String)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    is_deleted = Column(Boolean, default=False)
    status = Column(Enum(AssetStatusEnum))
    company_id = Column(Integer, ForeignKey('companies.id'))
    asset_all_documents = Column(ARRAY(Integer))


class EmployeeAsset(Base):
    __tablename__ = "employee_assets"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey('employees.id'))
    asset_id = Column(Integer, ForeignKey('assets.id'))
    assigned_date = Column(Date)
    asset_released_date = Column(Date)
    asset_assigned_condition = Column(String)
    asset_released_condition = Column(String)
    asset_allocation_form_id = Column(Integer, ForeignKey('employees_documents.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    type = Column(String)
    reason = Column(String)
    employee = relationship("Employee", back_populates="assets")


class AssetActivity(Base):
    __tablename__ = "asset_activity"
    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey('assets.id'), nullable=False)
    employee_id = Column(String, ForeignKey('employees.id'))
    assigned_date = Column(Date)
    assignee_id = Column(String, ForeignKey('employees.id'))
    description = Column(String)
    status = Column(Enum(AssetActivityEnum))
    asset_condition = Column(String)
    asset_image_id = Column(ARRAY(Integer))
    asset_edited_fields = Column(ARRAY(String))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class DocumentTypes(Base):
    __tablename__ = "document_types"
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String)
    type = Column(String)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class Posts(Base):
    __tablename__ = 'posts'
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    description = Column(String)
    employee_id = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    is_deleted = Column(Boolean, default=False)


class PostComments(Base):
    __tablename__ = 'post_comments'
    id = Column(Integer, primary_key=True, index=True)
    comment = Column(String)
    post_id = Column(Integer, ForeignKey('posts.id'))
    employee_id = Column(String, ForeignKey('employees.id'))
    comment_image = Column(ARRAY(Integer))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    is_deleted = Column(Boolean, default=False)


class PostReactions(Base):
    __tablename__ = 'post_reactions'
    id = Column(Integer, primary_key=True, index=True)
    likes = Column(Integer)
    reactions = Column(String)
    post_id = Column(Integer, ForeignKey('posts.id'))
    employee_id = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class PostImage(Base):
    __tablename__ = 'post_image'
    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey('posts.id'))
    img_id = Column(Integer, ForeignKey('employees_documents.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class EmployeePolicy(Base):
    __tablename__ = "employee_policy"
    id = Column(Integer, primary_key=True, index=True)
    policy_text = Column(String)
    policy_type = Column(String)
    created_by = Column(String, ForeignKey('employees.id'))
    updated_by = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class ToDo(Base):
    __tablename__ = "todo"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    description = Column(String)
    task_type = Column(Enum(TodoTaskTypeEnum))
    priority = Column(Enum(TodoPriorityEnum))
    order_of_execution = Column(String)
    task_ticket_no = Column(String)
    task_ticket_reference_url = Column(String)
    task_ticket_status = Column(String)
    task_status = Column(String)
    assignee = Column(String, ForeignKey('employees.id'))
    reporter = Column(String, ForeignKey('employees.id'))
    watcher = Column(String, ForeignKey('employees.id'))
    due_date = Column(Date)
    estimated_hours = Column(Float)
    eta_date = Column(Date)
    start_date = Column(Date)
    end_date = Column(Date)
    is_blocker = Column(Boolean, default=False)
    blocker_reason = Column(String)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    is_deleted = Column(Boolean, default=False)
    assignee_employee = relationship("Employee", foreign_keys=[assignee], back_populates="todos_as_assignee")
    reporter_employee = relationship("Employee", foreign_keys=[reporter], back_populates="todos_as_reporter")
    watcher_employee = relationship("Employee", foreign_keys=[watcher], back_populates="todos_as_watcher")


class EmployeeDeduction(Base):
    __tablename__ = "employee_deduction"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    is_every_month = Column(Boolean, default=True)
    amount = Column(Double)
    employee_id = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    is_manual_monthly_deduction = Column(Boolean, default=False)


class Leads(Base):
    __tablename__ = "leads"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    first_name = Column(String)
    middle_name = Column(String)
    last_name = Column(String)
    personal_phone = Column(String)
    personal_email = Column(String)
    dob = Column(DateTime)
    facebook = Column(String)
    linkedin = Column(String)
    source = Column(String)
    instagram = Column(String)
    twitter = Column(String)
    quality_of_lead = Column(String)
    lead_active_on = Column(String)
    active_status = Column(String)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class LeadContact(Base):
    __tablename__ = "lead_contacts"
    id = Column(Integer, primary_key=True, index=True)
    official_email = Column(String)
    official_phone = Column(String)
    lead_id = Column(String, ForeignKey('leads.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class LeadsBusiness(Base):
    __tablename__ = "leads_business"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    industry = Column(String)
    services_tag = Column(String)
    website = Column(String)
    team_size = Column(String)
    address = Column(String)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class LeadInteractions(Base):
    __tablename__ = "leads_interactions"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String, ForeignKey('leads.id'))
    interaction_type = Column(String)
    interaction_date = Column(DateTime)
    notes = Column(String)
    interaction_conclusion = Column(DateTime)
    interaction_by = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, index=True)
    project_number = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    description = Column(Text, nullable=True)
    owner_id = Column(String, ForeignKey("employees.id"))
    status = Column(String, default="created")
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    progress_percentage = Column(Float, default=0)


class ProjectReportingInfo(Base):
    __tablename__ = "project_reporting_info"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_project_reporting_info_project_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    daily_reporting_email = Column(String, nullable=True)
    weekly_reporting_email = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class ProjectSMTPInfo(Base):
    __tablename__ = "project_smtp_info"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_project_smtp_info_project_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    smtp_host = Column(String, nullable=False)
    smtp_port = Column(Integer, nullable=False)
    smtp_username = Column(String, nullable=True)
    smtp_password = Column(String, nullable=True)
    from_name = Column(String, nullable=False)
    from_email = Column(String, nullable=False)
    reply_to_email = Column(String, nullable=True)
    encryption = Column(Enum(SMTPEncryptionEnum), nullable=False)
    use_smtp_authentication = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    def set_smtp_password(self, password):
        self.smtp_password = encrypt_secret(password)

    def check_smtp_password(self, password):
        decrypted_password = decrypt_secret(self.smtp_password)
        return bool(decrypted_password and decrypted_password == password)

    def get_smtp_password(self):
        return decrypt_secret(self.smtp_password)


class ProjectTeamMember(Base):
    __tablename__ = "project_team_members"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    team_member_id = Column(String, ForeignKey('employees.id'), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class ProjectEpic(Base):
    __tablename__ = "epics"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    epic_number = Column(String, unique=True, index=True)
    labels = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    description = Column(Text, nullable=True)
    status = Column(String, default="created")
    priority = Column(String, default="low")
    estimation = Column(Float, nullable=True)
    estimation_unit = Column(String, default="hours", nullable=True)
    progress_percentage = Column(Float, default=0)
    prerequisite_epic = Column(String, ForeignKey("epics.id"), nullable=True)
    owner_id = Column(String, ForeignKey("employees.id"))
    project_id = Column(Integer, ForeignKey("projects.id"))
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class EpicAttachment(Base):
    __tablename__ = "epic_attachments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    epic_id = Column(String, ForeignKey("epics.id"), nullable=True)
    url = Column(String)


class EpicComment(Base):
    __tablename__ = "epic_comments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    epics_id = Column(String, ForeignKey("epics.id"))
    comment = Column(Text)
    owner_id = Column(String, ForeignKey("employees.id"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class EpicCommentMentions(Base):
    __tablename__ = "epic_comment_mentions"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    epic_comment_id = Column(String, ForeignKey("epic_comments.id"))
    mentions = Column(String, ForeignKey("employees.id"))


class Story(Base):
    __tablename__ = "stories"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    story_number = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    description = Column(Text, nullable=True)
    labels = Column(String, unique=True, index=True)
    status = Column(String, default="created")
    priority = Column(String, default="low")
    progress_percentage = Column(Float, default=0)
    estimation = Column(Float, nullable=True)
    estimation_unit = Column(String, default="hours", nullable=True)
    prerequisite_story = Column(String, ForeignKey("stories.id"), nullable=True)
    epic_id = Column(String, ForeignKey("epics.id"))
    owner_id = Column(String, ForeignKey("employees.id"))
    assigned_to = Column(String, ForeignKey("employees.id"))
    reviewed_by = Column(String, ForeignKey("employees.id"))
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class StoryAttachment(Base):
    __tablename__ = "story_attachments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    story_id = Column(String, ForeignKey("stories.id"), nullable=True)
    url = Column(String)


class StoryComment(Base):
    __tablename__ = "story_comments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    story_id = Column(String, ForeignKey("stories.id"))
    comment = Column(Text, nullable=True)
    owner_id = Column(String, ForeignKey("employees.id"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class StoryCommentMentions(Base):
    __tablename__ = "story_comment_mentions"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    story_comment_id = Column(String, ForeignKey("story_comments.id"))
    mentions = Column(String, ForeignKey("employees.id"))


class Task(Base):
    __tablename__ = "tasks"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    tasks_number = Column(String, unique=True, index=True, nullable=True)
    name = Column(String, index=True)
    description = Column(Text, nullable=True)
    labels = Column(String, unique=True, index=True, nullable=True)
    status = Column(String, default="created")
    progress_percentage = Column(Float, default=0)
    priority = Column(String, default="none")
    estimation = Column(Float, nullable=True)
    estimation_unit = Column(String, default="hours", nullable=True)
    prerequisite_tasks = Column(String, ForeignKey("tasks.id"), nullable=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    story_id = Column(String, ForeignKey("stories.id"), nullable=True)
    owner_id = Column(String, ForeignKey("employees.id"), nullable=True)
    assigned_to = Column(String, ForeignKey("employees.id"), nullable=True)
    reviewed_by = Column(String, ForeignKey("employees.id"), nullable=True)
    due_date = Column(DateTime)
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class TaskAttachment(Base):
    __tablename__ = "task_attachments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    tasks_id = Column(String, ForeignKey("tasks.id"), nullable=True)
    url = Column(String)
    updated_at = Column(DateTime, server_default=func.now())


class TaskComment(Base):
    __tablename__ = "task_comments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    task_id = Column(String, ForeignKey("tasks.id"), nullable=True)
    comment = Column(Text, nullable=True)
    owner_id = Column(String, ForeignKey("employees.id"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class TaskCommentMentions(Base):
    __tablename__ = "task_comment_mentions"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    task_comment_id = Column(String, ForeignKey("task_comments.id"))
    mentions = Column(String, ForeignKey("employees.id"))


class SubTask(Base):
    __tablename__ = "subtasks"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    subtask_number = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    description = Column(Text, nullable=True)
    labels = Column(String, unique=True, index=True)
    status = Column(String, default="created")
    priority = Column(String, default="low")
    progress_percentage = Column(Float, default=0)
    estimation = Column(Float, nullable=True)
    estimation_unit = Column(String, default="hours", nullable=True)
    prerequisite_subtasks = Column(String, ForeignKey("subtasks.id"), nullable=True)
    task_id = Column(String, ForeignKey("tasks.id"))
    owner_id = Column(String, ForeignKey("employees.id"))
    assigned_to = Column(String, ForeignKey("employees.id"))
    reviewed_by = Column(String, ForeignKey("employees.id"))
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    due_date = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class SubtaskAttachment(Base):
    __tablename__ = "subtasks_attachments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    subtasks_id = Column(String, ForeignKey("subtasks.id"), nullable=True)
    url = Column(String)


class SubtaskComment(Base):
    __tablename__ = "subtasks_comments"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    subtask_id = Column(String, ForeignKey("subtasks.id"))
    comment = Column(Text, nullable=True)
    owner_id = Column(String, ForeignKey("employees.id"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class SubTaskCommentMentions(Base):
    __tablename__ = "subtask_comment_mentions"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    subtask_comment_id = Column(String, ForeignKey("subtasks_comments.id"))
    mentions = Column(String, ForeignKey("employees.id"))


class EmployeeHistory(Base):
    __tablename__ = "employee_history"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey("employees.id"))
    event_name = Column(String)
    event_date = Column(Date)
    expected_event_date = Column(Date, nullable=True)
    allow_login = Column(Boolean, nullable=True)
    account_status = Column(Enum(StatusEnum), nullable=True)
    required_daily_checkin_checkouts = Column(Boolean)
    credit_leaves = Column(Boolean)
    allow_paid_leaves = Column(Boolean, nullable=True)
    payment_date = Column(Date, nullable=True)
    payment_status = Column(Enum(PayStatusEnum), nullable=True)
    amount = Column(Float, nullable=True)
    remark = Column(Text)
    employment_type = Column(Enum(EmployeeType), nullable=True)


class Owner(Base):
    __tablename__ = "owner"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    phone = Column(String)
    email = Column(String(50), unique=True, nullable=False)
    username = Column(String(20), unique=True, nullable=False)
    password_hash = Column(String, nullable=True)
    is_phone_verified = Column(Boolean, nullable=True)
    is_email_verified = Column(Boolean, nullable=True)
    is_password_changed = Column(Boolean, nullable=True)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    companies = relationship("Company", back_populates="owner")

    def set_password(self, password):
        self.password_hash = pbkdf2_sha256.hash(password)

    def check_password(self, password):
        return pbkdf2_sha256.verify(password, self.password_hash)


class AssetType(Base):
    __tablename__ = "asset_type"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    image_url = Column(String)
    company_id = Column(Integer, ForeignKey('companies.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    deleted_at = Column(DateTime)
    created_by = Column(String)
    updated_by = Column(String)
    deleted_by = Column(String)
    is_deleted = Column(Boolean, default=False)


class EmployeeCompaniesReference(Base):
    __tablename__ = "employee_companies_reference"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    employee_company_id = Column(Integer, ForeignKey('employee_companies.id'), nullable=False)

    name = Column(String, nullable=False)
    designation = Column(String, nullable=False)
    email = Column(String, nullable=False)
    mobile_number = Column(String, nullable=False)

    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    employee_company = relationship("EmployeeCompanies", back_populates="references")


class EmploymentType(Base):
    __tablename__ = "employment_type"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, index=True)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class EmployeeEmploymentType(Base):
    __tablename__ = "employee_employment_type"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    employee_id = Column(String, ForeignKey("employees.id"))
    employment_type_id = Column(Integer, ForeignKey("employment_type.id"))
    start_date = Column(DateTime, server_default=func.now())
    end_date = Column(DateTime, nullable=True, server_default=func.now())
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class EmployeeEmploymentTypeDocs(Base):
    __tablename__ = "employee_employment_type_documents"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    employment_type_id = Column(Integer, ForeignKey("employee_employment_type.id"))
    document_url = Column(String, index=True)
    document_type = Column(String)
    document_name = Column(String)
    document_key = Column(String, nullable=True)
    is_verified = Column(Boolean, default=False)
    comment = Column(String)
    verified_by = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class LeaveType(Base):
    __tablename__ = "leave_type"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, index=True)
    employment_type_id = Column(Integer, ForeignKey("employment_type.id"))
    credit = Column(Double, default=0)
    frequency_type = Column(String(50), nullable=False)  # e.g., 'monthly', 'yearly'
    specific_date = Column(Date, nullable=True)  # Optional for specific dates
    day_of_month = Column(Integer, nullable=True)  # E.g., 15th of each month
    month_of_year = Column(Integer, nullable=True)  # E.g., 1 for January
    interval = Column(Integer, nullable=True)  # E.g., every N months
    last_execution = Column(DateTime, nullable=True)
    next_execution = Column(DateTime, nullable=True)
    policy = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class LeaveTypeApplicableTo(Base):
    __tablename__ = "leave_type_applicable"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    leave_type_id = Column(Integer, ForeignKey("leave_type.id"))
    employment_type_id = Column(Integer, ForeignKey("employment_type.id"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


# Execution Logs table
class ExecutionLog(Base):
    __tablename__ = 'execution_logs'
    id = Column(Integer, primary_key=True)
    schedule_id = Column(Integer, ForeignKey('leave_type.id'), nullable=False)
    executed_at = Column(DateTime, server_default=func.now())
    success = Column(Boolean, default=True)
    message = Column(String(255), nullable=True)
    leave_type = relationship('LeaveType')


class WFHCheckInLog(Base):
    __tablename__ = "wfh_check_in_logs"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey("employees.id"), nullable=False)
    date = Column(Date, nullable=False)
    type = Column(String(255), nullable=False)


class EmployeeEarning(Base):
    __tablename__ = "employee_earning"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    is_every_month = Column(Boolean, default=True)
    amount = Column(Double)
    employee_id = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    is_manual_monthly_earning = Column(Boolean, default=False, nullable=False)


class LoginLog(Base):
    __tablename__ = "login_logs"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    employee_id = Column(String, ForeignKey("employees.id"), nullable=True, index=True)
    ip = Column(String, nullable=True)
    device = Column(String, nullable=True)
    device_id = Column(String, nullable=True)
    user_agent = Column(Text, nullable=True)
    login_time = Column(DateTime, server_default=func.now(), nullable=True, index=True)
    region_name = Column(String, nullable=True)
    country = Column(String, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    isp = Column(String, nullable=True)
    org = Column(String, nullable=True)
    is_suspicious_network = Column(Boolean, nullable=True, default=False)
    username = Column(String, nullable=True)
    password = Column(String, nullable=True)
    session_id = Column(String, nullable=True)

    employee = relationship("Employee", back_populates="login_logs")


class NotificationChannelEnum(str, enum.Enum):
    EMAIL = "email"
    SMS = "sms"
    MOBILE = "mobile"
    INAPP = "inapp"


class Notifications(Base):
    __tablename__ = "notifications"
    id = Column(String, primary_key=True, index=True, unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    notification_to = Column(String, ForeignKey('employees.id'), nullable=True)
    title = Column(String)
    message = Column(Text)
    notification_from = Column(String, ForeignKey('employees.id'), nullable=True)
    notification_expiry = Column(DateTime, nullable=True)
    auto_delete_date = Column(DateTime, nullable=True)
    notification_type = Column(String)
    status = Column(String, default="unread")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    channel = Column(
        Enum(NotificationChannelEnum, name="notificationchannelenum"),
        default=NotificationChannelEnum.INAPP,
        nullable=False
    )
    is_read = Column(Boolean, default=False)
    # Link to resource
    resource_type = Column(String, nullable=True)  # e.g. "leave", "post", "attendance"
    resource_id = Column(String, nullable=True)  # e.g. Leave.id, Post.id, etc.
    action_url = Column(String, nullable=True)  # e.g. "/leaves/123" or full URL

    # Media support
    image_url = Column(String, nullable=True)  # Thumbnail/banner
    file_url = Column(String, nullable=True)  # PDF, DOCX, etc.
    file_type = Column(String, nullable=True)  # e.g., "pdf", "jpg"
    recipient = relationship(
        "Employee",
        foreign_keys=[notification_to],
        back_populates="notifications_received"
    )

    sender = relationship(
        "Employee",
        foreign_keys=[notification_from],
        back_populates="notifications_sent"
    )


class OtpVerification(Base):
    __tablename__ = "otp_verification"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    otp = Column(String)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    otp_expiry_time = Column(DateTime)


class CompanyRule(Base):
    __tablename__ = "company_rules"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, unique=True)
    workdays = Column(ARRAY(String), nullable=True)
    min_half_day_hours = Column(Float, nullable=True)
    min_full_day_hours = Column(Float, nullable=True)
    probation_months = Column(Integer, nullable=True)
    lwp_enabled = Column(Boolean, default=True)
    salary_calc_type = Column(Enum(SalaryCalculationType), default=SalaryCalculationType.MONTH_DAYS)
    fixed_days = Column(Integer, nullable=True)
    extra_rules = Column(JSON, nullable=True)
    company = relationship("Company", back_populates="payroll_rules")


class Workflows(Base):
    __tablename__ = "workflows"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String)
    description = Column(String)
    module_name = Column(String)  # (attendance, leave_requests, documents, payroll, etc.)
    created_by = Column(String, ForeignKey('employees.id'), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    workflow_steps = relationship("WorkflowSteps",back_populates="workflow", cascade="all, delete-orphan")


class WorkflowSteps(Base):
    __tablename__ = "workflow_steps"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=False)
    step_name = Column(String)
    step_order = Column(Integer, default=1)  # (1, 2, 3 ...)
    approver_role = Column(String)  # (Reporting Manager, HR)
    approval_type = Column(String, default="Optional")  # (Mandatory / Optional)
    sla_days = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    workflow = relationship("Workflows", back_populates="workflow_steps")
    
class WorkflowInstance(Base):  # (Overall status - 1 entry per record)
    __tablename__ = "workflow_instance"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=False)
    current_step = Column(Integer, ForeignKey("workflow_steps.id"), nullable=False)  # (1, 2, 3 ...)
    module_name = Column(String)
    record_id = Column(String)  # (the ID of row in attendance/leave/documents/payroll etc.)
    created_by = Column(String, ForeignKey('employees.id'))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())
    status = Column(String, default="Pending")  # (Pending, Approved, Rejected, Cancelled)


class WorkflowApprovals(Base):  # (Steps of instance)
    __tablename__ = "workflow_approvals"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    workflow_instance_id = Column(Integer, ForeignKey("workflow_instance.id"), nullable=False)
    workflow_steps = Column(Integer, ForeignKey("workflow_steps.id"), nullable=False)
    approver_id = Column(String, ForeignKey('employees.id'))
    workflow_step_status = Column(String, default="Pending")  # (Pending, Approved, Rejected, Cancelled)
    approval_status = Column(String, default="Pending")   # (Pending, Done)
    comments = Column(String)
    due_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class CompanyGeolocation(Base):
    __tablename__ = "company_geolocation"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    address = address = Column(JSON, nullable=True)
    is_deleted = Column(Boolean, default=False)
    deleted_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class CompanyEmailConfig(Base):
    __tablename__ = "company_email_configs"

    id = Column(BigInteger, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False)
    provider_name = Column(String(100), nullable=False)
    smtp_host = Column(String(255))
    smtp_port = Column(String(10))
    username = Column(String(255))
    password = Column(Text) # store encrypted
    sender_email = Column(String(255))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationship
    company = relationship("Company", back_populates="email_config")


class CompanyStorageConfig(Base):
    __tablename__ = "company_storage_configs"

    id = Column(BigInteger, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False)
    provider_name = Column(String(100), nullable=False)
    access_key = Column(String(255))
    secret_key = Column(Text)
    bucket_name = Column(String(255))
    region = Column(String(100))
    endpoint_url = Column(String(255))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationship
    company = relationship("Company", back_populates="storage_config")


class AssetRequest(Base):
    __tablename__ = "asset_request"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    created_by = Column(String, nullable=False)
    asset_type = Column(Integer, ForeignKey('asset_type.id'), nullable=False)
    description = Column(String, nullable=True)
    reason = Column(String, nullable=True)
    is_approve = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    

class CompanySocialAccount(Base):
    __tablename__ = "company_social_account"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    platform_name = Column(String)
    url = Column(String)
    created_by = Column(String)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    
class CompanySalaryStructure(Base):
    __tablename__ = "company_salary_structure"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False)
    from_amount = Column(Integer)
    to_amount = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    components = relationship("SalaryComponents", back_populates="salary_structure", cascade="all, delete-orphan")
    
    
class LeavePolicy(Base):
    __tablename__ = "leave_policies"

    id = Column(Integer, primary_key=True, index=True)
    leave_type_id = Column(Integer,ForeignKey("employee_leaves_type.id", ondelete="CASCADE"),nullable=False)
    company_id = Column(Integer,ForeignKey("companies.id"),nullable=False)
    allow_probation = Column(Boolean, default=False)
    allow_confirmed = Column(Boolean, default=True)
    allow_contract = Column(Boolean, default=False)
    allow_intern = Column(Boolean, default=False)
    approval_required = Column(Boolean, default=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    employee_leaves_type = relationship("EmployeeLeavesType", back_populates="leave_policy")
    
