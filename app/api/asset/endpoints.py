import os
from datetime import datetime, date
from typing import Optional

import magic
import pytz
import sqlalchemy.exc
from fastapi import APIRouter, Depends, UploadFile, Form, HTTPException, status, Query
from sqlalchemy import func, case, distinct
from sqlalchemy.orm import Session, aliased

from app.api.asset.schemas import AssetRequestPostSchema, CreateAssetSchema, UpdateAssetSchema, CreateAssetActivitySchema, \
    CreateAssetDocumentSchema, \
    UpdateAssetDocumentSchema, CreateAssetTypeSchema, UpdateAssetTypeSchema, AssetTypeSchema
from app.api.asset.utils import modifying_data
from app.api.employee.endpoints import get_current_user, workflow_instance_and_approvals
from app.config import settings
from app.constants import ALLOWED_EXTENSIONS, ALLOWED_SIZE, ASSET_ACTIVITY_STATUSES, ALLOWED_ASSET_UPDATE_FIELDS_HISTORY
from app.db.models import AllowedWorkflowModuleEnum, AssetRequest, Assets, DocumentTypes, EmployeeDocuments, Employee, EmployeeAsset, Department, AssetActivity, \
    AssetType, Company
from app.dependencies import get_db
from app.enum_types import AssetActivityEnum, AssetStatusEnum
from app.helper import check_file_size, asset_invoice_handle_path_and_temp, check_id_exists, get_object
from app.service.s3 import S3ClientManager

router = APIRouter()
indian_timezone = pytz.timezone('Asia/Kolkata')


# Asset code starts from here
#------------------------------------------------------------------------------------------------------------
# CRUD api for asset 

@router.post('/')
async def create_asset(create_payload: CreateAssetSchema, current_user = Depends(get_current_user), 
                       db: Session = Depends(get_db)):
    if create_payload.asset_serial_number:
        if db.query(Assets).filter(Assets.asset_serial_number == create_payload.asset_serial_number, Assets.is_deleted == False).first():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Asset Serial Number already exists')
    try: 
        dict_payload = {key: value for key, value in create_payload.dict().items() if value is not None}
        all_empty = all(len(value) == 0 for value in dict_payload.values() if isinstance(value,str)) 
        if all_empty:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='All values are empty')
        if 'asset_type' in dict_payload:
            asset_type_exists = db.query(AssetType).filter(
                AssetType.id == dict_payload['asset_type'],
                AssetType.is_deleted==False
            ).first()
            if not asset_type_exists:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid Asset Type ID or Asset Type Soft Deleted.')    
        asset = Assets(**create_payload.dict())
        db.add(asset)
        db.flush()
        asset_image_ids = [
            dict_payload.get("asset_invoice_id"),
            dict_payload.get("asset_image_id")
        ]
        asset_image_ids = [id for id in asset_image_ids if id is not None]
        asset_activity_obj = AssetActivity(
            asset_id = asset.id, assignee_id = current_user[0].id, 
            status = AssetActivityEnum.in_stock.value,
            asset_image_id = asset_image_ids or None
        )
        db.add(asset_activity_obj)
        db.commit()
        db.refresh(asset)
        return {
            'message': "Asset created Successfully"
        }
    except sqlalchemy.exc.IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Unable to create. Please try again later')


