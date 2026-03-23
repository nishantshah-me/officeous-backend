# app/api/employee/schemas.py
from datetime import datetime, date, time
from typing import List, Optional, Union, Annotated

from fastapi import HTTPException
from pydantic import BaseModel, Field, EmailStr, constr, model_validator, validator, field_validator

from app.db.models import AttendanceType, LeaveCategory, LeaveEnum, PayStatusEnum, EmployeeCheckInType, EmployeeWorkModeEnum


class EmployeeLogin(BaseModel):
    username: str = Field(..., example="nishant")
    password: str = Field(..., example="Nishant@123")


class EmployeeBase(BaseModel):
    # username: str = Field(..., example="nishant.shah")
    email: Optional[str] = Field(..., example="nishant@hexafoldtech.com")


class EmployeeCreate(BaseModel):
    username: Optional[str] = None
    password: Optional[str] = None
    employee_id: Optional[str] = None
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    mobile_no: Optional[constr(strip_whitespace=True, pattern=r'^[6789]\d{9}$')] = None
    department_id: Optional[int] = None
    job_title: Optional[str] = None
    company: Optional[str] = None
    doj: Optional[date] = None
    reporting_manager_id: Optional[str] = None
    personal_email: Optional[EmailStr] = None
    is_active: Optional[bool] = True
    employment_type: Optional[str] = None


class EmployeeUpdate(EmployeeBase):
    pass


class EmployeeSchema(EmployeeBase):
    id: str


class LeavePolicyCreateSchema(BaseModel):
    # leave_type_id: int
    # company_id: int
    allow_probation: Optional[bool] = False
    allow_confirmed: Optional[bool] = True
    allow_contract: Optional[bool] = False
    allow_intern: Optional[bool] = False
    approval_required: Optional[bool] = True
    workflow_id: Optional[int] = None

class LeavePolicyResponseSchema(LeavePolicyCreateSchema):
    id: int
    
class LeavePolicyUpdateSchema(BaseModel):
    leave_type_id: Optional[int]
    company_id: Optional[int]
    allow_probation: Optional[bool]
    allow_confirmed: Optional[bool]
    allow_contract: Optional[bool]
    allow_intern: Optional[bool]
    approval_required: Optional[bool]
    workflow_id: Optional[int]

class LeaveTypesBaseSchema(BaseModel):
    company_id: int
    name: str
    info: str
    code: str
    is_paid: bool = False
    allocation_type: str
    allocation_value: Optional[int] = None
    accrual_type: str
    carry_forward_allowed: bool = False
    carry_forward_max: Optional[int] =None
    encashment_allowed: bool = False
    encashment_rule: Optional[str] = None
    category: LeaveCategory
    leave_policy: LeavePolicyCreateSchema
    
    @model_validator(mode="after")
    def validate_business_rules(self):

        if self.carry_forward_allowed and self.carry_forward_max is None:
            raise ValueError(
                "carry_forward_max is required when carry_forward_allowed is True"
            )

        if not self.carry_forward_allowed and self.carry_forward_max is not None:
            raise ValueError(
                "carry_forward_max must be null when carry_forward_allowed is False"
            )

        if self.encashment_allowed and not self.encashment_rule:
            raise ValueError(
                "encashment_rule is required when encashment_allowed is True"
            )

        if not self.encashment_allowed and self.encashment_rule is not None:
            raise ValueError(
                "encashment_rule must be null when encashment_allowed is False"
            )

        return self

class LeaveTypesSchema(BaseModel):
    id: int
    company_id: Optional[int]
    name: Optional[str] 
    info: Optional[str]
    code: Optional[str]
    allocation_type: Optional[str] = None
    allocation_value: Optional[int] =None
    accrual_type: Optional[str]
    carry_forward_allowed: Optional[bool]
    carry_forward_max: Optional[int]
    encashment_allowed: Optional[bool]
    encashment_rule: Optional[str]
    category: Optional[LeaveCategory] = None
    is_active: Optional[bool] = None
    is_paid: Optional[bool] = None
    leave_policy: Optional[LeavePolicyResponseSchema] = None

    class Config:
        orm_mode = True

