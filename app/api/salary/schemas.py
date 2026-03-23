from datetime import datetime, date
from typing import Optional, List

from fastapi import HTTPException, status
from pydantic import BaseModel, validator, field_validator

from app.db.models import PayStatusEnum


class SalaryBase(BaseModel):
    amount: float
    employees_id: str


class SalaryCreate(BaseModel):
    employees_id: str
    company_data: str
    CTC: float
    base: float
    HRA: float
    medical: float
    variable: Optional[float] = 0
    education: float
    conveyance: float
    salary_start_date: date
    salary_end_date: date
    is_active_salary: Optional[bool] = False
    month_difference: int


class Salary(BaseModel):
    id: int
    employees_id: str
    CTC: float
    base: float
    HRA: float
    medical: Optional[float]
    education: Optional[float]
    conveyance: Optional[float]
    pf: Optional[float]
    gratuity: Optional[float]
    bonus: Optional[float]

    class Config:
        from_attributes = True


class SalaryHistoryBaseSchema(BaseModel):
    employees_id: str
    company_data: Optional[str]
    CTC: float
    base: float
    HRA: float
    leave_travel_allowance: Optional[float]
    variable: Optional[float]
    variable_comment: Optional[str]
    bonus: Optional[float]
    bonus_comment: Optional[str]
    medical: Optional[float]
    education: Optional[float]
    conveyance: Optional[float]
    pf: float = 0
    gratuity: float = 0
    salary_start_date: Optional[datetime]
    salary_end_date: Optional[datetime]
    company_salary_structure_id: int


class SalaryHistoryCreateSchema(SalaryHistoryBaseSchema):
    pass


class SalaryHistorySchema(SalaryHistoryBaseSchema):
    id: int
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


class SalaryPayrollBaseSchema(BaseModel):
    payment_date: Optional[datetime]
    days_paid: Optional[int]
    days_present: Optional[int]
    days_absent: Optional[int]
    deducted_paid_leaves: Optional[int] = 0
    balance_leave: Optional[int]
    LWP: Optional[int]
    total_earnings: Optional[float]
    total_deduction: Optional[float]
    pay_status: Optional[PayStatusEnum]
    earnings_breakdown: Optional[list]
    deduction_breakdown: Optional[list]
    is_approved: bool = False
    is_calculated: bool = False
    approved_by: Optional[int]
    daily_ctc: Optional[float]
    divide_by_days: Optional[int]


class SalaryPayrollCreateSchema(SalaryPayrollBaseSchema):
    employees_id: str


class SalaryPayrollSchema(SalaryPayrollBaseSchema):
    id: int
    employees_id: str
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


class SalaryComponentCreateSchema(BaseModel):
    component: str
    percentage: Optional[int]
    is_deduction: bool = False
    is_fixed: bool = False
    company_salary_structure_id: int


class SalaryComponentSchema(SalaryComponentCreateSchema):
    id: int

    class Config:
        from_attributes = True


class SalaryComponentUpdateSchema(BaseModel):
    component: Optional[str]
    percentage: Optional[int]
    is_deduction: Optional[bool] = False
    is_fixed: Optional[bool] = False


class SalaryPayrollListSchema(BaseModel):
    id: str
    PAN: Optional[str]
    UAN: Optional[str]
    payroll_id: int
    employees_id: Optional[str]
    payment_date: Optional[date]
    payment_status: Optional[str] = "PENDING"
    name: str
    monthly_inhand: float
    total_earnings: float
    total_deduction: float
    net_payable: float
    wd: float
    pl: float
    lwp: Optional[float]
    earnings_breakdown: Optional[list]
    deduction_breakdown: Optional[list]
    is_approved: bool
    is_on_probation: bool
    week_off_count: Optional[float]
    holidays_count: Optional[float]
    total_present_days: Optional[float]
    leave_balance: Optional[float]
    has_resigned: Optional[bool] = False
    comment: Optional[str] = None
    salary_month: Optional[int] = None
    salary_year: Optional[int] = None
    yearly_gross: Optional[float]
    variable_salary: Optional[float]
    salary_updated_date: Optional[date] = None
    job_title: Optional[str] = None
    daily_ctc: Optional[float] = None
    divide_by_days: Optional[int] = None