@router.get('/')
async def get_assets(
        asset_type: Optional[str] = Query(None, description="Search by asset_type name or id"),
        company_id: Optional[int] = None,
        search: Optional[str] = Query(None, description="Search by model, brand, or assigned employee"),
        current_user=Depends(get_current_user),
        db: Session = Depends(get_db)
):
    # Subquery: Fetch latest assigned employee per asset
    Employee_Asset_max_created_at = db.query(
        EmployeeAsset.asset_id,
        EmployeeAsset.employee_id,
        EmployeeAsset.assigned_date,
        EmployeeAsset.asset_assigned_condition
    ).filter(
        func.lower(EmployeeAsset.type) == 'assign'
    ).order_by(
        EmployeeAsset.asset_id, EmployeeAsset.created_at.desc()
    ).distinct(EmployeeAsset.asset_id).subquery()

    # Subquery: Fetch last unassigned employee per asset
    Previous_Employee_Asset = db.query(
        EmployeeAsset.asset_id,
        EmployeeAsset.employee_id.label("prev_employee_id"),
        EmployeeAsset.assigned_date.label("prev_assigned_date"),
        EmployeeAsset.asset_assigned_condition.label("prev_asset_assigned_condition")
    ).filter(
        func.lower(EmployeeAsset.type) == 'unassign'
    ).order_by(
        EmployeeAsset.asset_id, EmployeeAsset.created_at.desc()
    ).distinct(EmployeeAsset.asset_id).subquery()

    # Aliases
    ImageDocument = aliased(EmployeeDocuments)
    InvoiceDocument = aliased(EmployeeDocuments)
    EmployeePrev = aliased(Employee)

    # Base Query
    query = db.query(
        Assets.id,
        Assets.asset_number,
        Assets.asset_invoice_number,
        Assets.asset_brand,
        Assets.asset_config,
        Assets.asset_model,
        Assets.asset_type,
        Assets.asset_serial_number,
        Assets.asset_purchase,
        Assets.asset_cost,
        Assets.asset_warranty_expires_date,
        Assets.status,
        Assets.company_id,
        Employee.first_name.label('employee_first_name'),
        Employee.last_name.label('employee_last_name'),
        Employee.email.label('employee_email'),
        Employee_Asset_max_created_at.c.assigned_date.label('asset_assigned_date'),
        Employee_Asset_max_created_at.c.asset_assigned_condition.label('asset_assigned_condition'),
        Previous_Employee_Asset.c.prev_assigned_date,
        Previous_Employee_Asset.c.prev_asset_assigned_condition,
        EmployeePrev.first_name.label('prev_employee_first_name'),
        EmployeePrev.last_name.label('prev_employee_last_name'),
        EmployeePrev.email.label('prev_employee_email'),
        ImageDocument.document_key.label('asset_image_document_key'),
        InvoiceDocument.document_key.label('asset_invoice_document_key')
    ).select_from(
        Assets
    ).join(
        AssetType, Assets.asset_type == AssetType.id
    ).outerjoin(
        Employee_Asset_max_created_at, Assets.id == Employee_Asset_max_created_at.c.asset_id
    ).outerjoin(
        Employee, Employee.id == Employee_Asset_max_created_at.c.employee_id
    ).outerjoin(
        Previous_Employee_Asset, Assets.id == Previous_Employee_Asset.c.asset_id
    ).outerjoin(
        EmployeePrev, EmployeePrev.id == Previous_Employee_Asset.c.prev_employee_id
    ).outerjoin(
        ImageDocument, Assets.asset_image_id == ImageDocument.id
    ).outerjoin(
        InvoiceDocument, Assets.asset_invoice_id == InvoiceDocument.id
    ).filter(
        Assets.is_deleted == False
    )

    # Filter by asset type
    if asset_type:
        try:
            asset_type_id = int(asset_type)
            query = query.filter(AssetType.id == asset_type_id)
        except ValueError:
            query = query.filter(func.lower(AssetType.name) == func.lower(asset_type))

    # Apply search filter
    if search:
        search_lower = f"%{search.lower()}%"
        query = query.filter(
            func.lower(Assets.asset_serial_number).ilike(search_lower) |
            func.lower(Assets.asset_brand).ilike(search_lower) |
            func.lower(Employee.first_name).ilike(search_lower) |
            func.lower(Employee.last_name).ilike(search_lower)
        )

    # Filter by company ID
    if company_id:
        query = query.filter(Assets.company_id == company_id)

    asset_objs = query.all()
    asset_list = []

    for asset in asset_objs:
        response = {
            'Asset_id': asset.id,
            'Asset_number': asset.asset_number or None,
            'asset_invoice_number': asset.asset_invoice_number or None,
            'Asset_brand': asset.asset_brand or None,
            'Asset_config': asset.asset_config or None,
            'Asset_model': asset.asset_model or None,
            'Asset_type': asset.asset_type or None,
            'Asset_serial_number': asset.asset_serial_number or None,
            'Asset_purchase_date': asset.asset_purchase or None,
            'Asset_cost': asset.asset_cost or None,
            'Asset_Warranty': asset.asset_warranty_expires_date or None,
            'Asset_Status': asset.status or None,
            'Employee_name': f"{asset.employee_first_name} {asset.employee_last_name}" if asset.employee_first_name and asset.employee_last_name else None,
            'Employee_email': asset.employee_email or None,
            'asset_assigned_date': asset.asset_assigned_date or None,
            'asset_assigned_condition': asset.asset_assigned_condition or None,
            'asset_image_document_key': asset.asset_image_document_key or None,
            'asset_image_document_url': S3ClientManager().fetch_presigned_url(asset.asset_image_document_key) if asset.asset_image_document_key else None,
            'asset_invoice_document_key': asset.asset_invoice_document_key or None,
            'asset_invoice_document_url': S3ClientManager().fetch_presigned_url(asset.asset_invoice_document_key) if asset.asset_invoice_document_key else None,
            'company_id': asset.company_id,
            'prev_employee_name': f"{asset.prev_employee_first_name} {asset.prev_employee_last_name}" if asset.prev_employee_first_name and asset.prev_employee_last_name else None,
            'prev_employee_email': asset.prev_employee_email or None,
            'prev_assigned_date': asset.prev_assigned_date or None,
            'prev_asset_assigned_condition': asset.prev_asset_assigned_condition or None
        }
        asset_list.append(response)

    return {'total_response_count': len(asset_objs), 'asset_objs': asset_list}


