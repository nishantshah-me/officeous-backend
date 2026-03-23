# endpoints.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.employee.endpoints import get_current_user
from app.api.permission.schemas import UpdatePermissionBaseSchema
from app.api.permission.utils import transform_response
from app.db.models import Permission
from app.dependencies import get_db
from app.rate_limiter import RateLimiter

router = APIRouter()

@router.get("",dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def read_all_permission(role_id: int, db: Session = Depends(get_db),
                              current_user=Depends(get_current_user)):
    permissions = db.query(Permission).filter(
        Permission.role_id == role_id
    ).order_by(func.lower(Permission.name).asc()).all()
    return transform_response(permissions)


@router.put("", dependencies=[Depends(RateLimiter(requests_limit=50, time_window=60))])
async def update_permission(
    permission_list: list[UpdatePermissionBaseSchema],
    db: Session = Depends(get_db), 
    current_user=Depends(get_current_user)
):
    # Prepare data for bulk update
    update_data = []
    for permission in permission_list:
        obj_data = permission.dict(exclude_none=True)
        update_data.append(obj_data)
    
    try:
        db.bulk_update_mappings(Permission, update_data)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail="Unable to Update. Try again.")
    
    return {
        "message": "Updated successfully."
    }