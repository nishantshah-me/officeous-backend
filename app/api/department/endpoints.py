from fastapi import APIRouter, Depends
from fastapi import HTTPException
from sqlalchemy import func, and_
from sqlalchemy.orm import Session

from app.api.department.schemas import CreateDepartmentSchema, UpdateDepartmentSchema, CreateDesignationSchema
from app.api.employee.endpoints import get_current_user
from app.db.models import Company, Department, Designation
from app.dependencies import get_db

router = APIRouter()



#-------------------------------------------------------------------------------------------------------------------------------
#Departments Crud

@router.get('/{company_id}')
async def get_all_departments_by_company_id(company_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    company_obj = db.query(Company).filter(Company.id == company_id, Company.is_deleted == False).first()
    if company_obj is None:
        raise HTTPException(status_code=400, detail="No company exist with that company id")
    department_objs = db.query(
        Department.id,
        Department.name,
        func.count(Designation.id).label('designation_count')
    ).outerjoin(Designation, and_(Designation.department == Department.id, Designation.is_deleted == False)
    ).filter(Department.company_id == company_id, Department.is_deleted == False
    ).group_by(Department.id, Department.name).all()
    response_list = []
    for obj in department_objs:
        data = {
            'department_id': obj.id,
            'department_name': obj.name,
            'designation_count': obj.designation_count
        }
        response_list.append(data)
    return response_list


@router.post('/')
def create_department(payload: CreateDepartmentSchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    company_obj = db.query(Company).filter(Company.id == payload.company_id, Company.is_deleted == False).first()
    if company_obj is None:
        raise HTTPException(status_code=400, detail="No company exist with that company id")
    
    department_name_obj = db.query(Department).filter(Department.name.ilike(payload.department_name), 
    Department.company_id == payload.company_id, Department.is_deleted == False).first()
    if department_name_obj:
        raise HTTPException(status_code=400, detail="Department name already exist")
    
    create_department_obj = Department(name=payload.department_name, company_id=payload.company_id, created_by=current_user[0].id)
    db.add(create_department_obj)
    db.commit()
    return {
        'msg': 'Department created successfully'
    }


@router.put('/{department_id}')
async def update_department(department_id: int, payload: UpdateDepartmentSchema, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    department_obj = db.query(Department).filter(Department.id == department_id, Department.is_deleted == False).first()
    if department_obj is None:
        raise HTTPException(status_code=400, detail="Department id does not exists.")
    try:
        for field, value in payload.dict().items():
            setattr(department_obj, field, value) 
                            
        db.commit()
        db.refresh(department_obj)
        return {
                "message": "Department updated successfully"
            }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to Update. Please try again later.")


@router.delete('/{department_id}')
async def delete_department(department_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    department_obj = db.query(Department).filter(Department.id == department_id, Department.is_deleted == False).first()
    if department_obj is None:
        raise HTTPException(status_code=400, detail="Department id does not exists.")
    department_obj.is_deleted = True
    db.commit()
    return {
        'msg' : 'Department Deleted Succesfully'
    }

#-------------------------------------------------------------------------------------------------------------------------------
#Designations CRUD

@router.get('/designation/{department_id}')
async def get_all_designations_by_department_id(department_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    designation_objs = db.query(Designation).filter(Designation.department == department_id, Designation.is_deleted == False).all()
    response_list = []
    for obj in designation_objs:
        data = {
            'id': obj.id,
            'designation_name': obj.name
        }
        response_list.append(data)
    return response_list


@router.post('/designation/')
def create_desigantion(payload: CreateDesignationSchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    department_obj = db.query(Department).filter(Department.id == payload.department_id, Department.is_deleted == False,
    Department.company_id == payload.company_id).first()
    if department_obj is None:
        raise HTTPException(status_code=400, detail="Department id and company id do not match.")
    
    designation_name_obj = db.query(Designation).filter(Designation.name.ilike(payload.designation_name), Designation.company_id == payload.company_id, 
    Designation.is_deleted == False).first()
    if designation_name_obj:
        raise HTTPException(status_code=400, detail="Designation already exists.")
    
    create_designation_obj = Designation(name=payload.designation_name, department=payload.department_id, 
    company_id=payload.company_id, created_by=current_user[0].id)
    db.add(create_designation_obj)
    db.commit()
    return {
        'msg': 'Designation created successfully'
    }


@router.put('/designation/{designation_id}')
async def update_designation(designation_id: int, payload: UpdateDepartmentSchema, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    designation_obj = db.query(Designation).filter(Designation.id == designation_id, Department.is_deleted == False).first()
    if designation_obj is None:
        raise HTTPException(status_code=400, detail="Designation id does not exists.")
    try:
        for field, value in payload.dict().items():
            setattr(designation_obj, field, value) 
                            
        db.commit()
        db.refresh(designation_obj)
        return {
                "message": "Designation updated successfully"
            }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to Update. Please try again later.")



@router.delete('/designation/{designation_id}')
async def delete_designation(designation_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    designation_obj = db.query(Designation).filter(Designation.id == designation_id, Designation.is_deleted == False).first()
    if designation_obj is None:
        raise HTTPException(status_code=400, detail="Designation id does not exists.")
    designation_obj.is_deleted = True
    db.commit()
    return {
        'msg' : 'Designation Deleted Succesfully'
    }