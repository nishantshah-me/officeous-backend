from datetime import datetime, timedelta, date
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, extract, func, asc

from typing import List

from app.db.models import Employee, EmployeeAttendanceByMonth


def fetch_employees(db: Session, employee_ids: List[int], month: int, year: int):
    return (
        db.query(Employee, EmployeeAttendanceByMonth)
        .outerjoin(
            EmployeeAttendanceByMonth,
            and_(
                Employee.id == EmployeeAttendanceByMonth.employees_id,
                EmployeeAttendanceByMonth.month == month,
                EmployeeAttendanceByMonth.year == year
            )
        )
        .filter(
            Employee.id.in_(employee_ids),
            or_(
                Employee.is_active == True,
                and_(
                    extract('month', Employee.dol) == month,
                    extract('year', Employee.dol) == year
                )
            )
        )
        .order_by(asc(Employee.first_name))
        .all()
    )


def get_attendance_date_range(month: int, year: int) -> List[date]:
    first_day = datetime(year, month, 1)
    last_day = (first_day + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    dates = []
    while first_day <= last_day:
        dates.append(first_day.date())
        first_day += timedelta(days=1)
    return dates
