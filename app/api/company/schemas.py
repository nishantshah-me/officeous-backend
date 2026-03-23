from datetime import date, datetime
from typing import Optional
from app.db.models import EmployeeCountEnum, IndustryTypeEnum, SalaryCalculationType
from pydantic import BaseModel, Field, model_validator, validator, EmailStr


class SocialAccountPostSchema(BaseModel):
    company_id: int
    platform_name: str
    url: str
    
class SocialAccountResponseSchema(SocialAccountPostSchema):
    id: int
    created_by: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class SocialAccountUpdateSchema(BaseModel):
    platform_name: Optional[str] = None
    url: Optional[str] = None
    
class CompanyInfoUpdateSchema(BaseModel):
        name: Optional[str] = None
        registered_name: Optional[str] = None
        logo: Optional[str] = None
        website: Optional[str] = None
        phone: Optional[str] = None
        email: Optional[str] = None
        PAN: Optional[str] = None
        GST: Optional[str] = None
        office_address: Optional[str] = None
        about: Optional[str] = None
        founding_date: Optional[date] = None
        employee_count: Optional[EmployeeCountEnum] = None
        industry_type: Optional[IndustryTypeEnum] = None




class CompanylistResponse(BaseModel):
    id: int
    name: str
    registered_name: Optional[str] = None
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    PAN: Optional[str] = None
    GST: Optional[str] = None
    office_address: Optional[str] = None
    about: Optional[str] = None
    logo: Optional[int] = None
    founding_date: Optional[date] = None
    industry_type: Optional[str] = None
    employee_count: Optional[EmployeeCountEnum] = None
    no_of_employees: Optional[int] = 0
    owner_id: Optional[str] = None 
    is_deleted: Optional[bool] = None
    social_accounts: list[SocialAccountResponseSchema] = []


class PaginatedCompanyResponse(BaseModel):
    total: int
    skip: int
    limit: int
    data: list[CompanylistResponse]

class CompanyInfoSchema(CompanylistResponse):
    id: int

class CompanyPostSchema(BaseModel):
    owner_id: str
    name: str
    registered_name: Optional[str] = None
    website: Optional[str] = None
    phone: str 
    email: str 
    PAN: Optional[str] = None
    GST: Optional[str] = None
    office_address: Optional[str] = None
    about: Optional[str] = None
    logo: Optional[int] = None
    banner_image: Optional[int] = None
    employee_count: Optional[EmployeeCountEnum] = None
    industry_type: Optional[IndustryTypeEnum] = None
    founding_date: Optional[date] = None
    @validator("name", "website", "email", "office_address","phone", pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value 


class CompanyLeadersPostSchema(BaseModel):
    company_id: int
    employee_id: str
    profile_image_id: Optional[int] = None

class CompanyOwnerPostSchema(BaseModel):
    email: EmailStr
    username: str
    password: str

class CompanyOwnerLoginPayload(BaseModel):
    username: str
    password: str

class SendEmailOtp(BaseModel):
    owner_id: Optional[str] = Field(None, description="Pass only on update")
    username: Optional[str] = Field(None, description="Required on create")
    email: Optional[str] = Field(None, description="Required on create")
    phone: Optional[str] = Field(None, description="Required on create")

    @model_validator(mode="after")
    def check_fields_based_on_id(cls, values):
        owner_id = values.owner_id
        username = values.username
        email = values.email
        phone = values.phone

        if not owner_id:
            if not username or not email or not phone:
                raise ValueError("username, email, and phone are required when creating owner")
        return values


class CreateOwnerSchema(BaseModel):
    owner_id: Optional[str] = None
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    phone_otp: Optional[str] = None
    email_otp: Optional[str] = None

    #Pydantic v2 model_validator replaces root_validator
    def check_required_fields(cls, values):
        owner_id = values.get("owner_id")
        if not owner_id:
            # Create: all fields except OTP are mandatory
            required_fields = ["username", "email", "phone", "phone_otp", "email_otp"]
            missing = [f for f in required_fields if not values.get(f)]
            if missing:
                raise ValueError(f"Missing required fields for creation: {missing}")
        return values
 
class OwnerPasswordUpdateSchema(BaseModel):
    old_password: str
    new_password: str

class CompanyRuleSchema(BaseModel):
    company_id: int
    workdays: list[str]
    min_half_day_hours: float
    min_full_day_hours: float
    probation_months: Optional[int]
    lwp_enabled: bool
    salary_calc_type: SalaryCalculationType
    fixed_days: Optional[int] = None
    extra_rules: Optional[dict] = None

class CompanyRulePostSchema(CompanyRuleSchema):
    pass

class CompanyRuleResponseSchema(CompanyRuleSchema):
    id: int

class CompanyRuleUpdateSchema(BaseModel):
    workdays: Optional[list[str]] = None
    min_half_day_hours: Optional[float] = None
    min_full_day_hours: Optional[float] = None
    probation_months: Optional[int] = None
    lwp_enabled: Optional[bool] = None
    salary_calc_type: Optional[SalaryCalculationType] = None
    fixed_days: Optional[int] = None
    # extra_rules: Optional[dict] = None


class AddressData(BaseModel):
    full_address: str 
    latitude: float 
    longitude: float 


class CompanyGeolocationPostSchema(BaseModel):
    company_id: int
    address: AddressData


class CompanyGeolocationResponseSchema(BaseModel):
    id: int
    company_id: int
    latitude: float 
    longitude: float 
    address: dict
    is_deleted: Optional[bool] 
    deleted_by: Optional[int] 
    created_at: datetime
    updated_at: Optional[datetime]
    deleted_by: Optional[str]

class CompanyGeolocationListResponse(BaseModel):
    total: int
    page: int
    limit: int
    data: list[CompanyGeolocationResponseSchema]



class CompanyGeolocationUpdateSchema(BaseModel):
    address: Optional[dict]


class CompanyRolePostScehma(BaseModel):
    name: str