class UpdateSalarySchema(BaseModel):
    employee_id: str
    CTC: Optional[float] = None
    base: Optional[float] = None
    HRA: Optional[float] = None
    medical: Optional[float] = None
    education: Optional[float] = None
    conveyance: Optional[float] = None
    company_data: Optional[str] = None
    pf: Optional[float] = None
    gratuity: Optional[float] = None
    variable: Optional[float] = None
    bonus: Optional[float] = None
    salary_start_date: Optional[date] = None
    salary_end_date: Optional[date] = None
    is_active_salary: Optional[bool] = False
    month_difference: Optional[int] = None


class SalaryPayrollUpdateSchema(BaseModel):
    total_earnings: Optional[float] = None
    total_deduction: Optional[float] = None
    earnings_breakdown: Optional[list] = None
    deduction_breakdown: Optional[list] = None
    is_approved: Optional[bool] = None
    payment_date: Optional[date] = None
    pay_status: Optional[PayStatusEnum] = None
    comment: Optional[str] = None

    @validator('payment_date', always=True)
    def check_payment_date_required(cls, value, values):
        if 'payment_status' in values and values['payment_status'] in (
        PayStatusEnum.ON_HOLD, PayStatusEnum.FINAL_SETTLEMENT):
            if value is None:
                raise ValueError("payment_date is required when payment_status is ON_HOLD or FINAL_SETTLEMENT")
        return value

    @validator('comment', always=True)
    def check_comment_required(cls, value, values):
        if 'payment_status' in values and values['payment_status'] in (
        PayStatusEnum.ON_HOLD, PayStatusEnum.FINAL_SETTLEMENT):
            if not value:
                raise ValueError("comment is required when payment_status is ON_HOLD or FINAL_SETTLEMENT")
        return value


class SalaryBaseSchema(BaseModel):
    amount: float
    variable: Optional[float] = 0
    salary_start_date: date
    salary_end_date: date
    company_data: str
    total_months: int
    fixed: float

    @validator('total_months', pre=True)
    def handle_0_value(cls, value):
        if value == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail='0 cannot be provided as value in (total_months) field ')
        return value


class DeductionBaseSchema(BaseModel):
    employee_id: str
    name: str
    is_every_month: bool = False
    amount: float
    is_manual_monthly_deduction: bool = False
    id: Optional[int] = None


class GetDeductionBaseSchema(DeductionBaseSchema):
    id: int
    yearly_amount: float


class UpdateDeductionBaseSchema(BaseModel):
    name: Optional[str] = None
    is_every_month: Optional[bool] = None
    amount: Optional[float] = None
    is_manual_monthly_deduction: bool = False


class EarningBaseSchema(BaseModel):
    employee_id: str
    name: str
    is_every_month: bool = False
    amount: float
    is_manual_monthly_earning: bool = False
    id: Optional[int] = None


class PayrollGenerationRequest(BaseModel):
    month: int
    year: int
    employee_ids: Optional[List[str]] = None
    exclude_employee_ids: Optional[List[str]] = None
    generate_all_employee_payroll: bool = False
    company_id: Optional[int] = None

    @field_validator("company_id")
    def company_id_required_if_generate_all(cls, v, values):
        if values.data.get("generate_all_employee_payroll") and not v:
            raise ValueError("company_id is required when generate_all_employee_payroll is True")
        return v


class CompanySalaryStructureCreate(BaseModel):
    name: str
    company_id: int
    from_amount: int
    to_amount: int


class CompanySalaryStructureResponse(BaseModel):
    id: int
    name: str
    company_id: int
    from_amount: int
    to_amount: int
    created_at: Optional[datetime]


class CompanySalaryStructureUpdate(BaseModel):
    name: Optional[str] = None
    from_amount: Optional[int] = None
    to_amount: Optional[int] = None