@router.get('/{asset_id}')
async def get_assets_by_id(asset_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    ImageDocument = aliased(EmployeeDocuments)
    InvoiceDocument = aliased(EmployeeDocuments)
    response_list = []
    asset_obj = db.query(
        Assets.id,
        Assets.asset_invoice_number,
        Assets.asset_number,
        Assets.asset_brand,
        Assets.asset_warranty_expires_date,
        Assets.asset_cost,
        Assets.asset_config,
        Assets.asset_model,
        Assets.asset_serial_number,
        Assets.asset_purchase,
        Assets.asset_type,
        Assets.status,
        Assets.company_id,
        EmployeeAsset.type.label('EmployeeAssset_type'),
        EmployeeAsset.employee_id.label('employee_id'),
        Employee.first_name.label('employee_first_name'),
        Employee.last_name.label('employee_last_name'),
        ImageDocument.document_key.label('asset_image_document_key'),
        InvoiceDocument.document_key.label('asset_invoice_document_key'),
        Company.name.label('company_name')
        ).outerjoin(EmployeeAsset, Assets.id == EmployeeAsset.asset_id
        ).outerjoin(Employee, Employee.id == EmployeeAsset.employee_id
        ).outerjoin(ImageDocument, Assets.asset_image_id == ImageDocument.id
        ).outerjoin(InvoiceDocument, Assets.asset_invoice_id == InvoiceDocument.id
        ).outerjoin(Company, Company.id == Assets.company_id
        ).filter(Assets.id == asset_id, Assets.is_deleted == False).all()
    if len(asset_obj) > 0:
        assigned_asset = [row for row in asset_obj if row.EmployeeAssset_type and row.EmployeeAssset_type.lower() == 'assign']
        if assigned_asset:
            data_to_process = assigned_asset
        else:
            data_to_process = [asset_obj[0]]
        modified_data = modifying_data(data_to_process)
        response_list.append(modified_data)
        return response_list
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No Data For That Asset_Id')


@router.get('/asset_history/{asset_id}')
async def get_asset_history(asset_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    asset_objs = db.query(
            Assets.id,
            EmployeeAsset.employee_id,
            EmployeeAsset.assigned_date,
            EmployeeAsset.asset_assigned_condition,
            Employee.first_name,
            Employee.last_name,
            Employee.job_title,
            Department.name,
            db.query(EmployeeDocuments.document_key)
            .filter( EmployeeDocuments.document_type == 'profile_picture', 
                    EmployeeDocuments.employee_id == Employee.id)
            .order_by(EmployeeDocuments.created_at.desc())
            .limit(1).label("document_key")
            ).outerjoin(EmployeeAsset, Assets.id == EmployeeAsset.asset_id
            ).outerjoin(Employee, EmployeeAsset.employee_id == Employee.id
            ).outerjoin(Department, Employee.department_id == Department.id
            ).filter(Assets.id == asset_id).order_by(EmployeeAsset.assigned_date).all()
    response_list=[]
    if len(asset_objs) > 0:
        for asset in asset_objs:
            if asset.employee_id != None:
                response = {
                    'Asset_id': asset.id,
                    'Employee_id': asset.employee_id,
                    'Employee_Assigned_Date': asset.assigned_date if asset.assigned_date else None,
                    'Asset_Assigned_Condition': asset.asset_assigned_condition,
                    'Employee_Name': asset.first_name + ' ' + asset.last_name if asset.first_name and asset.last_name else None,
                    'Employee_Department': asset.job_title,
                    'Employee_profile': S3ClientManager().fetch_presigned_url(asset.document_key) if asset.document_key else None
                }
                response_list.append(response)
            else:
                return []
        return response_list
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No Data For That Asset_Id')


@router.get('/overview/')
async def get_asset_overview(company_id: Optional[int] = None,
                             current_user = Depends(get_current_user),
                             db: Session = Depends(get_db),
                            ):
    categorized_assets = (
        db.query(
            AssetType.id.label('asset_type_id'),
            AssetType.name.label('asset_type'),
            AssetType.image_url.label('image_url'),
            AssetType.created_at.label('created_at'),
            AssetType.company_id.label('company_id'),
            Company.name.label('company_name'),
            Assets.status
        )
        .outerjoin(Assets, (Assets.asset_type == AssetType.id) & (Assets.is_deleted==False))
        .outerjoin(Company, Company.id == AssetType.company_id)
        .filter(
            AssetType.is_deleted == False
        )
    )
    if company_id:
        categorized_assets = categorized_assets.filter(
            AssetType.company_id == company_id
        )
    categorized_assets = categorized_assets.subquery()

    query = db.query(
        categorized_assets.c.asset_type_id,
        categorized_assets.c.asset_type,
        categorized_assets.c.image_url,
        categorized_assets.c.created_at,
        categorized_assets.c.company_id,
        categorized_assets.c.company_name,
        func.count(categorized_assets.c.status).label('total_quantity'),
        func.sum(case((categorized_assets.c.status == 'ASSIGNED', 1), else_=0)).label('in_use_assets'),
        func.sum(case((categorized_assets.c.status == 'AVAILABLE', 1), else_=0)).label('available_assets'),
        func.sum(case((categorized_assets.c.status == 'NOT_AVAILABLE', 1), else_=0)).label('not_available_assets')
    ).group_by(
        categorized_assets.c.asset_type_id,
        categorized_assets.c.asset_type,
        categorized_assets.c.image_url,
        categorized_assets.c.created_at,
        categorized_assets.c.company_id,
        categorized_assets.c.company_name,
    ).order_by(
        categorized_assets.c.created_at.desc()
    ).all()
    if len(query) > 0:
        response_dict = {}
        overview_asset_list = []
        for result in query:
            if result.image_url:
                image_key = result.image_url.split(f'{settings.AWS_BUCKET_NAME}/')[-1]
                make_public = S3ClientManager().set_object_public_read(image_key)
                
            overview_asset_list.append({
                    'asset_type_id': result.asset_type_id,
                    "asset_type": result.asset_type,
                    "image_url": result.image_url,
                    "total_quantity": result.total_quantity,
                    "assigned_assets": result.in_use_assets,
                    "available_assets": result.available_assets,
                    "not_available_assets": result.not_available_assets,
                    "company_id": result.company_id,
                    "company_name": result.company_name,
                })
        response_dict.update({'data' : overview_asset_list})
        return response_dict
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No Data Found')


@router.get('/asset_by_employee_id/{employee_id}')
async def get_asset_by_employee_id(employee_id: str, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    asset_obj = db.query(
        Assets.id,
        Assets.asset_number,
        Assets.asset_type,
        Assets.asset_serial_number,
        EmployeeAsset.assigned_date
    ).join(EmployeeAsset, Assets.id == EmployeeAsset.asset_id
    ).filter(EmployeeAsset.employee_id == employee_id, func.lower(EmployeeAsset.type) == 'assign').all()
    response_list = []
    if len(asset_obj) > 0:
        for asset in asset_obj:
            response = {
                'asset_id': asset.id,
                'asset_number': asset.asset_number,
                'asset_type': asset.asset_type,
                'asset_serial_number': asset.asset_serial_number,
                'asset_assigned_date': asset.assigned_date
            }
            response_list.append(response)
        return response_list
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No Asset exist for that Employee_Id')


@router.put('/{asset_id}')
async def update_asset(asset_id: int, update_payload: UpdateAssetSchema, current_user = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    try:
        asset_obj = db.query(Assets).filter(Assets.id == asset_id, Assets.is_deleted == False).first()
        if not asset_obj:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Asset does not exists.")
        
        asset_type = db.query(AssetType).filter(AssetType.id == asset_obj.asset_type, AssetType.is_deleted == False).first()
        if not asset_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Asset Type ID or Asset Type Soft Deleted."
            )
        
        set_payload = {key: value for key, value in update_payload.dict().items() if value is not None}
        set_payload.update({"updated_at":datetime.now()})

        allowed_asset_update_fields_history = []
        for field, value in set_payload.items():
            if field in ALLOWED_ASSET_UPDATE_FIELDS_HISTORY:
                allowed_asset_update_fields_history.append(field)
            if isinstance(value, str):
                if len(value) > 0:
                    setattr(asset_obj, field, value) 
            elif isinstance(value,datetime) or isinstance(value,date) or isinstance(value, int):
                setattr(asset_obj, field, value)  
        if len(allowed_asset_update_fields_history) > 0:
            create_assetactivity_obj = AssetActivity(asset_id=asset_id, status=AssetActivityEnum.asset_info_edited, assignee_id=current_user[0].id,
            asset_edited_fields=allowed_asset_update_fields_history)
            db.add(create_assetactivity_obj)
        db.commit()
        db.refresh(asset_obj)
        return {
                "message": "Asset updated successfully"
            }
    except sqlalchemy.exc.IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to Update. Please try again later.")
    

@router.delete('/{asset_id}')
async def delete_asset(asset_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    asset_obj = db.query(Assets).filter(Assets.id == asset_id, Assets.is_deleted == False).first()
    if not asset_obj:
        raise HTTPException(status_code=200, detail="Asset does not exists or it is already deleted.")
    try:
        asset_obj.is_deleted = True
        asset_obj.updated_at = datetime.now()
        db.commit()
        db.refresh(asset_obj)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to delete. Please try again later.")
    return{
        'message': 'Asset Deleted Succesfully'
    }


@router.get('/all_asset_allocation_form/')
async def get_all_asset_allocation_form(
    employee_id: Optional[str] = None, 
    limit: Optional[int] = Query(None, description="Limit the number of records returned"),
    offset: Optional[int] = Query(None, description="Offset the starting point for records"),
    company_id: Optional[int] = 1,
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if employee_id:
        obj = db.query(EmployeeAsset).filter(EmployeeAsset.employee_id == employee_id).first()
        if obj: 
            Employee_allocation_obj = db.query(
                EmployeeAsset.employee_id,
                Employee.first_name,
                Employee.last_name,
                Employee.employee_id.label('emp_id'),
                EmployeeAsset.asset_allocation_form_id,
                EmployeeDocuments.document_key
            ).outerjoin(Employee, EmployeeAsset.employee_id == Employee.id
            ).outerjoin(EmployeeDocuments, EmployeeAsset.asset_allocation_form_id == EmployeeDocuments.id
            ).filter(EmployeeAsset.employee_id == employee_id).first()
            return {
                'id': Employee_allocation_obj.employee_id if Employee_allocation_obj.employee_id else None,
                'Emp_id': Employee_allocation_obj.emp_id if Employee_allocation_obj.emp_id else None,
                'Employee_name': Employee_allocation_obj.first_name + ' ' + Employee_allocation_obj.last_name if Employee_allocation_obj.first_name else None,
                'document_key': Employee_allocation_obj.document_key,
                'document_url': S3ClientManager().fetch_presigned_url(Employee_allocation_obj.document_key) if Employee_allocation_obj.document_key else None
            }
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No Data with that employee_id')

    results = db.query(
        distinct(EmployeeAsset.employee_id),
        EmployeeAsset.employee_id,
        Employee.first_name,
        Employee.last_name,
        Employee.employee_id.label('emp_id'),
        EmployeeAsset.asset_allocation_form_id,
        EmployeeDocuments.document_key
    ).outerjoin(Employee, EmployeeAsset.employee_id == Employee.id
    ).outerjoin(EmployeeDocuments, EmployeeAsset.asset_allocation_form_id == EmployeeDocuments.id).filter(
        Employee.company == company_id
    )

    Employee_allocation_objs = results.offset(offset).limit(limit).all()

    response_list = []
    if len(Employee_allocation_objs) > 0:
        for allocation_obj in Employee_allocation_objs:
            response = {
                'id': allocation_obj.employee_id if allocation_obj.employee_id else None,
                'Emp_id': allocation_obj.emp_id if allocation_obj.emp_id else None,
                'Employee_name': allocation_obj.first_name + ' ' + allocation_obj.last_name if allocation_obj.first_name else None,
                'document_key': allocation_obj.document_key,
                'document_url': S3ClientManager().fetch_presigned_url(allocation_obj.document_key) if allocation_obj.document_key else None
            }
            response_list.append(response)
        return {
            'total_response_count': results.count(),
            'asset_objs': response_list
        }
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No Data Exist')


@router.post('/asset-activity')
async def create_asset_activity(create_payload: CreateAssetActivitySchema, current_user = Depends(get_current_user), 
                       db: Session = Depends(get_db)):
    try:       
        dict_payload = {key: value for key, value in create_payload.dict().items() if value is not None}
        all_empty = all(len(value) == 0 for value in dict_payload.values() if isinstance(value,str)) 
        if all_empty:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='All values are empty') 

        if create_payload.activity.lower() == AssetActivityEnum.under_maintenance.value:
            if create_payload.image_id is not None:
                for i in create_payload.image_id:
                    check_id = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == i).first()
                    if check_id:
                        pass
                    else:
                        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Image id is incorrect, its not present in Employee Documens table') 
                asset_activity_obj = AssetActivity(asset_id = create_payload.asset_id, employee_id = create_payload.employee_id, 
                                            description = create_payload.description, status = AssetActivityEnum.under_maintenance.value,
                                            asset_image_id = create_payload.image_id, assignee_id = current_user[0].id,)
                db.add(asset_activity_obj)
            else:
                asset_activity_obj= AssetActivity(asset_id = create_payload.asset_id, employee_id = create_payload.employee_id,
                                                    description = create_payload.description, status = AssetActivityEnum.under_maintenance.value,
                                                    assignee_id = current_user[0].id,)
                db.add(asset_activity_obj)
            asset_obj = db.query(Assets).filter(Assets.id == create_payload.asset_id, Assets.is_deleted == False).first()
            if asset_obj.status == AssetStatusEnum.ASSIGNED.value:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Asset is Assigned to some employee, you cannot change it to under_maintenance,\
                first you have unassign from that employee and then change it to under_maintenance') 
            asset_obj.status = AssetStatusEnum.UNDER_MAINTAINENCE.value
            db.commit()
            db.refresh(asset_activity_obj)
            return {
                'message': "Asset_activity updated to under_maintainece Successfully"
            }
        if create_payload.activity.lower() == AssetActivityEnum.expire.value:
            asset_activity_obj = AssetActivity(asset_id = create_payload.asset_id, assignee_id = current_user[0].id, 
            status = AssetActivityEnum.expire.value, description = create_payload.description)
            db.add(asset_activity_obj)
            asset_obj = db.query(Assets).filter(Assets.id == create_payload.asset_id, Assets.is_deleted == False).first()
            if asset_obj is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Asset is deleted')
            if asset_obj.status == AssetStatusEnum.ASSIGNED.value:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Asset is Assigned to some employee, you cannot discontinue,\
                first you have unassign from that employee and then discontinue') 
            asset_obj.status = AssetStatusEnum.DISCONTINUE.value
            db.commit()
            return {
                'message': "Asset_activity updated to expire Successfully"
            }
        
        if create_payload.activity.lower() == AssetActivityEnum.in_stock.value:
            asset_obj = db.query(Assets).filter(Assets.id == create_payload.asset_id, Assets.is_deleted == False).first()
            if asset_obj is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Asset is deleted')
            asset_activity_obj = AssetActivity(asset_id = create_payload.asset_id, assignee_id = current_user[0].id, 
            status = AssetActivityEnum.in_stock.value, description = create_payload.description)
            asset_obj.status = AssetStatusEnum.AVAILABLE.value
            db.add(asset_activity_obj)
            db.commit()
            return {
                'message': "Asset_activity updated to in_stock Successfully"
            }
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Activity value should be under_maintenance or expire or in_stock') 
    except sqlalchemy.exc.IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Unable to create. Please try again later')


@router.get('/asset_activity/{asset_id}')
async def get_asset_activity(asset_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    assignee = aliased(Employee)
    asset_activity_objs = db.query(AssetActivity.id,
                                   AssetActivity.asset_id,
                                   AssetActivity.employee_id,
                                   Employee.first_name.label('assigned_to'),
                                   Employee.job_title,
                                   db.query(EmployeeDocuments.document_key)
                                   .filter( EmployeeDocuments.document_type == 'profile_picture', 
                                           EmployeeDocuments.employee_id == AssetActivity.employee_id)
                                           .order_by(EmployeeDocuments.created_at.desc())
                                           .limit(1).label("document_key"),
                                    AssetActivity.status,
                                    AssetActivity.description,
                                    AssetActivity.asset_image_id,
                                    AssetActivity.created_at,
                                    AssetActivity.assigned_date,
                                    assignee.first_name.label('assignee')
                                    ).outerjoin( Employee, AssetActivity.employee_id == Employee.id
                                    ).outerjoin(assignee, AssetActivity.assignee_id == assignee.id
                                    ).filter(AssetActivity.asset_id == asset_id).order_by(AssetActivity.created_at.desc()).all()
    if len(asset_activity_objs) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No asset activity records exist with that asset id')
    repsonse_list = []
    for obj in asset_activity_objs:
        image_list = []
        if obj.asset_image_id is not None:
            for i in obj.asset_image_id:
                image_document_key = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == i).first()
                image_list.append(S3ClientManager().fetch_presigned_url(image_document_key.document_key))
        data = {
            'created_at_date': obj.created_at,
            'activities': [{
                'assignee_name': obj.assignee,
                'assigned_date': obj.assigned_date,
                'activity': obj.status,
                'text': ASSET_ACTIVITY_STATUSES.get(obj.status.value, None),
                'description': obj.description,
                'user': {
                    'assigned_to': obj.assigned_to if obj.status in [AssetActivityEnum.assigned, AssetActivityEnum.unassigned] else None,
                    'role': obj.job_title if obj.status in [AssetActivityEnum.assigned, AssetActivityEnum.unassigned] else None,
                    'assigned_to_image': S3ClientManager().fetch_presigned_url(obj.document_key) if obj.document_key else None
                }
            }],       
        }
        if len(image_list) > 0:
            data.update({'asset_images': image_list})
        repsonse_list.append(data)
    return {
        'data': repsonse_list
    }


#------------------------------------------------------------------------------------------------------------
# code for Asset Documents

@router.post('/asset-documents')
async def create_asset_documents(create_payload: CreateAssetDocumentSchema, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_obj = db.query(Employee).filter(Employee.id == create_payload.employee_id, Employee.is_active == True).first()
    if employee_obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Employee not found with that ID.")
    
    asset_obj = db.query(Assets).filter(Assets.id == create_payload.asset_id, Assets.is_deleted == False).first()
    if asset_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'No Asset exist with that id or Asset has been deleted')
    
    document_obj = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == create_payload.document_id, 
    EmployeeDocuments.is_deleted == False).first()
    if document_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'No Document exist with that id or Document has been deleted')
    
    try:
        if asset_obj.asset_all_documents:
            if create_payload.document_id in asset_obj.asset_all_documents:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Document_id already associated with that asset in asset model')
            update_list = asset_obj.asset_all_documents + [create_payload.document_id]
            asset_obj.asset_all_documents = update_list
        else:
            asset_obj.asset_all_documents = [create_payload.document_id]
        document_obj.employee_id = create_payload.employee_id
        document_obj.document_name = create_payload.document_name
        document_obj.updated_at = datetime.now(indian_timezone)
        asset_obj.updated_at = datetime.now(indian_timezone)
        db.commit()
        return {'msg' : 'Asset Document Uploaded succesfully'}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    

@router.get('/asset-documents/')
async def get_asset_documents(asset_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    asset_obj = db.query(Assets).filter(Assets.id == asset_id, Assets.is_deleted == False).first()
    if asset_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'No Asset exist with that id or Asset has been deleted')
    
    if asset_obj.asset_all_documents is None:
        raise  HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'No Documents for that Asset id')
    
    documents_obj = db.query(
        EmployeeDocuments.id,
        EmployeeDocuments.employee_id,
        EmployeeDocuments.document_name,
        EmployeeDocuments.document_key,
        Employee.first_name,
        Employee.last_name
        ).outerjoin( Employee, Employee.id == EmployeeDocuments.employee_id
        ).filter(EmployeeDocuments.id.in_(asset_obj.asset_all_documents), EmployeeDocuments.is_deleted == False).all()
    response_list = []
    for obj in documents_obj:
        data = {
            'id': obj.id,
            'document_name': obj.document_name,
            'employee_name': f'{obj.first_name} {obj.last_name}' if obj.first_name and obj.last_name else None,
            'document_key': obj.document_key if obj.document_key else None,
            'document_url': S3ClientManager().fetch_presigned_url(obj.document_key) if obj.document_key else None
        }
        response_list.append(data)
    return {
        'data': response_list
    }


