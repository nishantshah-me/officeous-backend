import calendar
import copy
import datetime
from collections import namedtuple
from datetime import datetime, timedelta, date
from io import BytesIO
from typing import Optional, Union

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status, WebSocket
from fastapi.responses import StreamingResponse
from sqlalchemy import extract, func, Date, case, or_, literal, and_, asc, cast, between
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased
from fastapi.responses import StreamingResponse
import time

from starlette.websockets import WebSocketDisconnect, WebSocketState

from app.api.employee.endpoints import get_current_user, workflow_instance_and_approvals
from app.api.employee.utils import get_employee_total_leave_balance, resolve_employee_db_id
from app.api.salary.schemas import CompanySalaryStructureCreate, CompanySalaryStructureResponse, CompanySalaryStructureUpdate, SalaryCreate, SalaryHistorySchema, SalaryHistoryBaseSchema, \
    SalaryHistoryCreateSchema, SalaryPayrollSchema, SalaryPayrollCreateSchema, SalaryComponentCreateSchema, \
    SalaryComponentSchema, SalaryComponentUpdateSchema, SalaryPayrollListSchema, UpdateSalarySchema, \
    SalaryPayrollUpdateSchema, SalaryBaseSchema, DeductionBaseSchema, GetDeductionBaseSchema, UpdateDeductionBaseSchema, \
    EarningBaseSchema, PayrollGenerationRequest
from app.api.salary.util import fetch_employees
from app.constants import BLUERAY_COMPANY_NAME, HEXAFOLD_COMPANY_NAME, COMPANY_ADDRESS
from app.constants import ORDER_TYPES
from app.db.models import AllowedWorkflowModuleEnum, Company, CompanyRule, CompanySalaryStructure, EmployeeAttendance, EmployeeLeavesBalance, SalaryCalculationType, SalaryHistory, SalaryPayroll, SalaryComponents, \
    Employee, EmployeeBankDetail, Department, EmployeeDeduction, EmployeeWorkModeEnum, EmployeeEarning, \
    EmployeeAttendanceByMonth, PayStatusEnum, EmployeeResignation, ResignationStatus, SalaryPayrollReport, WorkflowInstance
from app.decorator import check_permissions
from app.dependencies import get_db
from app.helper import count_days_in_month, number_to_words, get_employee_salary_history, \
    get_total_holiday_days_in_months, get_monthly_or_yearly_component, get_month_difference, get_week_off_dates_list, \
    check_attendance_half_day
from app.rate_limiter import RateLimiter
from calendar import monthrange
from app.enum_types import EmployeeCheckInType


router = APIRouter()