class LeaveTypesUpdateSchema(BaseModel):
    name: Optional[str] = None
    info: Optional[str] = None
    code: Optional[str] = None
    is_paid: Optional[bool] = None
    allocation_type: Optional[str] = None
    allocation_value: Optional[int] = None
    accrual_type: Optional[str] = None
    carry_forward_allowed: Optional[bool] = None
    carry_forward_max: Optional[int] = None
    encashment_allowed: Optional[bool] = None
    encashment_rule: Optional[str] = None
    category: Optional[LeaveCategory] = None
    leave_policy: Optional[LeavePolicyCreateSchema] = None
    
    @model_validator(mode="after")
    def validate_business_rules(self):  
        if self.carry_forward_allowed is not None:
            if self.carry_forward_allowed and self.carry_forward_max is None:
                raise ValueError("carry_forward_max required when carry_forward_allowed is True")

            if not self.carry_forward_allowed and self.carry_forward_max is not None:
                raise ValueError("carry_forward_max must be null when carry_forward_allowed is False")

        if self.encashment_allowed is not None:
            if self.encashment_allowed and not self.encashment_rule:
                raise ValueError("encashment_rule required when encashment_allowed is True")

            if not self.encashment_allowed and self.encashment_rule is not None:
                raise ValueError("encashment_rule must be null when encashment_allowed is False")

        return self

class EmployeeLeavesBalanceBaseSchema(BaseModel):
    employees_id: str
    leave_type: int
    balance: float
    credit_date: date
    comments: Optional[str] = None


class EmployeeLeavesBalanceSchema(BaseModel):
    id: int
    name: str
    comments: Optional[str] = None
    balance: float
    date: Optional[date]


class EmployeeTeamLeaveCommentSchema(BaseModel):
    comment_id: Optional[int] = None
    comment_by: Optional[str] = None
    comments: Optional[str] = None


class EmployeeLeavesBaseSchema(BaseModel):
    employees_id: str
    leave_status: str
    leave_type: str
    leave_reason: Optional[str] = None
    start_date: date
    end_date: date
    total_days: Optional[float] = 0
    is_approved: Optional[Union[bool, str]]
    comments: Optional[List[EmployeeTeamLeaveCommentSchema]] = None
    is_first_half_leave: Optional[bool] = None
    is_second_half_leave: Optional[bool] = None
    created_at: Optional[date] = None


class EmployeeLeavesSchema(EmployeeLeavesBaseSchema):
    id: int
    name: Optional[str] = None

    class Config:
        orm_mode = True


class EmployeeAttendanceSchema(BaseModel):
    attendance_type: str
    leave_type: Optional[str] = None
    employee_id: str
    start_date: datetime
    end_date: datetime
    comment: Optional[str] = None
    is_on_working_week_off: Optional[bool] = False
    is_first_half_leave: Optional[bool] = False
    is_second_half_leave: Optional[bool] = False
    check_in_type: Optional[EmployeeCheckInType] = None


class EmployeeList(BaseModel):
    id: str
    employee_id: Optional[str] = None
    first_name: Optional[str] = None
    email: Optional[str] = None
    mobile_no: Optional[str] = None
    department: Optional[str] = None
    job_title: Optional[str] = None
    reporting_manager: Optional[str] = None
    profile_picture: Optional[str] = None
    reporting_manager_profile_pic: Optional[str] = None
    leave_balance: Optional[float]
    completeness: Optional[float]
    completeness_message: Optional[str] = None
    is_on_probation: Optional[bool]
    is_active: Optional[bool] = True
    doj: Optional[date]
    dob: Optional[date]
    dol: Optional[date]
    work_mode: Optional[str] = None


class EmployeePersonalDetailSchema(BaseModel):
    firstname: Optional[str]
    middlename: Optional[str]
    lastname: Optional[str]
    gender: Optional[str]
    dob: Optional[date]
    blood_group: Optional[str]
    marital_status: Optional[str]
    official_email: Optional[str]
    personal_email: Optional[str]
    mobile_number: Optional[str]
    alternate_mobile_number: Optional[str]
    permanent_address: Optional[dict]
    current_address: Optional[dict]
    PAN: Optional[str] = None
    UAN: Optional[str] = None
    profile_picture: Optional[str] = None


class EmployeeProfessionalDetailSchema(BaseModel):
    employee_id: Optional[str]
    company_name: Optional[str]
    date_of_joining: Optional[date]
    probation: Optional[bool]
    UAN: Optional[str]
    employment_type: Optional[str]
    status: Optional[bool]
    designation: Optional[str]
    department: Optional[str]
    role: Optional[str]
    reporting_manager: Optional[str]
    work_mode: Optional[EmployeeWorkModeEnum] = None
    allowed_wfh_day: Optional[float] = 0
    dol: Optional[date] = None