@router.delete('/asset-documents/{asset_id}')
async def delete_asset_documents(asset_id: int, document_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    asset_obj = db.query(Assets).filter(Assets.id == asset_id, Assets.is_deleted == False).first()
    if not asset_obj:
        raise HTTPException(status_code=200, detail="Asset does not exists.")
    if document_id not in asset_obj.asset_all_documents:
        raise HTTPException(status_code=200, detail="Document Id does not match with this Asset id.")
    document_obj = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == document_id, EmployeeDocuments.is_deleted == False).first()
    if document_obj is None:
        raise HTTPException(status_code=200, detail="Document Id is already deleted.")
    asset_obj.asset_all_documents = [doc for doc in asset_obj.asset_all_documents if doc != document_id]
    asset_obj.updated_at = datetime.now(indian_timezone)
    document_obj.is_deleted = True
    document_obj.updated_at = datetime.now(indian_timezone)
    db.commit()
    return {
        'msg' : 'Asset Document Deleted Succesfully'
    }


@router.put('/asset-documents/{asset_id}')
async def update_asset_document(asset_id: int, document_id: int, update_payload: UpdateAssetDocumentSchema, current_user = Depends(get_current_user), 
    db: Session = Depends(get_db)):
    asset_obj = db.query(Assets).filter(Assets.id == asset_id, Assets.is_deleted == False).first()
    if not asset_obj:
        raise HTTPException(status_code=200, detail="Asset does not exists.")
    
    if document_id not in asset_obj.asset_all_documents:
        raise HTTPException(status_code=200, detail="Document Id does not match with this Asset id.")
    
    document_obj = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == document_id, EmployeeDocuments.is_deleted == False).first()
    if document_obj is None:
        raise HTTPException(status_code=200, detail="Document id is Deleted.")
    
    if update_payload.image_id:
        return {
            'doument_update_url': S3ClientManager().generate_presigned_post_url(document_obj.document_key)
        }
       
    set_payload = {key: value for key, value in update_payload.dict().items() if value is not None}
    set_payload.update({"updated_at":datetime.now()})
    try:
        for field, value in set_payload.items():
            setattr(document_obj, field, value) 
        db.commit()
        return {
            'msg' : 'Asset Docuemnts Updated Succesfully'
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


#------------------------------------------------------------------------------------------------------------
# code for upload Asset invoice and employeeasset allocation form 

@router.post('/asset-invoice-allocation')
async def create_asset_invoice(file: UploadFile, doc_type: int = Form(), 
                               current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    
    if not file:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='Please select a file.')
    
    document_types = db.query(DocumentTypes).all()

    contents = await file.read()

    size = len(contents)
    file_size = check_file_size(size, ALLOWED_SIZE)
    if not file_size:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'Please upload a file under 5MB.')
    
    file_type = magic.from_buffer(buffer=contents, mime=True)
    if file_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'File extension not supported: {file_type}. Please upload one of the following {ALLOWED_EXTENSIONS}')
    
    if not check_id_exists(doc_type, document_types):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=f'Send valid doc_type.')
    
    document_object = get_object(doc_type, document_types)
    doc_name = document_object['type']
    document_type = document_object['category']
    doc_extension = ALLOWED_EXTENSIONS[file_type]
    document_and_temp = asset_invoice_handle_path_and_temp(doc_name, doc_extension)

    document_path = document_and_temp[0]
    temp_filename = document_and_temp[1]
    temp_path = document_and_temp[2]

    os.makedirs(temp_path, exist_ok=True)
    temp_filepath = os.path.join(temp_path,temp_filename)
    
    with open(document_and_temp[3], 'wb') as f:
        f.write(contents)

    try:
        url = S3ClientManager().upload_file_to_bucket(temp_filepath, document_path)
        if url:
            query=EmployeeDocuments( 
            document_type=document_type,
            document_name=doc_name.replace('_', ' ').title(),
            document_key=document_path, 
            created_at=datetime.now(indian_timezone), 
            updated_at=datetime.now(indian_timezone))
            
            db.add(query)
            db.commit()
            db.refresh(query)
            os.remove(temp_filepath)
            return {"document_id": query.id, 'document_type': query.document_name, 'msg': 'Image Uploaded successfully'}
        else:
            os.remove(temp_filepath)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f'Error while uploading file. Try again later.')
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=200, detail=str(e))
    

