from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session, joinedload

from app.api.employee.endpoints import get_current_user
from app.api.resignation.schemas import EmployeeResignationUpdate, ResignationListSchema, \
    EmployeeResignationCreate, ResignationResponse
from datetime import date
from app.db.models import EmployeeResignation, Employee
from app.dependencies import get_db

router = APIRouter()


@router.post("/")
def create_employee_resignation(
        resignation: EmployeeResignationCreate,
        db: Session = Depends(get_db)
):
    new_resignation = EmployeeResignation(
        employees_id=resignation.employees_id,
        resignation_date=resignation.resignation_date,
        last_working_day=resignation.last_working_day,
        reason=resignation.reason,
        status=resignation.status,
        created_at=date.today(),
        updated_at=None,
        release_type=resignation.release_type,
    )
    db.add(new_resignation)
    db.commit()
    db.refresh(new_resignation)
    return new_resignation


@router.get('/', response_model=ResignationResponse)
async def get_resignations(db: Session = Depends(get_db), current_user=Depends(get_current_user),
                           limit: int = Query(10, gt=0, le=100),
                           offset: int = Query(0, ge=0)):
    total_count = db.query(EmployeeResignation).count()
    resignations = (
        db.query(EmployeeResignation)
        .options(joinedload(EmployeeResignation.employee))
        .offset(offset)
        .limit(limit)
        .all()
    )
    # Serialize the resignations list using Pydantic models
    resignation_list = [ResignationListSchema.from_orm(r) for r in resignations]

    return {
        "total_count": total_count,
        "items": resignation_list
    }


@router.get('/{resignation_id}')
async def get_resignation_by_id(resignation_id: int, db: Session = Depends(get_db),
                                current_user=Depends(get_current_user)):
    obj = db.query(EmployeeResignation).filter(EmployeeResignation.id == resignation_id).first()
    if not obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resignation ID not found.")
    return obj


@router.put("/{resignation_id}")
def update_employee_resignation(
        resignation_id: int,
        updates: EmployeeResignationUpdate,
        db: Session = Depends(get_db)
):
    resignation = db.query(EmployeeResignation).filter(EmployeeResignation.id == resignation_id).first()
    if not resignation:
        raise HTTPException(status_code=404, detail="Resignation not found")

    for field, value in updates.dict(exclude_unset=True).items():
        setattr(resignation, field, value)

    resignation.updated_at = date.today()
    db.commit()
    db.refresh(resignation)
    return resignation


@router.delete("/{resignation_id}")
def delete_employee_resignation(resignation_id: int, db: Session = Depends(get_db)):
    resignation = db.query(EmployeeResignation).filter(EmployeeResignation.id == resignation_id).first()
    if not resignation:
        raise HTTPException(status_code=404, detail="Resignation not found")

    db.delete(resignation)
    db.commit()
    return {"detail": "Resignation deleted successfully"}
