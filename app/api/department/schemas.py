from fastapi import HTTPException
from pydantic import BaseModel, validator


class CreateDepartmentSchema(BaseModel):
    department_name: str
    company_id: int

    @validator('department_name', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=400, detail="Values cannot be empty string.")
        return value


class UpdateDepartmentSchema(BaseModel):
    name: str

    @validator('name', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=400, detail="Values cannot be empty string.")
        return value

class CreateDesignationSchema(BaseModel):
    department_id: int
    company_id: int
    designation_name: str

    @validator('designation_name', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=400, detail="Values cannot be empty string.")
        return value