class EmployeeBankDetailSchema(BaseModel):
    employee_id: str
    number: Optional[Annotated[str, Field(pattern=r"^\d{9,18}$")]] = None  # 9-18 digits
    ifsc_code: Optional[Annotated[str, Field(pattern=r"^[A-Z]{4}0[A-Z0-9]{6}$")]] = None  # IFSC format
    bank_name: Optional[str] = None
    branch_name: Optional[str] = None

    @classmethod
    @validator("ifsc_code")
    def validate_ifsc(cls, value):
        if value and not value.isupper():
            raise ValueError("IFSC code must be in uppercase")
        return value

    @classmethod
    @validator("number")
    def validate_account_number(cls, value):
        if value and not value.isdigit():
            raise ValueError("Account number must contain only digits")
        return value


class EmployeeEmailAccountPostSchema(BaseModel):
    employee_id: str
    email: EmailStr
    password: str


class EmployeeEmailAccountUpdateSchema(BaseModel):
    email: Optional[EmailStr] = None
    password: Optional[str] = None


class EmployeeEmailAccountResponseSchema(BaseModel):
    id: int
    employee_id: str
    email: EmailStr
    password: str


class EmployeePayrollDetailSchema(BaseModel):
    basic_salary: Optional[float]
    hra: Optional[float]
    travel_allowance: Optional[float]
    housing_allowance: Optional[float]
    special_allowance: Optional[float]
    pf: Optional[float]
    professional_tax: Optional[float]
    other: Optional[float]


class EmployeeDocumentSchema(BaseModel):
    document_name: Optional[str]
    document_url: Optional[str]


class EmployeeUpdatePersonalSchema(BaseModel):
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    dob: Optional[date] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    marital_Status: Optional[str] = None
    email: Optional[str] = None
    personal_email: Optional[str] = None
    mobile_no: Optional[str] = None
    emergency_no: Optional[str] = None
    current_address: Optional[dict] = None
    permanent_address: Optional[dict] = None
    PAN: Optional[str] = None
    UAN: Optional[str] = None


class EmployeeUpdateProfessionalSchema(BaseModel):
    doj: Optional[date] = None
    is_on_probation: Optional[bool] = None
    employment_type: Optional[str] = None
    job_title: Optional[str] = None
    is_active: Optional[bool] = None
    department_id: Optional[int] = None
    reporting_manager_id: Optional[str] = None
    role_id: Optional[int] = None
    employee_id: Optional[str] = None
    company: Optional[int] = None
    UAN: Optional[str] = None
    work_mode: Optional[EmployeeWorkModeEnum] = None
    allowed_wfh_day: Optional[float] = None
    dol: Optional[date] = None


class EmployeeUpdateLeaveComments(BaseModel):
    comments: str
    comment_by: str


class EmployeeLeaveCommentSchema(EmployeeUpdateLeaveComments):
    id: int
    created_at: datetime
    updated_at: datetime


class EmployeeInsertLeaveComments(EmployeeUpdateLeaveComments):
    leave_id: int


class EmployeeTeamLeaveSchema(BaseModel):
    id: str
    employee_id: Optional[str] = None
    name: str
    first_name: str
    last_name: str
    total_days: float
    is_approved: str
    department: str
    start_date: datetime
    end_date: datetime
    created_at: Optional[date] = None
    comments: Optional[List[EmployeeTeamLeaveCommentSchema]] = None
    leave_id: int


class EmployeeLeavesCreateSchema(BaseModel):
    employees_id: str
    leave_status: str
    leave_type: int
    leave_reason: Optional[str] = None
    start_date: date
    end_date: date
    # total_days: float
    is_approved: Optional[bool] = False
    is_first_half_leave: Optional[bool] = False
    is_second_half_leave: Optional[bool] = False


class EmployeeLeavesUpdateSchema(BaseModel):
    employees_id: str
    leave_reason: str
    start_date: date
    end_date: date
    leave_type: int
    total_days: float
    is_first_half_leave: Optional[bool] = False
    is_second_half_leave: Optional[bool] = False


class PermissionInputSchema(BaseModel):
    resource_id: int
    add: Optional[bool] = False
    view: Optional[bool] = False
    edit: Optional[bool] = False
    delete: Optional[bool] = False
    allow_sensitive: Optional[bool] = None

class RolesCreateSchema(BaseModel):
    company_id: int
    name: str
    description: Optional[str] = None
    permissions: List[PermissionInputSchema]

class RolesSchema(BaseModel):
    id: int
    name: str
    employee_count: Optional[int] = None
    
class PermissionUpdateSchema(BaseModel):
    add: Optional[bool] = None 
    view: Optional[bool] = None 
    edit: Optional[bool] = None 
    delete: Optional[bool] = None 
    allow_sensitive: Optional[bool] = None
    permission_id: int
    
