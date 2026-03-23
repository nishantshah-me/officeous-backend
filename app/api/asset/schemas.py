from datetime import date, datetime
from typing import Optional, List, Union

from fastapi import HTTPException
from pydantic import BaseModel, validator

from app.enum_types import AssetStatusEnum


class CreateAssetSchema(BaseModel):
    asset_invoice_number:  Optional[str] = None 
    asset_number: Optional[str] = None
    asset_purchase: Optional[date] = None
    asset_serial_number: Optional[str] = None
    asset_type: int
    asset_warranty_expires_date: Optional[date] = None
    asset_invoice_id: Optional[int] = None
    asset_image_id: Optional[int] = None
    asset_model: Optional[str] = None
    asset_brand: Optional[str] = None
    asset_company_name: Optional[str] = None
    asset_config: Optional[str] = None
    asset_cost: Optional[str] = None
    status: Optional[AssetStatusEnum] = None
    company_id: Optional[int] = 1

    @validator('asset_purchase', 'asset_warranty_expires_date', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value
    
class AssetResponse(CreateAssetSchema):
    id: int


class UpdateAssetSchema(BaseModel):
    asset_invoice_number:  Optional[str] = None 
    asset_number: Optional[str] = None
    asset_purchase: Optional[date] = None
    asset_serial_number: Optional[str] = None
    asset_type: Optional[int] = None
    asset_warranty_expires_date: Optional[date] = None
    asset_invoice_id: Optional[int] = None
    asset_image_id: Optional[int] = None
    asset_model: Optional[str] = None
    asset_brand: Optional[str] = None
    asset_company_name: Optional[str] = None
    asset_config: Optional[str] = None
    asset_cost: Optional[str] = None
    status: Optional[AssetStatusEnum] = None
    company_id: Optional[int] = None

    @validator('asset_purchase', 'asset_warranty_expires_date', 'asset_number', 'asset_serial_number', 'asset_model',
               'asset_brand', 'asset_company_name','asset_config','asset_cost', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value 

class CreateAssetActivitySchema(BaseModel):
    activity: str
    asset_id: int
    employee_id: Optional[str] = None
    description: Optional[str] = None
    image_id: Optional[List[int]] = None

    @validator('activity','description', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value 


class CreateAssetDocumentSchema(BaseModel):
    asset_id: int
    employee_id: str
    document_name: str
    document_id: int

class UpdateAssetDocumentSchema(BaseModel):
    employee_id: Optional[str] = None
    document_name: Optional[str] = None
    image_id: Optional[bool] = None

    @validator('document_name', 'employee_id', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=200, detail="Values cannot be empty string.")
        return value

class AssetTypeSchema(BaseModel):
    id: int
    name: str
    image_url: Union[dict, str] = None
    company_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    deleted_at: Optional[datetime] = None
    deleted_by: Optional[str] = None
    is_deleted: bool

class CreateAssetTypeSchema(BaseModel):
    name: str
    company_id: int

    @validator('name', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=200, detail="Values cannot be empty string.")
        return value

class UpdateAssetTypeSchema(BaseModel):
    name: str
    company_id: Optional[int] = None

    @validator('name', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=200, detail="Values cannot be empty string.")
        return value
    
class AssetRequestPostSchema(BaseModel):
    asset_type: int
    description: Optional[str] = None
    reason: str
    
    