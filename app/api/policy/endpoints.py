from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.api.employee.endpoints import get_current_user
from app.api.policy.schemas import UpdatePolicySchema, CreatePolicySchema, PoliciesListSchema
from app.db.models import EmployeePolicy, Employee
from app.dependencies import get_db

router = APIRouter()

# CRUD APIs for EmployeePolicy

@router.post('/')
async def create_policy(create_payload: CreatePolicySchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    existing_user = db.query(Employee).filter(Employee.id == current_user[0].id, Employee.is_active == True).first()
    if not existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User does not exists.")
    payload = create_payload.dict()
    payload.update({"created_by": current_user[0].id, "updated_by": current_user[0].id})
    policy = EmployeePolicy(**payload)
    try:
        db.add(policy)
        db.commit()
        db.refresh(policy)
        return {'message': "Policy created Successfully"}
    except:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Something went wrong.")


@router.get('/', response_model=list[PoliciesListSchema])
async def get_policies(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    return db.query(EmployeePolicy).all()

@router.get('/{policy_id}')
async def get_policy_by_id(policy_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    policy_obj =  db.query(EmployeePolicy).filter(EmployeePolicy.id == policy_id).first()
    if policy_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Policy ID not found.")
    return policy_obj


@router.put('/{policy_id}')
async def update_policy(policy_id: int, update_payload: UpdatePolicySchema ,db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    existing_user = db.query(Employee).filter(Employee.id == current_user[0].id, Employee.is_active == True).first()
    if not existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User does not exists.")
    policy_obj = db.query(EmployeePolicy).filter(EmployeePolicy.id == policy_id).first()
    if policy_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Policy ID {policy_id} not found')
    
    set_payload = update_payload.dict()
    set_payload.update({"updated_at":datetime.now(), "updated_by": current_user[0].id})

    for field, value in set_payload.items():
        setattr(policy_obj, field, value) 
    
    try:
        db.commit()
        return {"message": "Policy updated successfully"}
    except:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Something went wrong.')


@router.delete('/{policy_id}')
async def delete_policy(policy_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    policy_obj = db.query(EmployeePolicy).filter(EmployeePolicy.id == policy_id).first()
    if policy_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Policy ID {policy_id} not found')
    
    try:
        db.delete(policy_obj)
        db.commit()
        return {"message": f"Policy ID - {policy_id} deleted."}
    except:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Something went wrong.')