class RolesUpdateSchema(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    permissions: Optional[List[PermissionUpdateSchema]] = None
    
class ResourceCreateSchema(BaseModel):
    name: str
    is_menu: Optional[bool] = None


class ResourceSchema(ResourceCreateSchema):
    id: int


class HolidayCreateSchema(BaseModel):
    date: date
    name: str


class HolidaySchema(HolidayCreateSchema):
    id: int


class PermissionCreateSchema(BaseModel):
    name: str
    add: Optional[bool] = False
    view: Optional[bool] = False
    view_all: Optional[bool] = False
    view_team: Optional[bool] = False
    edit: Optional[bool] = False
    edit_all: Optional[bool] = False
    edit_team: Optional[bool] = False
    delete: Optional[bool] = False
    delete_all: Optional[bool] = False
    delete_team: Optional[bool] = False
    allow_sensitive: Optional[bool] = False
    resource_id: int
    role_id: int


class PermissionBaseSchema(PermissionCreateSchema):
    id: int

    
class EmployeeGetLeaveSchema(BaseModel):
    id: int
    name: Optional[str] = None
    employees_id: str
    leave_status: str
    leave_type: str
    leave_reason: Optional[str] = None
    start_date: date
    end_date: date
    total_days: Optional[float] = 0
    is_approved: Optional[Union[bool, str]]
    comments: Optional[str] = None
    comment_by: Optional[str] = None
    comment_id: Optional[int] = None
    is_first_half_leave: Optional[bool] = False
    is_second_half_leave: Optional[bool] = False
    supervisor_name: Optional[str] = None
    created_at: date


class EmployeeUpdatePasswordSchema(BaseModel):
    employee_id: Optional[str] = None
    old_password: str
    new_password: str
    confirm_password: str
    email: Optional[str] = None


class CreateEmployeeAsset(BaseModel):
    employee_id: str
    asset_id: int
    assigned_date: Optional[date] = None
    asset_released_date: Optional[date] = None
    asset_assigned_condition: Optional[str] = None
    asset_released_condition: Optional[str] = None
    asset_allocation_form_id: Optional[int] = None
    type: str
    image_id: Optional[List[int]] = None
    reason: Optional[str] = None

    @validator('asset_released_date', 'asset_assigned_condition', 'asset_released_condition', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value


class UpdateEmployeeAsset(BaseModel):
    assigned_date: Optional[date] = None
    asset_released_date: Optional[date] = None
    asset_assigned_condition: Optional[str] = None
    asset_released_condition: Optional[str] = None
    asset_allocation_form_id: Optional[int] = None

    @validator('assigned_date', 'asset_released_date', 'asset_assigned_condition', 'asset_released_condition', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value


class EmployeeDocumentsSchema(BaseModel):
    id: int
    uploaded_on: Optional[date] = None
    document_type: str
    document_key: str
    employee_id: Optional[str]
    document_name: str
    is_verified: bool
    comment: Optional[str] = None
    first_name: Optional[str]
    middle_name: Optional[str]
    last_name: Optional[str]
    document_url: Optional[str]


class OrganizationChartResponse(BaseModel):
    key: int
    id: str
    name: Optional[str] = None
    designation: Optional[str] = None
    parentId: Optional[str] = None
    image: Optional[str] = None
    empId: Optional[str] = None


class EmployeeDocumentsUrl(BaseModel):
    id: int
    employee_id: str
    document_name: str
    is_verified: bool
    comment: Optional[str] = None
    document_key: str
    document_type: str
    verified_by: Optional[str] = None
    document_url: str


class ResignationUpdate(BaseModel):
    employee_id: str
    resignation_date: datetime
    leaving_reason: str
    note: Optional[str] = None


class EmployeeDocumentGenerate(BaseModel):
    employee_id: str
    company_id: Optional[int] = None
    document_type_id: int
    file_type: str
    user_document_name: Optional[str] = None
    user_document_date: Optional[date] = None
    current_company_documents: Optional[bool] = None


class EmployeeDocumentUpdate(BaseModel):
    user_document_name: Optional[str] = None
    user_document_date: Optional[datetime] = None

    @validator('user_document_name', 'user_document_date', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=400, detail="You cannot give empty string as value")
        return value


class UpdateEmployeeHistorySchema(BaseModel):
    event_name: Optional[str] = None
    event_date: Optional[date] = None
    expected_event_date: Optional[date] = None
    allow_login: Optional[bool] = None
    account_status: Optional[str] = None
    required_daily_checkin_checkouts: Optional[bool] = None
    credit_leaves: Optional[bool] = None
    allow_paid_leaves: Optional[bool] = None
    payment_date: Optional[date] = None
    payment_status: Optional[PayStatusEnum] = None
    amount: Optional[float] = None
    remark: Optional[str] = None

    @validator('expected_event_date', always=True)
    def check_expected_event_date(cls, v, values):
        event_date = values.get('event_date')
        if event_date and v and v <= event_date:
            raise ValueError('expected_event_date must be greater than event_date')
        return v


class EmployeeHistorySchema(UpdateEmployeeHistorySchema):
    employee_id: str


class GetEmployeeHistorySchema(EmployeeHistorySchema):
    id: int


class EmployeeCompaniesSchema(BaseModel):
    employee_id: str
    company_name: str
    company_website_url: Optional[str] = None
    company_linkedin_url: Optional[str] = None
    category_type: str
    designation: str
    start_date: date
    end_date: Optional[date] = None
    till_present: Optional[bool] = None

    @validator('employee_id', 'company_name', 'company_website_url', 'company_linkedin_url', 'category_type',
               'designation', 'start_date', 'end_date', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise ValueError('Values cannot be empty string')
        return value

    @validator('till_present', pre=True)
    def handle_till_present(cls, value, values):
        end_date = values.get('end_date')
        if value == True and end_date:
            raise HTTPException(status_code=400, detail="You cannot provide till_present = True with end_date")
        return value


class UpdateEmployeeCompaniesSchema(BaseModel):
    employee_company_id: int
    company_name: Optional[str] = None
    company_website_url: Optional[str] = None
    company_linkedin_url: Optional[str] = None
    category_type: Optional[str] = None
    designation: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    till_present: Optional[bool] = None

    @validator('company_name', 'category_type', 'company_website_url', 'company_linkedin_url', 'designation',
               'start_date', 'end_date', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise ValueError('Values cannot be empty string')
        return value

    @validator('till_present', pre=True)
    def handle_till_present(cls, value, values):
        end_date = values.get('end_date')
        if value == True and end_date:
            raise HTTPException(status_code=400, detail="You cannot provide till_present = True with end_date")
        return value


class CreateEmployeeCompaniesReferenceSchema(BaseModel):
    employee_company_id: int
    name: str
    designation: str
    email: EmailStr
    mobile_number: str

    @validator('name', 'designation', 'mobile_number')
    def strip_fields(cls, value: str) -> str:
        return value.strip()


class UpdateEmployeeCompaniesReferenceSchema(BaseModel):
    name: Optional[str] = None
    designation: Optional[str] = None
    email: Optional[EmailStr] = None
    mobile_number: Optional[str] = None


class EmployeeCheckInTypeSchema(BaseModel):
    check_in_type: EmployeeCheckInType = EmployeeCheckInType.OFFICE_CHECK_IN
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class MonthlyAttendanceRequest(BaseModel):
    employee_ids: List[str]
    month: int
    year: int
    allow_paid_leaves_on_probation: bool = False
    weekly_off_days: List[int] = [5, 6]  # Sat and Sunday by default
    half_day_min_hours: float = 4.5
    full_day_min_hours: float = 7.5
    exclude_employee_ids: Optional[List[str]] = None
    generate_all_employee_attendance: bool = False
    company_id: Optional[int] = None

    @field_validator("company_id")
    def company_id_required_if_generate_all(cls, v, values):
        if values.data.get("generate_all_employee_attendance") and not v:
            raise ValueError("company_id is required when generate_all_employee_payroll is True")
        return v


class DeleteMonthlyAttendanceRequest(BaseModel):
    employee_ids: List[str]
    month: int
    year: int
    delete_date: Optional[date] = None

class UpdateMonthlyAttendanceRequest(BaseModel):
    employee_ids: List[str]
    month: int
    year: int
    daily_status_log: dict[str, str]

class UpdateMonthlyAttendanceRequest(BaseModel):
    employee_id: str
    month: int
    year: int
    total_present_days: Optional[float] = None
    total_absent_days: Optional[float] = None
    total_paid_leaves: Optional[float] = None
    total_LWP: Optional[float] = None
    total_WFH: Optional[float] = None
    

class EmployeeRestPasswordSchema(BaseModel):
    email: str
    otp: str
    new_password: str
    confirm_password: str
    
    
class AttendanceCorrectionRequestPostSchema(BaseModel):
    attendance_date: date
    day_type: AttendanceType
    check_in_type: EmployeeCheckInType