#------------------------------------------------------------------------------------------------------------
# code for Asset Type

@router.post('/asset-type', response_model=AssetTypeSchema)
async def create_asset_type(create: CreateAssetTypeSchema, db: Session = Depends(get_db), 
                            current_user = Depends(get_current_user)):
    user, _ = current_user
    if create.company_id is not None:
        company = db.query(Company).filter(Company.id == create.company_id).first()
        if not company:
            raise HTTPException(status_code=400, detail="Company does not exist with the given id")
        
    existing_asset_type = db.query(AssetType).filter(
        func.lower(AssetType.name) == func.lower(create.name),
        AssetType.company_id == create.company_id,
        AssetType.is_deleted == False
    ).first()
    if existing_asset_type:
        raise HTTPException(status_code=400, detail="Asset type with this name already exists.")
    
    try:
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        image_key =  f"documents/asset/{create.company_id}_{timestamp}/{create.name.lower()}.jpg"
        presigned_url = S3ClientManager().generate_presigned_post_url(object_key=image_key)

        image_url = S3ClientManager().fetch_public_url(image_key)

        asset_type_data = create.dict(exclude={'image'})
        asset_type = AssetType(
            **asset_type_data,
            image_url=image_url,
            created_by=user.id,
            updated_by=user.id
        )
        db.add(asset_type)
        db.commit()
        db.refresh(asset_type)
        asset_type.image_url = presigned_url
        return asset_type
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Unable to Asset Type')