@router.get("/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-view")
async def get_salaries(employees_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    resolved_employee_id = resolve_employee_db_id(db, employees_id)
    if not resolved_employee_id:
        raise HTTPException(status_code=404, detail="Employee details not found.")

    permission_data = current_user[1]
    permission_lists = permission_data.get("permissions_list")
    if 'payroll-allow-sensitive' not in permission_lists and resolved_employee_id != current_user[0].id:
        raise HTTPException(status_code=403, detail="Forbidden")

    salaries = db.query(SalaryHistory).filter(
        SalaryHistory.employees_id == resolved_employee_id, SalaryHistory.is_deleted == False,
        SalaryHistory.is_active_salary == True
    ).order_by(SalaryHistory.id.desc()).first()
    salary_data = []
    employee = db.query(Employee).filter(Employee.id == resolved_employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee details not found.")
    if salaries:
        salary_component = db.query(SalaryComponents).all()
        variable = salaries.variable if salaries.variable else 0
        bonus = salaries.bonus if salaries.bonus else 0
        total_ctc = salaries.CTC - variable - bonus
        if not salaries.month_difference:
            month_difference = get_month_difference(salaries.salary_start_date, salaries.salary_end_date)
        else:
            month_difference = salaries.month_difference
        employee_total_salary = {
            "component": "Total",
            "monthly": int(total_ctc / month_difference),
            "yearly": int(salaries.CTC)
        }
        for sc in salary_component:
            amount = total_ctc * (sc.percentage / 100)
            sc_data = {
                "component": sc.component,
                "monthly": int(amount / month_difference),
                "yearly": int(amount)
            }
            salary_data.append(sc_data)
        if salaries.variable:
            sc_data = {
                "component": "Variable",
                "monthly": 0,
                "yearly": salaries.variable
            }
            salary_data.append(sc_data)
        salary_data.append(employee_total_salary)
    employee_timeline_data = get_employee_salary_history(db, employee)
    return {
        "id": salaries.id if salaries else None,
        "employees_id": employee.id,
        "salary_data": salary_data,
        "employees_timeline": employee_timeline_data
    }


@router.post("/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-add")
async def create_user(salary_data: SalaryCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    salary_components = db.query(SalaryComponents).all()
    if not salary_components:
        raise HTTPException(status_code=500, detail="Please try again.")
    is_payroll_exists = db.query(SalaryHistory).filter(
        SalaryHistory.employees_id == salary_data.employees_id,
        func.cast(SalaryHistory.salary_start_date, Date) == salary_data.salary_start_date,
        func.cast(SalaryHistory.salary_end_date, Date) == salary_data.salary_end_date,
        SalaryHistory.is_deleted == False
    ).first()
    if is_payroll_exists:
        raise HTTPException(
            status_code=200,
            detail=f"Payroll Already exists between {salary_data.salary_start_date} and {salary_data.salary_end_date}"
        )
    total_ctc = (salary_data.variable + salary_data.HRA + salary_data.base + salary_data.medical +
                 salary_data.education + salary_data.conveyance)
    max_diff = float(salary_data.CTC) - float(total_ctc)
    if max_diff > 1:
        raise HTTPException(status_code=200, detail="Total CTC and component breakdown not matched. Please try again.")
    if salary_data.is_active_salary:
        salary_history = db.query(SalaryHistory).filter(
            SalaryHistory.employees_id == salary_data.employees_id,
            SalaryHistory.is_deleted == False, SalaryHistory.is_active_salary == True
        ).all()
        for salary_record in salary_history:
            salary_record.is_active_salary = False
    try:
        db_salary = SalaryHistory(**salary_data.dict())
        db.add(db_salary)
        db.commit()
        db.refresh(db_salary)
        
        comapny = db.query(Company).filter(Company.name.ilike(salary_data.company_data)).first()
        # auto approve for single employee company
       
        employees_count = db.query(Employee).filter(Employee.company == comapny.id, Employee.is_deleted == False).count()
        if employees_count == 1:
            db_salary.is_salary_verified = True  
            db.commit()
            return {"message": "Created and auto-approved (single employee company)"}
        else:
            workflow_instance_and_approvals(
                db=db,
                module_name=AllowedWorkflowModuleEnum.SALARY_REVISION.value,
                record_id=db_salary.id,
                company_id=comapny.id,
                created_by=current_user[0].id
            )
            
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to create salary. Please again.")

    return {
        "message": "Created Successfully."
    }


@router.patch("/", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-edit")
async def update_user_salary(payroll_id: int, salary_data: UpdateSalarySchema, db: Session = Depends(get_db),
                             current_user=Depends(get_current_user)):
    existing_salary = db.query(SalaryHistory).filter(
        SalaryHistory.employees_id == salary_data.employee_id,
        SalaryHistory.id == payroll_id, SalaryHistory.is_deleted == False
    ).first()

    if not existing_salary:
        raise HTTPException(status_code=200, detail="Payroll does not exist.")
    lasted_salary = db.query(SalaryHistory).filter(
        SalaryHistory.employees_id == salary_data.employee_id
    ).order_by(SalaryHistory.id.desc()).first()
    if lasted_salary.id >= payroll_id:
        for attr, value in salary_data.dict().items():
            if value is not None:
                setattr(existing_salary, attr, value)
    else:
        basic_amount = salary_data.base if salary_data.base else 0
        hra_amount = salary_data.HRA if salary_data.HRA else 0
        conveyance_amount = salary_data.conveyance if salary_data.conveyance else 0
        medical_amount = salary_data.medical if salary_data.medical else 0
        education_amount = salary_data.education if salary_data.education else 0
        total_ctc = salary_data.CTC - basic_amount - hra_amount - conveyance_amount - medical_amount - education_amount
        if salary_data.variable:
            total_ctc = total_ctc - salary_data.variable
        if total_ctc > 0:
            raise HTTPException(status_code=200, detail="Salary breakdown mismatch with total CTC.")
        for attr, value in salary_data.dict().items():
            if value is not None:
                setattr(existing_salary, attr, value)

    try:
        existing_salary.updated_at = datetime.now()
        db.commit()
        db.refresh(existing_salary)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Unable to update: {str(e)}")

    return {"message": "Updated successfully."}


@router.post("/history", response_model=SalaryHistorySchema,
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
async def create_salary_history(
        salary_history: SalaryHistoryCreateSchema, db: Session = Depends(get_db)
):
    db_salary_history = SalaryHistory(**salary_history.dict())
    db.add(db_salary_history)
    db.commit()
    db.refresh(db_salary_history)
    return db_salary_history


@router.get("/history", response_model=list[SalaryHistorySchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
@check_permissions(permissions="payroll-view-all")
async def read_salary_histories(employee_id: str, db: Session = Depends(get_db)):
    db_salary_history = db.query(SalaryHistory).filter(SalaryHistory.employees_id == employee_id).all()
    if db_salary_history:
        return db_salary_history
    raise HTTPException(status_code=404, detail="salary history not found")


@router.patch("/history/{history_id}", response_model=SalaryHistorySchema,
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
async def update_salary_history(
        history_id: int, salary_history_update: SalaryHistoryBaseSchema, db: Session = Depends(get_db)
):
    db_salary_history = db.query(SalaryHistory).get(history_id)
    if not db_salary_history:
        raise HTTPException(status_code=404, detail="Salary history not found")

    for key, value in salary_history_update.dict(exclude_unset=True).items():
        setattr(db_salary_history, key, value)

    db.commit()
    db.refresh(db_salary_history)
    return db_salary_history


@router.delete("/history/{history_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def delete_salary_history(history_id: int, db: Session = Depends(get_db)):
    db_salary_history = db.query(SalaryHistory).filter(SalaryHistory.id == history_id).first()
    if not db_salary_history:
        raise HTTPException(status_code=404, detail="Salary history not found")
    try:
        db_salary_history.is_deleted = True
        db.commit()
        db.refresh(db_salary_history)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to delete please try again later.")
    return {
        "message": "Deleted successfully"
    }


@router.post("/payroll", response_model=SalaryPayrollSchema,
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
@check_permissions(permissions="payroll-add")
async def create_salary_payroll(
        salary_payroll: SalaryPayrollCreateSchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    db_salary_payroll = SalaryPayroll(**salary_payroll.dict(), created_at=datetime.now())
    db.add(db_salary_payroll)
    db.commit()
    db.refresh(db_salary_payroll)
    return db_salary_payroll


@router.get("/payroll/{payroll_id}", response_model=SalaryPayrollSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_salary_payroll(payroll_id: int, db: Session = Depends(get_db)):
    db_salary_payroll = db.query(SalaryPayroll).filter(SalaryPayroll.id == payroll_id).first()
    if not db_salary_payroll:
        raise HTTPException(status_code=404, detail="Salary payroll not found")
    return db_salary_payroll


@router.get("/payroll", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-view-all")
async def read_salary_payrolls(
        month: int, year: int, company_id: Optional[int] = 1,
        limit: Optional[int] = Query(None, description="Limit the number of records returned"),
        offset: Optional[int] = Query(None, description="Offset the starting point for records"),
        db: Session = Depends(get_db),
        search: Optional[str] = Query(None, description="Search by first name or last name in the records"),
        order: Optional[str] = Query("asc", description="Order by asc or desc on first name"),
        current_user=Depends(get_current_user)
):
    # Subquery to get the latest active, non-deleted salary history per employee
    latest_salary_history = (
        db.query(SalaryHistory)
        .filter(
            SalaryHistory.is_active_salary == True,
            SalaryHistory.is_deleted == False
        )
        .distinct(SalaryHistory.employees_id)
        .subquery()
    )

    # Alias for the subquery to make joins cleaner
    LatestSalary = aliased(SalaryHistory, latest_salary_history)

    salaries_data = (db.query(SalaryPayroll, Employee, EmployeeResignation, LatestSalary)
    .join(Employee, Employee.id == SalaryPayroll.employees_id)
    .join(EmployeeResignation, EmployeeResignation.employees_id == Employee.id, isouter=True)
    .join(LatestSalary, LatestSalary.employees_id == Employee.id, isouter=True)
    .filter(
        extract('month', SalaryPayroll.payment_date) == month,
        extract('year', SalaryPayroll.payment_date) == year,
        Employee.company == company_id))

    if search:
        salaries_data = salaries_data.filter(
            or_(Employee.first_name.ilike(f"%{search}%"), Employee.last_name.ilike(f"%{search}%")))

    if order and order not in ORDER_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid value for order parameter")

    if order == "desc":
        salaries_data = salaries_data.order_by(func.lower(Employee.first_name).desc())
    else:
        salaries_data = salaries_data.order_by(func.lower(Employee.first_name).asc())
    total_salaries_records = salaries_data.count()
    salaries_data = salaries_data.offset(offset).limit(limit).all()

    payroll_data = []
    total_net_payable = 0
    total_net_deduction = 0
    total_net_earnings = 0
    monthly_inhand = 0
    for salary_data, employee, employee_resignation, latest_salary in salaries_data:
        total_deduction = salary_data.total_deduction if salary_data.total_deduction else 0
        total_earnings = salary_data.total_earnings
        if salary_data.earnings_breakdown:
            monthly_inhand = sum(
                item['amount'] for item in salary_data.earnings_breakdown
                if item['component'] in ["base", "HRA", "conveyance", "medical", "education"]
            )
            # total_earnings = sum(item['amount'] for item in salary_data.earnings_breakdown)
        net_payable = total_earnings - salary_data.total_deduction if salary_data.total_deduction else total_earnings
        employee_leave_balance = get_employee_total_leave_balance(employee, db)
        payroll = SalaryPayrollListSchema(
            id=employee.id,
            PAN=employee.PAN,
            UAN=employee.UAN,
            payroll_id=salary_data.id,
            employees_id=employee.employee_id,
            yearly_gross=latest_salary.CTC if latest_salary else 0,
            variable_salary=latest_salary.variable if latest_salary else 0,
            salary_updated_date=(
                latest_salary.updated_at.date()
                if latest_salary and latest_salary.updated_at
                else (latest_salary.created_at.date() if latest_salary and latest_salary.created_at else None)
            ),
            is_on_probation=employee.is_on_probation,
            name=employee.first_name + " " + employee.last_name,
            monthly_inhand=round(total_earnings) if total_earnings else 0,
            total_earnings=round(total_earnings) if total_earnings else 0,
            total_deduction=round(total_deduction) if total_deduction else 0,
            net_payable=round(total_earnings - salary_data.total_deduction) if salary_data and salary_data.total_deduction and total_earnings else 0,
            wd=calendar.monthrange(year, month)[1],
            pl=salary_data.days_absent if salary_data and salary_data.days_absent else 0.0,
            lwp=salary_data.LWP if salary_data and salary_data.LWP else 0,
            payment_date=salary_data.payment_date.date() if salary_data and salary_data.payment_date else None,
            payment_status=salary_data.pay_status if salary_data else None,
            earnings_breakdown=salary_data.earnings_breakdown if salary_data else [],
            deduction_breakdown=salary_data.deduction_breakdown if salary_data else [],
            is_approved=salary_data.is_approved if salary_data else False,
            week_off_count=salary_data.week_off_count if salary_data else 0,
            holidays_count=salary_data.holidays if salary_data else 0,
            total_present_days=salary_data.days_present if salary_data else 0,
            leave_balance=employee_leave_balance,
            has_resigned=True if employee_resignation and (
                    employee_resignation.status == ResignationStatus.APPROVED or employee_resignation.status == ResignationStatus.RELEASED) else False,
            comment=salary_data.comment if salary_data else None,
            salary_month=salary_data.created_at.month if salary_data else None,
            salary_year=salary_data.created_at.year if salary_data else None,
            job_title=employee.job_title if salary_data else None,
            daily_ctc=salary_data.daily_ctc,
            divide_by_days = salary_data.divide_by_days
        )
        total_net_payable += net_payable if net_payable else 0
        total_net_deduction += total_deduction if total_deduction else 0
        total_net_earnings += total_earnings if total_earnings else 0
        payroll_data.append(payroll)
    return {
        "total_records": total_salaries_records,
        "payroll_data": payroll_data,
        "total_net_payable": round(total_net_payable, 2),
        "total_net_deduction": round(total_net_deduction, 2),
        "total_net_earnings": round(total_net_earnings, 2)
    }


@router.patch("/payroll/{payroll_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-edit")
async def update_salary_payroll(
        payroll_id: int, salary_payroll: SalaryPayrollUpdateSchema, db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    db_salary_payroll = db.query(SalaryPayroll).filter(SalaryPayroll.id == payroll_id).first()
    if not db_salary_payroll:
        raise HTTPException(status_code=200, detail="Salary payroll not found")

    if salary_payroll.deduction_breakdown:
        salary_payroll.total_deduction = (
            sum(item['amount'] for item in salary_payroll.deduction_breakdown if item['component'] != 'LWP')
        )
    if salary_payroll.earnings_breakdown:
        salary_payroll.total_earnings = sum(item['amount'] for item in salary_payroll.earnings_breakdown)

    for key, value in salary_payroll.dict().items():
        if (value or key == "is_approved") and value is not None:
            setattr(db_salary_payroll, key, value)
    db_salary_payroll.updated_at = datetime.now()
    db.commit()
    db.refresh(db_salary_payroll)
    return {
        "message": "Update successfully."
    }


@router.delete("/payroll/{payroll_id}",
               dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
               )
# @check_permissions(permissions="payroll-delete")
async def delete_salary_payroll(payroll_id: int, db: Session = Depends(get_db)):
    db_salary_payroll = db.query(SalaryPayroll).filter(SalaryPayroll.id == payroll_id).first()
    if not db_salary_payroll:
        raise HTTPException(status_code=404, detail="Salary payroll not found")

    db.delete(db_salary_payroll)
    db.commit()
    return {
        "message": "Deleted successfully"
    }


@router.post("/component", response_model=SalaryComponentSchema,
             dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
             )
async def create_salary_component(salary_component: SalaryComponentCreateSchema, db: Session = Depends(get_db)):
    db_salary_component = SalaryComponents(**salary_component.dict())
    db.add(db_salary_component)
    db.commit()
    db.refresh(db_salary_component)
    return db_salary_component


@router.get("/component/{component_id}", response_model=SalaryComponentSchema,
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def read_salary_component(component_id: int, db: Session = Depends(get_db)):
    db_salary_component = db.query(SalaryComponents).filter(SalaryComponents.id == component_id).first()
    if db_salary_component:
        return db_salary_component
    raise HTTPException(status_code=404, detail="Salary component not found")


@router.patch("/component/{component_id}", response_model=SalaryComponentSchema,
              dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
              )
async def update_salary_component(component_id: int, salary_component: SalaryComponentUpdateSchema,
                                  db: Session = Depends(get_db)):
    db_salary_component = db.query(SalaryComponents).filter(SalaryComponents.id == component_id).first()
    if db_salary_component:
        for key, value in salary_component.dict().items():
            setattr(db_salary_component, key, value)
        db.commit()
        db.refresh(db_salary_component)
        return db_salary_component
    raise HTTPException(status_code=404, detail="Salary component not found")


@router.delete("/component/{component_id}", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def delete_salary_component(component_id: int, db: Session = Depends(get_db)):
    db_salary_component = db.query(SalaryComponents).get(component_id)
    if db_salary_component:
        db.delete(db_salary_component)
        db.commit()
        return {
            "message": "Deleted successfully"
        }
    else:
        return HTTPException(status_code=404, detail="Salary component not found")


@router.get("/component", response_model=list[SalaryComponentSchema],
            dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
            )
async def list_salary_components(db: Session = Depends(get_db)):
    return db.query(SalaryComponents).all()


def get_payroll_data(db, employee, month, year):
    return db.query(SalaryPayroll).filter(
        SalaryPayroll.employees_id == employee.id,
        extract('month', SalaryPayroll.created_at) == month,
        extract('year', SalaryPayroll.created_at) == year,
    ).first()


def get_present_salary_of_employee(db, employee):
    return db.query(SalaryHistory).filter(
        SalaryHistory.employees_id == employee.id,
        SalaryHistory.is_deleted == False,
        SalaryHistory.is_active_salary == True,
    ).first()


def serialize_employee(employee):
    return {
        "id": employee.id,
        "first_name": employee.first_name,
        "last_name": employee.last_name,
        "is_active": employee.is_active,
        "job_title": employee.job_title,
        "doj": employee.doj,
        "employment_type": employee.employment_type,
        "profile_pic": employee.profile_pic,
        "is_on_probation": employee.is_on_probation,
    }


active_connections: set[WebSocket] = set()


@router.websocket("/connect/payroll_progress")
async def websocket_connect(websocket: WebSocket):
    await websocket.accept()
    active_connections.add(websocket)
    try:
        while True:
            # Wait for any client input (optional)
            await websocket.receive_text()
    except WebSocketDisconnect:
        active_connections.discard(websocket)  # Safe remove
    except Exception as e:
        print("Error:", e)
        active_connections.discard(websocket)
    finally:
        await websocket.close()


async def send_event(new_item):
    print("Sending to clients:", new_item)
    disconnected = set()

    for connection in active_connections:
        try:
            if connection.client_state == WebSocketState.CONNECTED:
                await connection.send_text(f"New item: {new_item}")
            else:
                disconnected.add(connection)
        except Exception as e:
            print("Error sending message:", e)
            disconnected.add(connection)

    # Clean up disconnected clients
    for d in disconnected:
        active_connections.discard(d)


@router.post("/v2/generate_payroll")
def generate_payrolls(payload: PayrollGenerationRequest, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    net_pay = 0
    # salary_components = db.query(SalaryComponents).all()
    # if not salary_components:
    #     raise HTTPException(status_code=400, detail="No salary components defined")
    
    report = db.query(SalaryPayrollReport).filter_by(
        company_id=payload.company_id,
        month=payload.month,
        year=payload.year
    ).first()
    if not report:
        report = SalaryPayrollReport(
            company_id=payload.company_id,
            month=payload.month,
            year=payload.year,
            total_employees=len(payload.employee_ids),   
            processed_employees=0,
            failed_employees=0,
            earnings=0.0,
            deduction=0.0,
            earnings_breakdown={},
            deduction_breakdown={},
            updated_at=None
        )

    if payload.generate_all_employee_payroll and payload.exclude_employee_ids:
        # ✅ Case 1: Fetch all employees except excluded ones
        employee_ids = (
            db.query(Employee.id)
            .filter(
                Employee.is_active.is_(True),
                Employee.company == payload.company_id,
                ~Employee.id.in_(payload.exclude_employee_ids)  # exclude
            )
            .all()
        )
        payload.employee_ids = [emp_id for (emp_id,) in employee_ids]

    elif payload.generate_all_employee_payroll:
        # ✅ Case 2: Fetch all employees of the company
        employee_ids = (
            db.query(Employee.id)
            .filter(
                Employee.is_active.is_(True),
                Employee.company == payload.company_id,
            )
            .all()
        )
        payload.employee_ids = [emp_id for (emp_id,) in employee_ids]
    report.total_employees = len(payload.employee_ids)
    
    created_payrolls = []
    payroll_not_generate_employees = []

    report_earnings_breakdown = {}
    report_deduction_breakdown = {}
    processed = 0
    failed = 0
    
    company_rule = db.query(CompanyRule).filter(CompanyRule.company_id == payload.company_id).first()

    for employee_id in payload.employee_ids:
        error_msg = None 
        # Step 1: Attendance
        attendance = db.query(EmployeeAttendanceByMonth).filter_by(
            employees_id=employee_id,
            month=payload.month,
            year=payload.year
        ).first()
        if not attendance:
            employee_obj = db.query(Employee).filter(Employee.id==employee_id).first()
            if employee_obj:
                error_msg = "Attendance not found"
                payroll_not_generate_employees.append({
                    "error": error_msg,
                    "id": employee_id,
                    "first_name": employee_obj.first_name,
                    "last_name": employee_obj.last_name
                })
            
            existing_payroll = db.query(SalaryPayroll).filter(
                SalaryPayroll.employees_id == employee_id,
                extract("month", SalaryPayroll.created_at) == payload.month,
                extract("year", SalaryPayroll.created_at) == payload.year
            ).first()

            created_at_date = datetime(payload.year, payload.month, monthrange(payload.year, payload.month)[1])

            if existing_payroll:
                existing_payroll.comment = error_msg
                existing_payroll.updated_at = datetime.utcnow()
            else:
                payroll = SalaryPayroll(
                    employees_id=employee_id,
                    created_at=created_at_date,
                    payment_date=created_at_date,
                    comment=error_msg
                    )
                db.add(payroll)
            failed += 1
            continue

        # Step 2: Salary
        last_day = monthrange(payload.year, payload.month)[1]
        salary = db.query(SalaryHistory).filter(
            SalaryHistory.employees_id == employee_id,
            SalaryHistory.is_active_salary == True,
            SalaryHistory.is_deleted == False,
            SalaryHistory.salary_start_date <= datetime(payload.year, payload.month, last_day)
        ).order_by(SalaryHistory.salary_start_date.desc()).first()
        if not salary:
            employee_obj = db.query(Employee).filter(Employee.id==employee_id).first()
            if employee_obj:
                error_msg = "Salary Info not found"
                payroll_not_generate_employees.append({
                    "error": error_msg,
                    "id": employee_id,
                    "first_name": employee_obj.first_name,
                    "last_name": employee_obj.last_name
                })
                existing_payroll = db.query(SalaryPayroll).filter(
                    SalaryPayroll.employees_id == employee_id,
                    extract("month", SalaryPayroll.created_at) == payload.month,
                    extract("year", SalaryPayroll.created_at) == payload.year
                ).first()

                created_at_date = datetime(payload.year, payload.month, monthrange(payload.year, payload.month)[1])

                if existing_payroll:
                    existing_payroll.comment = error_msg
                    existing_payroll.updated_at = datetime.utcnow()
                else:
                    payroll = SalaryPayroll(
                        employees_id=employee_id,
                        created_at=created_at_date,
                        payment_date=created_at_date,
                        comment=error_msg
                    )
                    db.add(payroll)
            failed += 1
            continue
        
        salary_components = db.query(SalaryComponents).filter(SalaryComponents.company_salary_structure_id == salary.company_salary_structure_id).all()
        if not salary_components:
            salary_components = db.query(SalaryComponents).filter(SalaryComponents.company_salary_structure_id == None).all()
            
        # Step 3: Breakdown
        days_in_month = monthrange(payload.year, payload.month)[1]
        monthly_ctc = (salary.CTC - salary.variable) / 12

        if company_rule and company_rule.salary_calc_type == SalaryCalculationType.FIXED_DAYS and company_rule.fixed_days:
            divide_by_days = company_rule.fixed_days
        else:
            divide_by_days = days_in_month

        daily_ctc = monthly_ctc / days_in_month

        earnings_breakdown = []

        for comp in salary_components:
            comp_daily = daily_ctc * (comp.percentage / 100)
            total_value = comp_daily * divide_by_days
            if not comp.is_deduction:
                earnings_breakdown.append({
                    "component": comp.component,
                    "amount": round(total_value, 2)
                })
            else:
                deduction_breakdown.append({
                    "component": comp.component,
                    "amount": round(total_value, 2)
                })
        employee_manual_earning = db.query(EmployeeEarning).filter(
            EmployeeEarning.employee_id == employee_id,
            EmployeeEarning.is_manual_monthly_earning == True,
            extract("month", EmployeeEarning.created_at) == payload.month,
            extract("year", EmployeeEarning.created_at) == payload.year
        ).all()
        for employee_earning in employee_manual_earning:
            earnings_breakdown.append({
                "id": employee_earning.id,
                "component": employee_earning.name,
                "amount": round(employee_earning.amount)
            })

        total_earnings = sum(item["amount"] for item in earnings_breakdown)
        # LWP
        lwp_amount = attendance.total_LWP * daily_ctc
        deduction_breakdown = [{"component": "LWP ( Leave without Pay )", "amount": round(lwp_amount, 2)}]

        # Extra employee deductions - Fixed Monthly deductions.
        employee_deductions = db.query(EmployeeDeduction).filter(
            EmployeeDeduction.employee_id == employee_id,
            EmployeeDeduction.amount > 0,
            EmployeeDeduction.is_every_month == True  # You can expand this for manual monthly check
        ).all()

        extra_deduction_total = 0

        for ded in employee_deductions:
            deduction_breakdown.append({
                "component": ded.name,
                "amount": round(ded.amount, 2)
            })
            extra_deduction_total += ded.amount
            
        employee_manual_duduction = db.query(EmployeeDeduction).filter(
            EmployeeDeduction.employee_id == employee_id,
            EmployeeDeduction.is_manual_monthly_deduction == True,
            extract("month", EmployeeDeduction.created_at) == payload.month,
            extract("year", EmployeeDeduction.created_at) == payload.year
        ).all()
        for deb in employee_manual_duduction:
            deduction_breakdown.append({
                "id": deb.id,
                "component": deb.name,
                "amount": round(deb.amount)
            })
            extra_deduction_total += deb.amount

        total_deductions = lwp_amount + extra_deduction_total
        net_pay = round(total_earnings - total_deductions, 2)

        for item in earnings_breakdown:
            comp = item.get("component") or "others"
            report_earnings_breakdown[comp] = report_earnings_breakdown.get(comp, 0) + item["amount"]

        for item in deduction_breakdown:
            comp = item.get("component") or "others"
            report_deduction_breakdown[comp] = report_deduction_breakdown.get(comp, 0) + item["amount"]

        # Step 4: Check existing payroll for the same month/year
        existing_payroll = db.query(SalaryPayroll).filter(
            SalaryPayroll.employees_id == employee_id,
            extract("month", SalaryPayroll.created_at) == payload.month,
            extract("year", SalaryPayroll.created_at) == payload.year
        ).first()
        _, last_day = monthrange(payload.year, payload.month)
        created_at_date = datetime(payload.year, payload.month, last_day)
        if existing_payroll:
            # UPDATE existing
            existing_payroll.comment = None 
            existing_payroll.batch_id = report.id
            existing_payroll.payment_date = created_at_date
            existing_payroll.days_paid = attendance.total_present_days + attendance.total_paid_leaves
            existing_payroll.days_present = attendance.total_present_days
            existing_payroll.days_absent = attendance.total_absent_days
            existing_payroll.deducted_paid_leaves = attendance.total_paid_leaves
            existing_payroll.balance_leave = 0
            existing_payroll.LWP = attendance.total_LWP
            existing_payroll.holidays = attendance.total_holidays
            existing_payroll.week_off_count = attendance.total_weekly_off
            existing_payroll.total_earnings = round(total_earnings, 2)
            existing_payroll.total_deduction = round(total_deductions, 2)
            existing_payroll.pay_status = PayStatusEnum.PENDING
            existing_payroll.earnings_breakdown = earnings_breakdown
            existing_payroll.deduction_breakdown = deduction_breakdown
            existing_payroll.is_approved = False
            existing_payroll.is_calculated = True
            existing_payroll.updated_at = datetime.utcnow()
            existing_payroll.comment = "Updated payroll"
            existing_payroll.daily_ctc = round(daily_ctc, 2)
            existing_payroll.divide_by_days = divide_by_days
            db.add(existing_payroll)
            created_payrolls.append(existing_payroll)
            processed += 1
        else:
            # INSERT new
            payroll = SalaryPayroll(
                employees_id=employee_id,
                batch_id=report.id,
                payment_date=created_at_date,
                days_paid=attendance.total_present_days + attendance.total_paid_leaves,
                days_present=attendance.total_present_days,
                days_absent=attendance.total_absent_days,
                deducted_paid_leaves=attendance.total_paid_leaves,
                balance_leave=0,
                LWP=attendance.total_LWP,
                created_at=created_at_date,
                holidays=attendance.total_holidays,
                week_off_count=attendance.total_weekly_off,
                total_earnings=round(total_earnings, 2),
                total_deduction=round(total_deductions, 2),
                pay_status=PayStatusEnum.PENDING,
                earnings_breakdown=earnings_breakdown,
                deduction_breakdown=deduction_breakdown,
                is_approved=False,
                is_calculated=True,
                comment=None,
                daily_ctc=round(daily_ctc, 2),
                divide_by_days=divide_by_days
            )
            db.add(payroll)
            db.commit()
            created_payrolls.append(payroll)
            
            processed += 1
        
        target_payroll = existing_payroll if existing_payroll else payroll
        if target_payroll and target_payroll.is_calculated:
            employees_count = db.query(Employee).filter(Employee.company == payload.company_id,Employee.is_deleted == False).count()
            existing_instance = db.query(WorkflowInstance).filter(
                WorkflowInstance.module_name == AllowedWorkflowModuleEnum.PAYROLL_GENERATION.value,
                WorkflowInstance.record_id == str(target_payroll.id)
            ).first()
            if not existing_instance:
                if employees_count == 1:
                    target_payroll.is_approved = True
                    db.commit()
                    return {"message": "Created and auto-approved (single employee company)"}
                workflow_instance_and_approvals(
                    db=db,
                    module_name=AllowedWorkflowModuleEnum.PAYROLL_GENERATION.value,
                    record_id=str(target_payroll.id),
                    company_id=payload.company_id,
                    created_by=current_user[0].id  
                )

    db.commit()
    for payroll in created_payrolls:
        db.refresh(payroll)

    report_total_earnings = sum(p.total_earnings for p in created_payrolls)
    report_total_deductions = sum(p.total_deduction for p in created_payrolls)
    
    # Update report
    report.processed_employees = processed
    report.failed_employees = failed
    report.earnings = report_total_earnings
    report.deduction = report_total_deductions
    report.earnings_breakdown = report_earnings_breakdown
    report.deduction_breakdown = report_deduction_breakdown
    report.updated_at = datetime.utcnow()
    db.add(report)
    db.commit()
    db.refresh(report)

    payroll_generate_employees =  [{
        "employee_id": p.employees_id,
        "total_earnings": p.total_earnings,
        "net_pay": net_pay,
        "total_deductions": p.total_deduction,
        "earnings_breakdown": p.earnings_breakdown,
        "deduction_breakdown": p.deduction_breakdown
    } for p in created_payrolls]
    
    return {
        "payroll_generate_employees": payroll_generate_employees,
        "payroll_not_generate_employees": payroll_not_generate_employees
    }


@router.get("/generate_payroll", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-edit-all")
async def generate_payroll(company_id: int, month: int, year: int, db: Session = Depends(get_db),
                           current_user=Depends(get_current_user)):
    company_rule = db.query(CompanyRule).filter(CompanyRule.company_id == company_id).first()
    if not company_rule:
        company_rule = CompanyRule(
            company_id=company_id,
            workdays=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            min_full_day_hours=8,   
            min_half_day_hours=4,   
            salary_calc_type=SalaryCalculationType.MONTH_DAYS,  
            fixed_days=None,
            lwp_enabled=True        
        )
    await send_event("Step1")
    salary_components = db.query(SalaryComponents).all()
    employees = db.query(Employee).filter(
        or_(Employee.is_active == True,
            and_(extract('month', Employee.dol) == month, extract('year', Employee.dol) == year))
    ).order_by(asc(Employee.first_name)).all()
    first_day_of_month = datetime(year, month, 1)
    last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    employees_update_list = []
    employees_insert_list = []
    employee_lwp_list = []
    attendance_date_list = []
    attendance_first_day_of_month = first_day_of_month
    current_date = datetime.now().date()
    employees_without_salary_record = []
    while attendance_first_day_of_month <= last_day_of_month:
        attendance_date_list.append(attendance_first_day_of_month.date())
        attendance_first_day_of_month += timedelta(days=1)
    await send_event("Step2")
    for employee in employees:
        employee_payroll_record = get_payroll_data(db, employee, month, year)
        # if Done payroll - We are not required to do any calculation.
        if employee_payroll_record and employee_payroll_record.is_approved:
            continue
        if employee.work_mode != EmployeeWorkModeEnum.CHECK_IN_NOT_REQUIRED:
            first_day_of_month = datetime(year, month, 1)
            last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            # Get employee present count and date
            total_employee_present_count = 0
            total_absent_count = 0
            employee_present_lists = []
            employee_attendance_list = db.query(EmployeeAttendance).filter(
                EmployeeAttendance.employees_id == employee.id,
                func.cast(EmployeeAttendance.attendance_date, Date).between(
                    first_day_of_month.date(), last_day_of_month.date()
                )).all()
            if not employee_attendance_list:
                continue
            absent_lists = copy.deepcopy(attendance_date_list)
            absent_lists = [d for d in absent_lists if d.strftime("%A") in company_rule.workdays]

            # Get Weekend and holiday count and holiday date list
            if employee.doj > first_day_of_month:
                first_day_of_month = employee.doj
            if employee.dol:
                last_day_of_month = employee.dol
            total_holidays = get_total_holiday_days_in_months(db, first_day_of_month, last_day_of_month)
            total_weekend_lists = [
                d for d in get_week_off_dates_list(first_day_of_month, last_day_of_month)
                if d.strftime("%A") not in company_rule.workdays
            ]
            total_halfdays = []
            for holiday in total_holidays:
                if holiday.date in absent_lists:
                    if employee.dol and employee.dol.date() < holiday.date:
                        continue
                    if employee.doj.date() < holiday.date:
                        absent_lists.remove(holiday.date)
                # If holiday on weekend, remove from weekend list as holiday gets first priority.
                if holiday.date in total_weekend_lists:
                    if employee.dol and employee.dol.date() < holiday.date:
                        continue
                    if employee.doj.date() < holiday.date:
                        total_weekend_lists.remove(holiday.date)

            # Weekendlist without holiday.
            for weekend_date in total_weekend_lists:
                if weekend_date in absent_lists:
                    if employee.dol and employee.dol.date() < weekend_date:
                        continue
                    if employee.doj.date() < weekend_date:
                        absent_lists.remove(weekend_date)

            total_holiday_count = len(total_holidays)
            total_weekend_count = len(total_weekend_lists)
            for employee_attendance in employee_attendance_list:
                employee_present_lists.append(employee_attendance.attendance_date.date())
                if employee_attendance.attendance_date.date() in absent_lists:
                    absent_lists.remove(employee_attendance.attendance_date.date())  # Absent list including Weekends.
                if employee_attendance.is_half_day:
                    total_halfdays.append(employee_attendance.attendance_date.date())
                    total_employee_present_count += 0.5
                else:
                    attendance_hours = (employee_attendance.check_out - employee_attendance.check_in).seconds / 3600 \
                        if employee_attendance.check_in and employee_attendance.check_out else 0
                    if attendance_hours >= company_rule.min_full_day_hours:
                        total_employee_present_count += 1
                    elif attendance_hours >= company_rule.min_half_day_hours:
                        total_halfdays.append(employee_attendance.attendance_date.date())
                        total_employee_present_count += 0.5
                    else:
                        absent_lists.append(employee_attendance.attendance_date.date()) if employee_attendance.attendance_date.date() not in absent_lists else None
                        

            # LWP or Leave adjustment
            total_leave_count = 0
            total_lwp_count = 0
            lwp = 0
            total_leave_count_dol = 0
            employee_absent_missing_records = []
            employee_halfday_missing_records = []

            # Delete existing Entry Absent for a day
            leave_balance_lists = db.query(EmployeeLeavesBalance).filter(
                EmployeeLeavesBalance.employees_id == employee.id,
                func.cast(EmployeeLeavesBalance.credit_date, Date).between(
                    first_day_of_month.date(), last_day_of_month.date()),
                EmployeeLeavesBalance.comments == "Absent for the day"
            ).all()
            for delete_leave in leave_balance_lists:
                db.delete(delete_leave)
            adjustment_leave_balance = db.query(EmployeeLeavesBalance).filter(
                EmployeeLeavesBalance.employees_id == employee.id,
                func.cast(EmployeeLeavesBalance.credit_date, Date) == last_day_of_month,
                EmployeeLeavesBalance.comments == "Payroll adjustment with LWP"
            ).all()
            for adjustment_leave in adjustment_leave_balance:
                db.delete(adjustment_leave)
            db.commit()

            # Full day absent check
            for absent_date in absent_lists:
                if absent_date <= current_date:
                    total_absent_count += 1
                    employee_leave_balance = db.query(EmployeeLeavesBalance).filter(
                        EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.balance == -1,
                        func.cast(EmployeeLeavesBalance.credit_date, Date) == absent_date,
                        EmployeeLeavesBalance.is_deleted == False
                    ).first()
                    if employee_leave_balance:
                        continue
                    else:
                        if not employee.dol:
                            employee_lwp = EmployeeLeavesBalance(
                                employees_id=employee.id,
                                leave_type=2,
                                credit_date=absent_date,
                                balance=-1,
                                comments="Absent for the day"
                            )
                            employee_absent_missing_records.append(employee_lwp)
                        elif absent_date < employee.dol.date():
                            total_leave_count_dol += 1
                            employee_lwp = EmployeeLeavesBalance(
                                employees_id=employee.id,
                                leave_type=2,
                                credit_date=absent_date,
                                balance=-1,
                                comments="Absent for the day"
                            )
                            employee_absent_missing_records.append(employee_lwp)

            # Some absent records was not there in leave balance.
            if employee_absent_missing_records:
                db.bulk_save_objects(employee_absent_missing_records)
                db.commit()

            # Half day absent check
            total_half_count = 0
            for halfday in total_halfdays:
                total_absent_count += 0.5
                total_half_count += 0.5
                emp_half_day = db.query(EmployeeLeavesBalance).filter(
                    EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.balance == -0.5,
                    func.cast(EmployeeLeavesBalance.credit_date, Date) == halfday
                ).first()
                if emp_half_day:
                    continue
                else:
                    if not employee.dol:
                        employee_lwp = EmployeeLeavesBalance(
                            employees_id=employee.id,
                            leave_type=2,
                            credit_date=halfday,
                            balance=-0.5,
                            comments="Absent for the half-day"
                        )
                        employee_halfday_missing_records.append(employee_lwp)
                    elif halfday < employee.dol.date():
                        total_leave_count_dol += 0.5
                        employee_lwp = EmployeeLeavesBalance(
                            employees_id=employee.id,
                            leave_type=2,
                            credit_date=halfday,
                            balance=-0.5,
                            comments="Absent for the half-day"
                        )
                        employee_halfday_missing_records.append(employee_lwp)
            # Some absent records was not there in leave balance.
            if employee_halfday_missing_records:
                db.bulk_save_objects(employee_halfday_missing_records)
                db.commit()

            total_employee_leave_balance = 0
            if employee.is_on_probation:
                # lwp = len(absent_lists) + total_half_count
                lwp = total_absent_count
            else:
                # Total leave balance of employee.
                total_employee_leave_balance = db.query(func.sum(EmployeeLeavesBalance.balance)).filter(
                    EmployeeLeavesBalance.employees_id == employee.id,
                    func.cast(EmployeeLeavesBalance.credit_date, Date).between(
                        employee.doj.date(), last_day_of_month.date()),
                    EmployeeLeavesBalance.is_deleted == False
                ).scalar() or 0

                # LWP Adjustment logic
                if total_employee_leave_balance < 0:
                    lwp = abs(total_employee_leave_balance)
            if employee.dol:
                # lwp = len(absent_lists) - total_leave_count_dol
                lwp = total_absent_count - total_leave_count_dol
            if lwp:
                employee_leave_balance = db.query(EmployeeLeavesBalance).filter(
                    EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.balance == lwp,
                    EmployeeLeavesBalance.is_deleted == False, EmployeeLeavesBalance.credit_date == last_day_of_month
                ).first()
                if not employee_leave_balance:
                    employee_lwp = EmployeeLeavesBalance(
                        employees_id=employee.id,
                        leave_type=2,
                        credit_date=last_day_of_month,
                        balance=lwp,
                        comments="Payroll adjustment with LWP"
                    )
                    db.add(employee_lwp)
                    db.commit()
        else:
            total_holidays = get_total_holiday_days_in_months(db, first_day_of_month, last_day_of_month)
            total_weekend_lists = [
                d for d in get_week_off_dates_list(first_day_of_month, last_day_of_month)
                if d.strftime("%A") not in company_rule.workdays  
            ]
            total_holiday_count = len(total_holidays)
            total_weekend_count = len(total_weekend_lists)
            total_employee_present_count = calendar.monthrange(year, month)[
                                               1] - total_holiday_count - total_weekend_count
            total_absent_count = 0
            total_employee_leave_balance = 0
            lwp = 0
        last_salary_record = get_present_salary_of_employee(db, employee)
        if last_salary_record is None:
            employees_without_salary_record.append(employee)
            continue

        # TODO: Get it from database - HR needs to input.
        if not last_salary_record.month_difference:
            month_difference = get_month_difference(
                last_salary_record.salary_start_date, last_salary_record.salary_end_date
            )
        else:
            month_difference = last_salary_record.month_difference
        bonus = last_salary_record.bonus if last_salary_record.bonus else 0
        variable = last_salary_record.variable if last_salary_record.variable else 0
        monthly_salary = (last_salary_record.CTC - bonus - variable) / month_difference
        pay_per_day = (monthly_salary / count_days_in_month(month, year))

        days_in_month = count_days_in_month(month, year)
        if company_rule.salary_calc_type == SalaryCalculationType.FIXED_DAYS and company_rule.fixed_days:
            pay_per_day = monthly_salary / company_rule.fixed_days
        else:
            pay_per_day = monthly_salary / days_in_month

        earning_breakout = []
        deduction_breakout = []

        for component in salary_components:
            if component.is_deduction:
                deduction_value = abs(monthly_salary * (component.percentage / 100))
                deduction_breakout.append({
                    "component": component.component,
                    "amount": round(deduction_value)
                })
            else:
                earning_value = abs(monthly_salary * (component.percentage / 100))
                earning_breakout.append({
                    "component": component.component,
                    "amount": round(earning_value)
                })

        if lwp and company_rule.lwp_enabled:
            lwp_amount = lwp * pay_per_day
            deduction_breakout.append({
                "component": "LWP ( Leave without Pay )",
                "amount": round(lwp_amount)
            })
        await send_event("step3")
        employee_deduction_list = db.query(EmployeeDeduction).filter(EmployeeDeduction.employee_id == employee.id).all()
        for employee_deduction in employee_deduction_list:
            if employee_deduction.is_every_month:
                deduction_breakout.append({
                    "component": employee_deduction.name,
                    "amount": round(employee_deduction.amount)
                })
        current_month = datetime.now().month
        employee_manual_duduction = db.query(EmployeeDeduction).filter(
            EmployeeDeduction.employee_id == employee.id,
            EmployeeDeduction.is_manual_monthly_deduction == True,
            extract("month", EmployeeDeduction.created_at) == current_month
        ).all()
        for employee_deduction in employee_manual_duduction:
            deduction_breakout.append({
                "id": employee_deduction.id,
                "component": employee_deduction.name,
                "amount": round(employee_deduction.amount)
            })
        employee_manual_earning = db.query(EmployeeEarning).filter(
            EmployeeEarning.employee_id == employee.id,
            EmployeeEarning.is_manual_monthly_earning == True,
            extract("month", EmployeeEarning.created_at) == current_month
        ).all()
        for employee_earning in employee_manual_earning:
            earning_breakout.append({
                "id": employee_earning.id,
                "component": employee_earning.name,
                "amount": round(employee_earning.amount)
            })
            monthly_salary += employee_earning.amount

        total_deduction = sum(item['amount'] for item in deduction_breakout)
        calculated_payroll_data = {
            "total_earnings": round(monthly_salary),
            "total_deduction": total_deduction,
            "earnings_breakdown": earning_breakout,
            "deduction_breakdown": deduction_breakout,
            "payment_date": last_day_of_month.date(),
            "pay_status": PayStatusEnum.PENDING,
            "days_present": total_employee_present_count,
            "days_paid": total_employee_present_count + total_weekend_count + total_holiday_count - lwp,
            "days_absent": total_absent_count if not employee.is_on_probation and not employee.dol else 0,
            "LWP": lwp,
            "updated_at": datetime.now(),
            "holidays": total_holiday_count,
            "week_off_count": total_weekend_count,
            "balance_leave": total_employee_leave_balance
        }
        if employee_payroll_record:
            calculated_payroll_data.update({"id": employee_payroll_record.id})
            employees_update_list.append(calculated_payroll_data)
        else:
            calculated_payroll_data.update({"created_at": last_day_of_month, "employees_id": employee.id})
            payroll_instance = SalaryPayroll(**calculated_payroll_data)
            employees_insert_list.append(payroll_instance)
    await send_event("Step4")
    try:
        employees_without_salary_record = [serialize_employee(emp) for emp in employees_without_salary_record]
        db.bulk_save_objects(employees_insert_list)
        db.bulk_update_mappings(SalaryPayroll, employees_update_list)
        if employee_lwp_list and datetime.now().date() >= last_day_of_month.date():
            db.bulk_save_objects(employee_lwp_list)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=200, detail="Unable to generate. Try again.")
    await send_event("Step5")
    return {
        "message": "Payroll generated successfully.", "employees_without_salary_record": employees_without_salary_record
    }


@router.post(
    "/generate_payroll_by_employee",
    dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))]
)
@check_permissions(permissions="payroll-edit-all")
async def generate_payroll_by_employee(
        request: PayrollGenerationRequest,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    month = request.month
    year = request.year
    employee_ids = request.employee_ids
    employees_update_list = []
    employees_insert_list = []
    employee_lwp_list = []
    attendance_date_list = []

    await send_event("Step1")
    salary_components = db.query(SalaryComponents).all()

    employees = fetch_employees(db, employee_ids, month, year)
    for emp, att in employees:
        print(f"Employee: {emp.first_name} {emp.last_name} ({emp.id})")
        if att:
            print(f"  Attendance: Present={att.total_present_days}, Absent={att.total_absent_days}")
        else:
            print("  Attendance: No data")
    # first_day_of_month = datetime(year, month, 1)
    # last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    #
    # attendance_first_day_of_month = first_day_of_month
    # current_date = datetime.now().date()
    # employees_without_salary_record = []
    # while attendance_first_day_of_month <= last_day_of_month:
    #     attendance_date_list.append(attendance_first_day_of_month.date())
    #     attendance_first_day_of_month += timedelta(days=1)
    # await send_event("Step2")
    # for employee in employees:
    #     employee_payroll_record = get_payroll_data(db, employee, month, year)
    #     # if Done payroll - We are not required to do any calculation.
    #     if employee_payroll_record and employee_payroll_record.is_approved:
    #         continue
    #     if employee.work_mode != EmployeeWorkModeEnum.CHECK_IN_NOT_REQUIRED:
    #         first_day_of_month = datetime(year, month, 1)
    #         last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    #         # Get employee present count and date
    #         total_employee_present_count = 0
    #         total_absent_count = 0
    #         employee_present_lists = []
    #         employee_attendance_list = db.query(EmployeeAttendance).filter(
    #             EmployeeAttendance.employees_id == employee.id,
    #             func.cast(EmployeeAttendance.attendance_date, Date).between(
    #                 first_day_of_month.date(), last_day_of_month.date()
    #             )).all()
    #         if not employee_attendance_list:
    #             continue
    #         absent_lists = copy.deepcopy(attendance_date_list)
    #
    #         # Get Weekend and holiday count and holiday date list
    #         if employee.doj > first_day_of_month:
    #             first_day_of_month = employee.doj
    #         if employee.dol:
    #             last_day_of_month = employee.dol
    #         total_holidays = get_total_holiday_days_in_months(db, first_day_of_month, last_day_of_month)
    #         total_weekend_lists = get_week_off_dates_list(first_day_of_month, last_day_of_month)
    #         total_halfdays = []
    #         for holiday in total_holidays:
    #             if holiday.date in absent_lists:
    #                 if employee.dol and employee.dol.date() < holiday.date:
    #                     continue
    #                 if employee.doj.date() < holiday.date:
    #                     absent_lists.remove(holiday.date)
    #             # If holiday on weekend, remove from weekend list as holiday gets first priority.
    #             if holiday.date in total_weekend_lists:
    #                 if employee.dol and employee.dol.date() < holiday.date:
    #                     continue
    #                 if employee.doj.date() < holiday.date:
    #                     total_weekend_lists.remove(holiday.date)
    #
    #         # Weekendlist without holiday.
    #         for weekend_date in total_weekend_lists:
    #             if weekend_date in absent_lists:
    #                 if employee.dol and employee.dol.date() < weekend_date:
    #                     continue
    #                 if employee.doj.date() < weekend_date:
    #                     absent_lists.remove(weekend_date)
    #
    #         total_holiday_count = len(total_holidays)
    #         total_weekend_count = len(total_weekend_lists)
    #         for employee_attendance in employee_attendance_list:
    #             employee_present_lists.append(employee_attendance.attendance_date.date())
    #             if employee_attendance.attendance_date.date() in absent_lists:
    #                 absent_lists.remove(employee_attendance.attendance_date.date())  # Absent list including Weekends.
    #             if employee_attendance.is_half_day:
    #                 total_halfdays.append(
    #                     employee_attendance.attendance_date.date())  # Make entry in halfday absent list.
    #                 total_employee_present_count += 0.5
    #             else:
    #                 employee_attendance_day = check_attendance_half_day(
    #                     employee_attendance.check_out, employee_attendance.check_in, current_date
    #                 )
    #                 if employee_attendance_day == 0.5:
    #                     total_halfdays.append(employee_attendance.attendance_date.date())
    #                     total_employee_present_count += 0.5
    #                 elif employee_attendance_day == 1:
    #                     total_employee_present_count += 1
    #                 else:
    #                     absent_lists.append(employee_attendance.attendance_date.date()) \
    #                         if employee_attendance.attendance_date.date() not in absent_lists else None
    #         # LWP or Leave adjustment
    #         total_leave_count = 0
    #         total_lwp_count = 0
    #         lwp = 0
    #         total_leave_count_dol = 0
    #         employee_absent_missing_records = []
    #         employee_halfday_missing_records = []
    #
    #         # Delete existing Entry Absent for a day
    #         leave_balance_lists = db.query(EmployeeLeavesBalance).filter(
    #             EmployeeLeavesBalance.employees_id == employee.id,
    #             func.cast(EmployeeLeavesBalance.credit_date, Date).between(
    #                 first_day_of_month.date(), last_day_of_month.date()),
    #             EmployeeLeavesBalance.comments == "Absent for the day"
    #         ).all()
    #         for delete_leave in leave_balance_lists:
    #             db.delete(delete_leave)
    #         adjustment_leave_balance = db.query(EmployeeLeavesBalance).filter(
    #             EmployeeLeavesBalance.employees_id == employee.id,
    #             func.cast(EmployeeLeavesBalance.credit_date, Date) == last_day_of_month,
    #             EmployeeLeavesBalance.comments == "Payroll adjustment with LWP"
    #         ).all()
    #         for adjustment_leave in adjustment_leave_balance:
    #             db.delete(adjustment_leave)
    #         db.commit()
    #
    #         # Full day absent check
    #         for absent_date in absent_lists:
    #             if absent_date <= current_date:
    #                 total_absent_count += 1
    #                 employee_leave_balance = db.query(EmployeeLeavesBalance).filter(
    #                     EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.balance == -1,
    #                     func.cast(EmployeeLeavesBalance.credit_date, Date) == absent_date,
    #                     EmployeeLeavesBalance.is_deleted == False
    #                 ).first()
    #                 if employee_leave_balance:
    #                     continue
    #                 else:
    #                     if not employee.dol:
    #                         employee_lwp = EmployeeLeavesBalance(
    #                             employees_id=employee.id,
    #                             leave_type=2,
    #                             credit_date=absent_date,
    #                             balance=-1,
    #                             comments="Absent for the day"
    #                         )
    #                         employee_absent_missing_records.append(employee_lwp)
    #                     elif absent_date < employee.dol.date():
    #                         total_leave_count_dol += 1
    #                         employee_lwp = EmployeeLeavesBalance(
    #                             employees_id=employee.id,
    #                             leave_type=2,
    #                             credit_date=absent_date,
    #                             balance=-1,
    #                             comments="Absent for the day"
    #                         )
    #                         employee_absent_missing_records.append(employee_lwp)
    #
    #         # Some absent records was not there in leave balance.
    #         if employee_absent_missing_records:
    #             db.bulk_save_objects(employee_absent_missing_records)
    #             db.commit()
    #
    #         # Half day absent check
    #         total_half_count = 0
    #         for halfday in total_halfdays:
    #             total_absent_count += 0.5
    #             total_half_count += 0.5
    #             emp_half_day = db.query(EmployeeLeavesBalance).filter(
    #                 EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.balance == -0.5,
    #                 func.cast(EmployeeLeavesBalance.credit_date, Date) == halfday
    #             ).first()
    #             if emp_half_day:
    #                 continue
    #             else:
    #                 if not employee.dol:
    #                     employee_lwp = EmployeeLeavesBalance(
    #                         employees_id=employee.id,
    #                         leave_type=2,
    #                         credit_date=halfday,
    #                         balance=-0.5,
    #                         comments="Absent for the half-day"
    #                     )
    #                     employee_halfday_missing_records.append(employee_lwp)
    #                 elif halfday < employee.dol.date():
    #                     total_leave_count_dol += 0.5
    #                     employee_lwp = EmployeeLeavesBalance(
    #                         employees_id=employee.id,
    #                         leave_type=2,
    #                         credit_date=halfday,
    #                         balance=-0.5,
    #                         comments="Absent for the half-day"
    #                     )
    #                     employee_halfday_missing_records.append(employee_lwp)
    #         # Some absent records was not there in leave balance.
    #         if employee_halfday_missing_records:
    #             db.bulk_save_objects(employee_halfday_missing_records)
    #             db.commit()
    #
    #         total_employee_leave_balance = 0
    #         if employee.is_on_probation:
    #             # lwp = len(absent_lists) + total_half_count
    #             lwp = total_absent_count
    #         else:
    #             # Total leave balance of employee.
    #             total_employee_leave_balance = db.query(func.sum(EmployeeLeavesBalance.balance)).filter(
    #                 EmployeeLeavesBalance.employees_id == employee.id,
    #                 func.cast(EmployeeLeavesBalance.credit_date, Date).between(
    #                     employee.doj.date(), last_day_of_month.date()),
    #                 EmployeeLeavesBalance.is_deleted == False
    #             ).scalar() or 0
    #
    #             # LWP Adjustment logic
    #             if total_employee_leave_balance < 0:
    #                 lwp = abs(total_employee_leave_balance)
    #         if employee.dol:
    #             # lwp = len(absent_lists) - total_leave_count_dol
    #             lwp = total_absent_count - total_leave_count_dol
    #         if lwp:
    #             employee_leave_balance = db.query(EmployeeLeavesBalance).filter(
    #                 EmployeeLeavesBalance.employees_id == employee.id, EmployeeLeavesBalance.balance == lwp,
    #                 EmployeeLeavesBalance.is_deleted == False, EmployeeLeavesBalance.credit_date == last_day_of_month
    #             ).first()
    #             if not employee_leave_balance:
    #                 employee_lwp = EmployeeLeavesBalance(
    #                     employees_id=employee.id,
    #                     leave_type=2,
    #                     credit_date=last_day_of_month,
    #                     balance=lwp,
    #                     comments="Payroll adjustment with LWP"
    #                 )
    #                 db.add(employee_lwp)
    #                 db.commit()
    #     else:
    #         total_holidays = get_total_holiday_days_in_months(db, first_day_of_month, last_day_of_month)
    #         total_weekend_lists = get_week_off_dates_list(first_day_of_month, last_day_of_month)
    #         total_holiday_count = len(total_holidays)
    #         total_weekend_count = len(total_weekend_lists)
    #         total_employee_present_count = calendar.monthrange(year, month)[
    #                                            1] - total_holiday_count - total_weekend_count
    #         total_absent_count = 0
    #         total_employee_leave_balance = 0
    #         lwp = 0
    #     last_salary_record = get_present_salary_of_employee(db, employee)
    #     if last_salary_record is None:
    #         employees_without_salary_record.append(employee)
    #         continue
    #
    #     # TODO: Get it from database - HR needs to input.
    #     if not last_salary_record.month_difference:
    #         month_difference = get_month_difference(
    #             last_salary_record.salary_start_date, last_salary_record.salary_end_date
    #         )
    #     else:
    #         month_difference = last_salary_record.month_difference
    #     bonus = last_salary_record.bonus if last_salary_record.bonus else 0
    #     variable = last_salary_record.variable if last_salary_record.variable else 0
    #     monthly_salary = (last_salary_record.CTC - bonus - variable) / month_difference
    #     pay_per_day = (monthly_salary / count_days_in_month(month, year))
    #
    #     earning_breakout = []
    #     deduction_breakout = []
    #
    #     for component in salary_components:
    #         if component.is_deduction:
    #             deduction_value = abs(monthly_salary * (component.percentage / 100))
    #             deduction_breakout.append({
    #                 "component": component.component,
    #                 "amount": round(deduction_value)
    #             })
    #         else:
    #             earning_value = abs(monthly_salary * (component.percentage / 100))
    #             earning_breakout.append({
    #                 "component": component.component,
    #                 "amount": round(earning_value)
    #             })
    #
    #     if lwp:
    #         lwp_amount = lwp * pay_per_day
    #         deduction_breakout.append({
    #             "component": "LWP ( Leave without Pay )",
    #             "amount": round(lwp_amount)
    #         })
    #     await send_event("step3")
    #     employee_deduction_list = db.query(EmployeeDeduction).filter(EmployeeDeduction.employee_id == employee.id).all()
    #     for employee_deduction in employee_deduction_list:
    #         if employee_deduction.is_every_month:
    #             deduction_breakout.append({
    #                 "component": employee_deduction.name,
    #                 "amount": round(employee_deduction.amount)
    #             })
    #     current_month = datetime.now().month
    #     employee_manual_duduction = db.query(EmployeeDeduction).filter(
    #         EmployeeDeduction.employee_id == employee.id,
    #         EmployeeDeduction.is_manual_monthly_deduction == True,
    #         extract("month", EmployeeDeduction.created_at) == current_month
    #     ).all()
    #     for employee_deduction in employee_manual_duduction:
    #         deduction_breakout.append({
    #             "id": employee_deduction.id,
    #             "component": employee_deduction.name,
    #             "amount": round(employee_deduction.amount)
    #         })
    #     employee_manual_earning = db.query(EmployeeEarning).filter(
    #         EmployeeEarning.employee_id == employee.id,
    #         EmployeeEarning.is_manual_monthly_earning == True,
    #         extract("month", EmployeeEarning.created_at) == current_month
    #     ).all()
    #     for employee_earning in employee_manual_earning:
    #         earning_breakout.append({
    #             "id": employee_earning.id,
    #             "component": employee_earning.name,
    #             "amount": round(employee_earning.amount)
    #         })
    #         monthly_salary += employee_earning.amount
    #
    #     total_deduction = sum(item['amount'] for item in deduction_breakout)
    #     calculated_payroll_data = {
    #         "total_earnings": round(monthly_salary),
    #         "total_deduction": total_deduction,
    #         "earnings_breakdown": earning_breakout,
    #         "deduction_breakdown": deduction_breakout,
    #         "payment_date": last_day_of_month.date(),
    #         "pay_status": PayStatusEnum.PENDING,
    #         "days_present": total_employee_present_count,
    #         "days_paid": total_employee_present_count + total_weekend_count + total_holiday_count - lwp,
    #         "days_absent": total_absent_count if not employee.is_on_probation and not employee.dol else 0,
    #         "LWP": lwp,
    #         "updated_at": datetime.now(),
    #         "holidays": total_holiday_count,
    #         "week_off_count": total_weekend_count,
    #         "balance_leave": total_employee_leave_balance
    #     }
    #     if employee_payroll_record:
    #         calculated_payroll_data.update({"id": employee_payroll_record.id})
    #         employees_update_list.append(calculated_payroll_data)
    #     else:
    #         calculated_payroll_data.update({"created_at": last_day_of_month, "employees_id": employee.id})
    #         payroll_instance = SalaryPayroll(**calculated_payroll_data)
    #         employees_insert_list.append(payroll_instance)
    # await send_event("Step4")
    # try:
    #     employees_without_salary_record = [serialize_employee(emp) for emp in employees_without_salary_record]
    #     db.bulk_save_objects(employees_insert_list)
    #     db.bulk_update_mappings(SalaryPayroll, employees_update_list)
    #     if employee_lwp_list and datetime.now().date() >= last_day_of_month.date():
    #         db.bulk_save_objects(employee_lwp_list)
    #     db.commit()
    # except IntegrityError as e:
    #     db.rollback()
    #     raise HTTPException(status_code=200, detail="Unable to generate. Try again.")
    # await send_event("Step5")
    # return {
    #     "message": "Payroll generated successfully.", "employees_without_salary_record": employees_without_salary_record
    # }
    return {"message": "ok"}


def bulk_upsert_attendance(db, attendance_list: list[dict]):
    if not attendance_list:
        return

    stmt = insert(EmployeeAttendanceByMonth).values(attendance_list)

    update_fields = {
        "total_working_days": stmt.excluded.total_working_days,
        "total_present_days": stmt.excluded.total_present_days,
        "total_absent_days": stmt.excluded.total_absent_days,
        "total_LWP": stmt.excluded.total_LWP,
        "total_weekly_off": stmt.excluded.total_weekly_off,
        "total_holidays": stmt.excluded.total_holidays,
        "total_WFH": stmt.excluded.total_WFH,
        "total_paid_leaves": stmt.excluded.total_paid_leaves,
    }

    stmt = stmt.on_conflict_do_update(
        constraint="uq_employee_month_year",
        set_=update_fields
    )

    db.execute(stmt)
    db.commit()


async def calculate_attendance_for_emp(month: int, year: int, employees: list, db: Session = Depends(get_db)):
    print(f"month {month}")
    first_day_of_month = datetime(year, month, 1)
    last_day_of_month = (first_day_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    total_days_in_month = monthrange(year, month)[1]

    total_holidays = get_total_holiday_days_in_months(db, first_day_of_month, last_day_of_month)
    total_weekend_lists = get_week_off_dates_list(first_day_of_month, last_day_of_month)
    weekend_and_holidays = len(total_weekend_lists) + len(total_holidays)
    total_working_days = total_days_in_month - weekend_and_holidays

    current_date = datetime.now().date()

    employee_attandance_list = db.query(EmployeeAttendance).filter(
        cast(EmployeeAttendance.attendance_date, Date) == current_date,
        EmployeeAttendance.employees_id.in_([employee.id for employee in employees])
    ).all()

    attendance_map = {att.employees_id: att for att in employee_attandance_list}
    attendance_records = []

    for employee in employees:
        emp_attendance = attendance_map.get(employee.id)
        is_absent = False

        # Adjust DOJ/DOL for working day count (optional refinement)
        # start_date = max(first_day_of_month, employee.doj)
        # end_date = min(last_day_of_month, employee.dol) if employee.dol else last_day_of_month

        emp_data = {
            "employees_id": employee.id,
            "month": month,
            "year": year,
            "total_working_days": total_working_days,
            "total_present_days": 0,
            "total_absent_days": 0,
            "total_LWP": 0,
            "total_weekly_off": len(total_weekend_lists),
            "total_holidays": len(total_holidays),
            "total_WFH": 0,
            "total_paid_leaves": 0,
        }

        if emp_attendance:
            if emp_attendance and emp_attendance.check_in_type.value == EmployeeCheckInType.WFH_CHECK_IN.value:
                emp_data["total_WFH"] += 1
            elif emp_attendance:
                emp_data["total_present_days"] += 1

            else:
                is_absent = True
        else:
            is_absent = True

        if is_absent and not employee.is_on_probation:
            emp_data["total_absent_days"] += 1

            # Check if employee has enough leaves (replace this with your actual leave logic)
            # leaves_available = get_employee_leave_balance(employee.id, db)  # you need to implement this
            leaves_available = db.query(func.sum(EmployeeLeavesBalance.balance)).filter(
                EmployeeLeavesBalance.employees_id == employee.id,
                EmployeeLeavesBalance.is_deleted == False
            ).scalar() or 0

            if leaves_available >= 1:
                emp_data["total_paid_leaves"] += 1
            else:
                emp_data["total_LWP"] += 1
        elif is_absent:
            emp_data["total_absent_days"] += 1
            emp_data["total_LWP"] += 1

        attendance_records.append(emp_data)

    # Bulk upsert
    bulk_upsert_attendance(db, attendance_records)



@router.get("/review_payroll", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def review_payroll(
    company_id: int,
    month: int,
    year: int,
    is_approved: Optional[bool] = Query(False, description="Filter by approval status"),
    limit: Optional[int] = Query(50, description="Limit the number of records returned"),
    search: Optional[str] = Query(None, description="Search by employee name or Id"),
    offset: Optional[int] = Query(0, description="Offset the starting point for records"),
    db: Session = Depends(get_db)
):
    from sqlalchemy import func, extract, or_, and_
    from calendar import monthrange

    # --- Last day of month for DOJ filter ---
    last_day_of_month = monthrange(year, month)[1]
    doj_filter_date = f"{year}-{month:02d}-{last_day_of_month}"

    # --- Payroll subquery: latest payroll per employee for this month/year ---
    payroll_subq = (
        db.query(
            SalaryPayroll.employees_id,
            func.max(SalaryPayroll.id).label("payroll_id"),
            func.bool_or(SalaryPayroll.is_approved).label("is_approved"),
            func.max(SalaryPayroll.pay_status).label("pay_status")
        )
        .filter(
            extract("month", SalaryPayroll.created_at) == month,
            extract("year", SalaryPayroll.created_at) == year
        )
        .group_by(SalaryPayroll.employees_id)
        .subquery()
    )

    # --- Attendance subquery ---
    attendance_subq = (
        db.query(
            EmployeeAttendanceByMonth.employees_id,
            EmployeeAttendanceByMonth.total_working_days,
            EmployeeAttendanceByMonth.total_present_days,
            EmployeeAttendanceByMonth.total_absent_days,
            EmployeeAttendanceByMonth.total_LWP,
            EmployeeAttendanceByMonth.total_weekly_off,
            EmployeeAttendanceByMonth.total_holidays,
            EmployeeAttendanceByMonth.total_WFH,
            EmployeeAttendanceByMonth.total_paid_leaves
        )
        .filter(
            EmployeeAttendanceByMonth.month == month,
            EmployeeAttendanceByMonth.year == year
        )
        .subquery()
    )

    # --- Base employee query ---
    base_query = (
        db.query(Employee)
        .outerjoin(payroll_subq, Employee.id == payroll_subq.c.employees_id)
        .filter(
            Employee.company == company_id,
            Employee.is_active == True,
            Employee.doj <= doj_filter_date,
            or_(
                payroll_subq.c.payroll_id == None,
                payroll_subq.c.is_approved == False
            )
        )
    )

    # Fixed employee count
    total_employees_count = base_query.count()

    if search: 
        search_term = f"%{search}%"
        base_query = base_query.filter(
        or_(
            Employee.first_name.ilike(search_term),
            Employee.last_name.ilike(search_term),
            Employee.employee_id.ilike(search_term)
        )
    )
        
  # --- Step 1: Paginated employees with filters applied ---
    employees_page = (
        base_query
        .order_by(Employee.first_name)
        .offset(offset)
        .limit(limit)
        .all()
    )

    # --- Step 2: Total count before pagination ---
    total_count = base_query.count()

    employee_ids = [emp.id for emp in employees_page]

    # --- Salary and bank info ---
    salary_ids = set(
        r[0] for r in db.query(SalaryHistory.employees_id)
        .filter(SalaryHistory.employees_id.in_(employee_ids))
        .distinct()
    )

    bank_ids = set(
        r[0] for r in db.query(EmployeeBankDetail.employee_id)
        .filter(EmployeeBankDetail.employee_id.in_(employee_ids))
        .distinct()
    )

    # --- Fetch attendance for employees on this page ---
    attendance_map = {
        row.employees_id: row
        for row in db.query(attendance_subq).filter(attendance_subq.c.employees_id.in_(employee_ids)).all()
    }

    # --- Build response ---
    employees = []
    for emp in employees_page:
        attendance = attendance_map.get(emp.id)
        employees.append({
            "id": emp.id,
            "first_name": emp.first_name,
            "last_name": emp.last_name,
            "employee_id": emp.employee_id,
            "job_title": emp.job_title,
            "is_on_probation": emp.is_on_probation,
            "has_salary_data": emp.id in salary_ids,
            "has_bank_info": emp.id in bank_ids,
            "is_approved": getattr(emp, "is_approved", False),
            "pay_status": getattr(emp, "pay_status", "PENDING"),
            "payroll_id": getattr(emp, "payroll_id", None),
            "attendance": {
                "total_working_days": attendance.total_working_days if attendance else 0,
                "total_present_days": attendance.total_present_days if attendance else 0,
                "total_absent_days": attendance.total_absent_days if attendance else 0,
                "total_LWP": attendance.total_LWP if attendance else 0,
                "total_weekly_off": attendance.total_weekly_off if attendance else 0,
                "total_holidays": attendance.total_holidays if attendance else 0,
                "total_WFH": attendance.total_WFH if attendance else 0,
                "total_paid_leaves": attendance.total_paid_leaves if attendance else 0,
            }
        })

    return {
        "total_active_employees": total_count,
        "total_active_employee_count": total_employees_count,
        "active_employees": employees,
        "month": month,
        "year": year
    }


@router.get("/salary_slip", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
@check_permissions(permissions="payroll-view")
async def get_salary_slip_detail(
        month: int, year: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user),
        employees_id: Optional[str] = None,
):
    resolved_employee_id = None
    if employees_id:
        resolved_employee_id = resolve_employee_db_id(db, employees_id)
        if not resolved_employee_id:
            raise HTTPException(status_code=404, detail="Employee details not found.")

    permission_data = current_user[1]
    permission_lists = permission_data.get("permissions_list")
    if employees_id and 'payroll-allow-sensitive' not in permission_lists:
        raise HTTPException(status_code=403, detail="Forbidden")

    employee_salary_data = {}
    employees_details = {}
    department_name = None
    salary_data = None
    if not employees_id:
        resolved_employee_id = current_user[0].id
        salary_data = db.query(SalaryPayroll).filter(
            SalaryPayroll.employees_id == resolved_employee_id,
            extract('month', SalaryPayroll.created_at) == month,
            extract('year', SalaryPayroll.created_at) == year,
            SalaryPayroll.is_approved == True
        ).first()
    else:
        salary_data = db.query(SalaryPayroll).filter(
            SalaryPayroll.employees_id == resolved_employee_id,
            extract('month', SalaryPayroll.created_at) == month,
            extract('year', SalaryPayroll.created_at) == year
        ).first()
    if not salary_data:
        raise HTTPException(status_code=404, detail="Employee salary details not found.")
    employee_details = db.query(Employee).filter(Employee.id == resolved_employee_id).first()
    if not employee_details:
        raise HTTPException(status_code=404, detail="Employee details not found.")
    if employee_details.department_id:
        department_obj = db.query(Department).filter(Department.id == employee_details.department_id).first()
        department_name = department_obj.department
    employees_details.update({
        "name": employee_details.first_name + " " + employee_details.last_name,
        "employee_id": employee_details.employee_id,
        "pan": employee_details.PAN,
        'uan': employee_details.UAN,
        "designation": employee_details.job_title,
        "department": department_name,
        "effective_working_days": calendar.monthrange(year, month)[1]
    })

    employee_bank_details = db.query(EmployeeBankDetail).filter(
        EmployeeBankDetail.employee_id == resolved_employee_id
    ).first()
    if not employee_bank_details:
        employees_details.update({
            "bank_name": None,
            "bank_account_number": None,
        })
    else:
        employees_details.update({
            "bank_name": employee_bank_details.bank_name,
            "bank_account_number": employee_bank_details.number
        })

    total_deduction = salary_data.total_deduction if salary_data.total_deduction else 0
    net_ctc = sum(item['amount'] for item in salary_data.earnings_breakdown)
    employee_salary_data.update({
        "earnings": salary_data.earnings_breakdown,
        "deduction": salary_data.deduction_breakdown,
        "total_earning": round(salary_data.total_earnings),
        "total_deduction": round(total_deduction),
        "lwp": salary_data.LWP,
        "net_payable": round(salary_data.total_earnings - salary_data.total_deduction),
        "employee_details": employees_details,
        "company_info": {
            "name": BLUERAY_COMPANY_NAME if employee_details.company == 1 else HEXAFOLD_COMPANY_NAME,
            "address": COMPANY_ADDRESS,
            "cin": "U62099MH2023PTC398647",
        },
        "payslip_header": f"{calendar.month_name[month]}, {year}",
        "netpay_in_word": number_to_words(round(salary_data.total_earnings - salary_data.total_deduction)),
        "location": "Mumbai"
    })
    return employee_salary_data


@router.post("/get_salary_component", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def generate_salary_component(salary_data: SalaryBaseSchema, db: Session = Depends(get_db)):
    total_ctc = salary_data.amount
    variable = salary_data.variable
    # salary_start_date = salary_data.salary_start_date
    # salary_end_date = salary_data.salary_end_date
    month_difference = salary_data.total_months
    ctc = total_ctc - variable
    salary_breakdown = {}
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
                salary_component.component, amount, monthly_breakdown, yearly_breakdown, month_difference)
        else:
            amount = ctc * (salary_component.percentage / 100, 2)
            salary_breakdown.update({
                salary_component.component: amount
            })
            monthly_breakdown, yearly_breakdown = get_monthly_or_yearly_component(
                salary_component.component, amount, monthly_breakdown, yearly_breakdown, month_difference)

    return {
        "salary_data": salary_data,
        "monthly_breakdown": monthly_breakdown,
        "yearly_breakdown": yearly_breakdown,
        "total_monthly_amount": sum(i['value'] for i in monthly_breakdown),
        'total_yearly_amount': sum(i['value'] for i in yearly_breakdown)
    }


# --------------------------------------------------------------------------------------------------------
# This function creates excel_sheet for Employees_salary

@router.get('/get-salary-excel-sheet', dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def generate_salary_excelsheet(month: int, year: int, db: Session = Depends(get_db),
                                     company_id: Optional[int] = 1,
                                     current_user=Depends(get_current_user)):
    formatted_date = date.today().strftime("%d/%m/%Y")
    salary_objs = db.query(
        case(
            (Employee.company == 1, literal('BLRAPLPAY')),
            (Employee.company == None, None),
            else_='HEXAPAY')
        .label('company'),
        literal('SALPAY').label('pay'),
        case(
            (func.lower(EmployeeBankDetail.bank_name).ilike('%kotak%'), literal('IFT')),
            (EmployeeBankDetail.bank_name == None, None),
            else_=literal('NEFT')
        ).label('payment_method'),
        literal(formatted_date).label('date'),
        case(
            (Employee.company == 1, literal('3448704325')),
            (Employee.company == None, None),
            else_='1447282561')
        .label('company_ac'),
        func.round(SalaryPayroll.total_earnings - SalaryPayroll.total_deduction),
        literal('M').label('G'),
        func.concat(Employee.first_name, ' ', Employee.last_name).label('employee_name'),
        EmployeeBankDetail.ifsc_code,
        EmployeeBankDetail.number,
        literal('9819444027').label('Nishant_sir_number'),
        literal('salary').label('salary'),
    ). \
        join(Employee, Employee.id == SalaryPayroll.employees_id). \
        outerjoin(EmployeeBankDetail, Employee.id == EmployeeBankDetail.employee_id). \
        filter(Employee.is_active == True,
               func.extract('month', SalaryPayroll.payment_date) == month,
               func.extract('year', SalaryPayroll.payment_date) == year,
               Employee.company == company_id).all()

    if len(salary_objs) > 0:
        try:
            df = pd.DataFrame(salary_objs,
                              columns=['Company', 'Pay', 'Payment_Method', 'Date', 'Company_Account_Number',
                                       'Employee_Earnings', 'G', 'Employee_Name', 'Ifsc_Code',
                                       'Employee_Account_Number', 'Nishant_sir_number', 'Salary'])
            # Define the new columns to be added
            new_columns = ['blank1', 'blank2', 'blank3', 'blank4', 'blank5', 'blank6', 'blank7',
                           'blank8', 'blank9', 'blank10', 'blank11', 'blank12']

            # Define the positions where you want to insert the new columns
            insert_positions = [3, 5, 9, 11, 14, 15, 16, 17, 18, 19, 20, 21]

            for col, pos in zip(new_columns, insert_positions):
                df.insert(pos, col, '')

            df['Employee_Earnings'] = df['Employee_Earnings'].fillna(0)

            buffer = BytesIO()
            with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
                df.to_excel(writer, index=False, na_rep='NULL', header=False)
            buffer.seek(0)
            return StreamingResponse(BytesIO(buffer.getvalue()),
                                     media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                     headers={
                                         "Content-Disposition": f"attachment; filename=EmpSalary{formatted_date}.xlsx"})
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail='Unable to generate, Please try agian later')
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='NO Employee_salary details found')


@router.get("/deduction/{employee_id}/", response_model=list[GetDeductionBaseSchema])
@check_permissions(permissions="payroll-view")
async def get_employee_deductions(
        employee_id: str,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_deductions = db.query(EmployeeDeduction).filter(
        EmployeeDeduction.employee_id == employee_id
    ).all()
    if not employee_deductions:
        return []
    return [
        GetDeductionBaseSchema(
            id=deduction.id,
            employee_id=deduction.employee_id,
            name=deduction.name,
            is_every_month=deduction.is_every_month,
            amount=deduction.amount,
            yearly_amount=deduction.amount * 12
        ) for deduction in employee_deductions
    ]


@router.post("/deduction")
@check_permissions(permissions="payroll-add")
async def create_employee_deductions(
        deduction_data: Union[DeductionBaseSchema, list[DeductionBaseSchema]],
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    try:
        deduction_data = deduction_data if isinstance(deduction_data, list) else [deduction_data]
        for data in deduction_data:
            deduction_id = data.id
            del data.id
            if deduction_id:
                employee_deduction = db.query(EmployeeDeduction).filter(EmployeeDeduction.id == deduction_id).first()
                for attr, value in data.dict().items():
                    if hasattr(employee_deduction, attr):
                        setattr(employee_deduction, attr, value)
            else:
                employee_deduction = EmployeeDeduction(**data.dict())
                db.add(employee_deduction)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Unable to create: {str(e)}")

    return {
        "message": "Created successfully"
    }


@router.patch("/deduction/{id}")
@check_permissions(permissions="payroll-edit")
async def update_employee_deduction(
        id: int,
        deduction_data: UpdateDeductionBaseSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_deduction = db.query(EmployeeDeduction).filter(EmployeeDeduction.id == id).first()
    if not employee_deduction:
        raise HTTPException(status_code=400, detail="Employee deduction not found.")
    deduction_non_none_items = {key: value for key, value in deduction_data.dict().items() if value is not None}
    try:
        for attr, value in deduction_non_none_items.items():
            setattr(employee_deduction, attr, value)
        db.commit()
        db.refresh(employee_deduction)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to update employee deduction. Please again later.")
    return {
        "message": "Updated successfully."
    }


@router.delete("/deduction/{id}")
@check_permissions(permissions="payroll-delete")
async def delete_employee_deduction(
        id: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_deduction = db.query(EmployeeDeduction).filter(EmployeeDeduction.id == id).first()
    if not employee_deduction:
        raise HTTPException(status_code=400, detail="Employee deduction not found.")
    try:
        db.delete(employee_deduction)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to delete. Please try again later")

    return {
        "message": "Deleted successfully."
    }


@router.post("/earning")
@check_permissions(permissions="payroll-add")
async def create_employee_deductions(
        earning_data: list[EarningBaseSchema],
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    try:
        for data in earning_data:
            earning_id = data.id
            del data.id
            if earning_id:
                employee_earning = db.query(EmployeeEarning).filter(EmployeeEarning.id == earning_id).first()
                for attr, value in data.dict().items():
                    if hasattr(employee_earning, attr):
                        setattr(employee_earning, attr, value)
            else:
                employee_earning = EmployeeEarning(**data.dict())
                db.add(employee_earning)
        db.commit()
        # db.refresh()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Unable to create: {str(e)}")

    return {
        "message": "Created successfully"
    }


@router.patch("/earning/{id}")
@check_permissions(permissions="payroll-edit")
async def update_employee_deduction(
        id: int,
        deduction_data: UpdateDeductionBaseSchema,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_earning = db.query(EmployeeEarning).filter(EmployeeEarning.id == id).first()
    if not employee_earning:
        raise HTTPException(status_code=400, detail="Employee earning not found.")
    deduction_non_none_items = {key: value for key, value in deduction_data.dict().items() if value is not None}
    try:
        for attr, value in deduction_non_none_items.items():
            setattr(employee_earning, attr, value)
        db.commit()
        db.refresh(employee_earning)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to update employee earnings. Please again later.")
    return {
        "message": "Updated successfully."
    }


@router.delete("/earning/{id}")
@check_permissions(permissions="payroll-delete")
async def delete_employee_deduction(
        id: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user)
):
    employee_earning = db.query(EmployeeEarning).filter(EmployeeEarning.id == id).first()
    if not employee_earning:
        raise HTTPException(status_code=400, detail="Employee earning not found.")
    try:
        db.delete(employee_earning)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to delete. Please try again later")

    return {
        "message": "Deleted successfully."
    }


@router.get("/employee/earning-deduction")
@check_permissions(permissions="payroll-view-all")
async def get_all_employee_earnings_and_deductions(
        company_id: int,
        month: int,
        year: int,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user),
):
    current_month = datetime.now().month
    earnings = db.query(
        EmployeeEarning.id,
        Employee.id.label("employee_id"),
        func.concat(Employee.first_name, literal(" "), Employee.last_name).label("employee_name"),
        EmployeeEarning.name.label("earning_type"),
        EmployeeEarning.amount,
        EmployeeEarning.is_manual_monthly_earning
    ).join(
        Employee, EmployeeEarning.employee_id == Employee.id
    ).filter(
        EmployeeEarning.is_manual_monthly_earning == True,
        extract("month", EmployeeEarning.created_at) == month,
        extract("year", EmployeeEarning.created_at) == year,
        Employee.company == company_id
    ).all()

    deductions = db.query(
        EmployeeDeduction.id,
        Employee.id.label("employee_id"),
        func.concat(Employee.first_name, literal(" "), Employee.last_name).label("employee_name"),
        EmployeeDeduction.name.label("deduction_type"),
        EmployeeDeduction.amount,
        EmployeeDeduction.is_manual_monthly_deduction
    ).join(
        Employee, EmployeeDeduction.employee_id == Employee.id
    ).filter(
        EmployeeDeduction.is_manual_monthly_deduction == True,
        extract("month", EmployeeDeduction.created_at) == month,
        extract("month", EmployeeDeduction.created_at) == month,
        Employee.company == company_id
    ).all()

    return {
        "earnings": [dict(row._mapping) for row in earnings],
        "deductions": [dict(row._mapping) for row in deductions]
    }


@router.get('/salary-report')
async def get_company_salary_report(
    db: Session = Depends(get_db),
    report_id: Optional[int] = Query(None),
    company_id: Optional[int] = Query(None),
    month: Optional[int] = None,
    year: Optional[int] = None
):  
    query = db.query(SalaryPayrollReport)
    
    if report_id:
        query = query.filter(SalaryPayrollReport.id == report_id)
    if company_id:
        query = query.filter(SalaryPayrollReport.company_id == company_id)
    if month: 
        query = query.filter(SalaryPayrollReport.month == month)
    if year:
        query = query.filter(SalaryPayrollReport.year == year)
    result = query.all()
    
    return result
    
    
# Company-Salary-Structure -------------------------------------------------------------------------------------------------------------


@router.post("/comapny-salary-structure", response_model=CompanySalaryStructureResponse)
def create_structure(payload: CompanySalaryStructureCreate, db: Session = Depends(get_db)):
    structure = CompanySalaryStructure(
        name=payload.name,
        company_id=payload.company_id,
        from_amount=payload.from_amount,
        to_amount=payload.to_amount
    )

    db.add(structure)
    db.commit()
    return structure


@router.get("/comapny-salary-structure", response_model=list[CompanySalaryStructureResponse])
def fetch_salary_structures(
    company_id: int | None = Query(None),
    structure_id: int | None = Query(None),
    amount: int | None = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(CompanySalaryStructure)

    if structure_id:
        query = query.filter(CompanySalaryStructure.id == structure_id)

    if company_id:
        query = query.filter(CompanySalaryStructure.company_id == company_id)

    if amount:
        query = query.filter(
            CompanySalaryStructure.from_amount <= amount,
            CompanySalaryStructure.to_amount >= amount
        )

    return query.all()


@router.put("/salary-structure{structure_id}", response_model=CompanySalaryStructureResponse)
def update_salary_structure(
    structure_id: int,
    payload: CompanySalaryStructureUpdate,
    db: Session = Depends(get_db)
):
    structure = db.query(CompanySalaryStructure).filter(
        CompanySalaryStructure.id == structure_id
    ).first()

    if not structure:
        raise HTTPException(status_code=404, detail="Salary structure not found")

    if payload.name is not None:
        structure.name = payload.name
    if payload.from_amount is not None:
        structure.from_amount = payload.from_amount
    if payload.to_amount is not None:
        structure.to_amount = payload.to_amount

    db.commit()
    db.refresh(structure)
    return structure



@router.delete("/salary-structure/{structure_id}")
def delete_structure(structure_id: int, db: Session = Depends(get_db)):
    
    structure = db.query(CompanySalaryStructure).get(structure_id)

    if not structure:
        raise HTTPException(status_code=404, detail="Salary structure not found")

    db.delete(structure)
    db.commit()
    return {"message": "Deleted successfully"}
