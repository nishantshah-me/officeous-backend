from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel
from app.db.models import AllowedWorkflowModuleEnum, ApprovalType, WorkflowStepNameEnum


class WorkflowStepsPostScehema(BaseModel):
    step_name: str
    step_order: int
    approver_role: str
    approval_type: ApprovalType
    sla_days: int
    
class WorkflowStepsResponseScehema(BaseModel):
    id: int
    step_name: Optional[str] = None
    step_order: Optional[int] = None
    approver_role: Optional[str] = None
    approval_type: Optional[ApprovalType] = None
    sla_days: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class WorkflowPostSchema(BaseModel):
    company_id: int
    name: str
    description: str
    module_name: AllowedWorkflowModuleEnum
    workflow_steps: List[WorkflowStepsPostScehema]
    
    
class WorkflowResponseSchema(BaseModel):
    id: int
    company_id: Optional[int] = None
    name: Optional[str] = None
    description: Optional[str] = None
    module_name: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    workflow_steps: List[WorkflowStepsResponseScehema] = None
    
    
class WorkflowStepsUpdateScehema(BaseModel):
    id: Optional[int] = None
    step_name: Optional[str] = None
    step_order: Optional[int] = None
    approver_role: Optional[str] = None
    approval_type: Optional[ApprovalType] = None
    sla_days: Optional[int] = None
      
class WorkflowUpdateSchema(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    module_name: Optional[str] = None
    workflow_steps: Optional[List[WorkflowStepsUpdateScehema]] = None
    