@router.get('/asset-type/{asset_type_id}', response_model=AssetTypeSchema)
async def read_asset_type(asset_type_id: int, db: Session = Depends(get_db), 
                          current_user = Depends(get_current_user)):
    asset_type = db.query(AssetType).filter(AssetType.id == asset_type_id).first()
    if asset_type is None:
        raise HTTPException(status_code=404, detail="AssetType not found")
    return asset_type

@router.put('/asset-type/{asset_type_id}', response_model=AssetTypeSchema)
async def update_asset_type(asset_type_id: int, update: UpdateAssetTypeSchema, 
                            db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    user, _ = current_user

    asset_type = db.query(AssetType).filter(AssetType.id == asset_type_id).first()
    if asset_type is None:
        raise HTTPException(status_code=404, detail="AssetType not found")
    
    if update.company_id:
        company = db.query(Company).filter(Company.id == update.company_id).first()
        if company is None:
            raise HTTPException(status_code=400, detail="Company does not exits with the given id")
        
    if update.name:
        existing_asset_type = db.query(AssetType).filter(
            func.lower(AssetType.name) == func.lower(update.name),
            AssetType.company_id == asset_type.company_id,
            AssetType.id != asset_type_id,
            AssetType.is_deleted == False
        ).first()
        if existing_asset_type:
            raise HTTPException(status_code=400, detail="Asset type with this name already exists.")
    if asset_type.image_url:
        image_key = asset_type.image_url.split(f'{settings.AWS_BUCKET_NAME}/')[-1]
    else:
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        image_key =  f"documents/asset/{update.company_id}_{timestamp}/{update.name.lower()}.jpg"
    image_presigned_url = S3ClientManager().generate_presigned_post_url(image_key)
    if not image_presigned_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Something went wrong")
    image_url = S3ClientManager().fetch_public_url(image_key)
    
    asset_type.image_url = image_url
    
    for key, value in update.dict().items():
        if key != 'image_url':
            setattr(asset_type, key, value)
    
    asset_type.updated_by = user.id
    asset_type.updated_at = func.now()

    db.commit()
    db.refresh(asset_type)
    asset_type.image_url = image_presigned_url
    return asset_type

@router.delete('/asset-type/{asset_type_id}', response_model=dict)
async def delete_asset_type(asset_type_id: int, db: Session = Depends(get_db), 
                            current_user = Depends(get_current_user)):
    user, _ = current_user

    asset_type = db.query(AssetType).filter(AssetType.id == asset_type_id).first()
    if asset_type is None:
        raise HTTPException(status_code=404, detail="AssetType not found")
    
    associated_assets = db.query(Assets).filter(
        Assets.asset_type == asset_type_id, 
        Assets.is_deleted==False
    ).all()
    if associated_assets:
        raise HTTPException(
            status_code=400, 
            detail="Cannot delete asset type because it has associated assets. Please delete the assets first."
        )
    
    asset_type.is_deleted = True
    asset_type.deleted_by = user.id
    asset_type.deleted_at = func.now()
    db.commit()
    return {"message": "AssetType Deleted Successfully"}


@router.post('/request-asset')
def request_asset(payload: AssetRequestPostSchema, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    emp_id = current_user[0].id
    new_request = AssetRequest(
        created_by = emp_id,
        asset_type = payload.asset_type,
        description = payload.description,
        reason = payload.reason,
    )
    db.add(new_request)
    db.commit()
    db.refresh(new_request)
    
    employee = db.query(Employee).filter(Employee.id == emp_id).first()
    company = db.query(Company).filter(Company.id == employee.company).first()
    
    employee = db.query(Employee).filter(Employee.id == new_request.created_by).first()
    total_emp = db.query(Employee).filter(Employee.company == employee.company).count()
    if total_emp == 1:
        new_request.is_approve = True
        new_request.updated_at = datetime.now()
        db.commit()
        return {'message': 'Asset request created and auto-approved (single employee company)'}
        
    workflow_instance_and_approvals(
        db=db,
        module_name=AllowedWorkflowModuleEnum.ASSET.value,
        record_id=new_request.id,
        company_id=company.id,
        created_by=emp_id
    )
    return {
        'message': 'Request created sucessfully',
        'id': new_request.id,
        'created_by': new_request.created_by,
        'assset_type': new_request.asset_type,
        'description': new_request.description,
        'reason': new_request.reason,
        'is_approve': new_request.is_approve,
        'created_at': new_request.created_at,
        'updated_at': new_request.updated_at
    }
    