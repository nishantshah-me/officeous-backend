from datetime import datetime, timedelta
from enum import Enum
from typing import Optional
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException
from app.api.employee.endpoints import get_current_user
from app.api.workflow.schemas import WorkflowPostSchema, WorkflowResponseSchema, WorkflowStepsPostScehema, WorkflowStepsResponseScehema, WorkflowStepsUpdateScehema, WorkflowUpdateSchema
from app.db.models import AllowedWorkflowModuleEnum, ApprovalActionEnum, ApprovalType, AssetRequest, Company, Employee, EmployeeDocuments, EmployeeAttendance, EmployeeLeaves, EmployeeRoles, Roles, SalaryHistory, SalaryPayroll, WorkflowApprovalStatusEnum, WorkflowApprovals, WorkflowInstance, WorkflowStepStatusEnum, WorkflowSteps, Workflows
from app.dependencies import get_db
from sqlalchemy import cast, String
router = APIRouter()


# Workflow Crud----------------------------------------------------------------------------------------------------------------------

@router.get('/modules')     
async def get_allowed_worfklow_modules(current_user=Depends(get_current_user)):
    return {
        'modules': [module.value for module in AllowedWorkflowModuleEnum]
    }

@router.get("/approval-roles")     
async def get_approval_roles(
    company_id: int,
    db: Session = Depends(get_db), 
    current_user=Depends(get_current_user)
    ):
    roles = db.query(Roles).filter(Roles.company_id == company_id).all()
    roles_data = []
    for role in roles:
        employee_count = (db.query(func.count(EmployeeRoles.employee_id))
                          .join(Employee, Employee.id == EmployeeRoles.employee_id)
                          .filter(
                              EmployeeRoles.role_id == role.id,
                              Employee.company == role.company_id,
                              Employee.is_active == True
                            )
                          .scalar()
                          )
        roles_data.append ({
            "role_id": role.id,
            "role_name": role.name,
            "company_id": role.company_id,
            "employee_count": employee_count
        })
    return roles_data
   

@router.post("/", response_model=WorkflowResponseSchema)       
async def create_workflow_workflow_step(payload: WorkflowPostSchema, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    company = db.query(Company).filter(Company.id == payload.company_id).first()
    if not company:
        raise HTTPException(status_code=400,detail=f"Company with id {payload.company_id} does not exist")
    new_workflow = Workflows(
        company_id = company.id,
        name = payload.name,
        description = payload.description,
        module_name = payload.module_name,
        is_active = True,
        created_by = current_user[0].id
    )
    db.add(new_workflow)
    db.flush()
    
    step_orders = [step.step_order for step in payload.workflow_steps]
    expected_sequence = list(range(1, len(step_orders) + 1))
    if step_orders != expected_sequence:
        raise HTTPException(status_code=400, detail="Step order must be sequential like 1,2,3...") 
    
    for role in payload.workflow_steps:
        approver_role_value = role.approver_role
        company_role =  db.query(Roles).filter(
                Roles.name.ilike(role.approver_role),
                or_(Roles.company_id == payload.company_id, Roles.company_id == None)
            ).first()
        if not company_role:
            raise HTTPException(status_code=404, detail=f'Role {approver_role_value} not found in company')   
        employees_with_role = (
            db.query(Employee)
                .join(EmployeeRoles, Employee.id == EmployeeRoles.employee_id)
                .filter(
                    EmployeeRoles.role_id == company_role.id,
                    Employee.company == payload.company_id,
                    Employee.is_active == True
                )
                .all()
        )
        if not employees_with_role:
            raise HTTPException(status_code=400, detail=f"No employees found with role '{approver_role_value}'")
            
        new_workflow_step = WorkflowSteps(
            workflow_id=new_workflow.id,
            step_name=role.step_name,
            step_order=role.step_order,
            approver_role=company_role.name,
            approval_type=role.approval_type.value,
            sla_days=role.sla_days
        )
        db.add(new_workflow_step)
    db.commit()
    db.refresh(new_workflow)
    return new_workflow



@router.get('/', response_model=list[WorkflowResponseSchema])       
async def get_workflows(
    company_id: int,
    workflow_id: Optional[int] = None,
    search: Optional[str] = None,
    db: Session=Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = db.query(Workflows).filter(Workflows.company_id == company_id, Workflows.is_active == True)
    if workflow_id:
        query = query.filter(Workflows.id == workflow_id)
    if search:
        query = query.filter(Workflows.name.ilike(f"%{search}%"))

    workflows = query.all()
    return workflows
   
   
@router.patch('/{workflow_id}', response_model=WorkflowResponseSchema)     
async def update_workflow(workflow_id: Optional[int], payload: WorkflowUpdateSchema, db: Session=Depends(get_db), current_user=Depends(get_current_user)):
    # company_id = current_user[0].company
    workflow = db.query(Workflows).filter(Workflows.id == workflow_id, Workflows.is_active == True).first()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    instance_exists = db.query(WorkflowInstance).filter(WorkflowInstance.workflow_id == workflow_id, WorkflowInstance.status == "Pending").first()
    if instance_exists and payload.workflow_steps:
        raise HTTPException(status_code=400, detail="Cannot modify workflow. It is already used in active workflow instance")
    update_data = payload.dict(exclude_unset=True, exclude={"workflow_steps"})
    for key, value in update_data.items():
        setattr(workflow, key, value)
    if payload.workflow_steps is not None:
        roles_list = set()
        for step_data in payload.workflow_steps:
            if step_data.approver_role in roles_list:
                raise HTTPException(status_code=400,detail=f"Role '{step_data.approver_role}' already exists in workflow")
            roles_list.add(step_data.approver_role)
        existing_steps = db.query(WorkflowSteps).filter(WorkflowSteps.workflow_id == workflow_id).all()
        existing_step_map = {step.id: step for step in existing_steps}
        existing_ids = set(existing_step_map.keys())   
        incoming_ids = set()   
        incoming_orders = []

        for step_data in payload.workflow_steps:
            if step_data.step_order is None:
                raise HTTPException(status_code=400, detail="step_order is required")

            incoming_orders.append(step_data.step_order)
            if step_data.id:
                incoming_ids.add(step_data.id)

            if step_data.approver_role:

                role_value = step_data.approver_role

                company_role = db.query(Roles).filter(
                    Roles.name.ilike(role_value),
                    Roles.company_id == workflow.company_id
                ).first()

                if not company_role:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Role '{role_value}' not found"
                    )

                employees_with_role = (
                    db.query(Employee)
                    .join(EmployeeRoles, Employee.id == EmployeeRoles.employee_id)
                    .filter(
                        EmployeeRoles.role_id == company_role.id,
                        Employee.company == workflow.company_id,
                        Employee.is_active == True
                    )
                    .all()
                )

                if not employees_with_role:
                    raise HTTPException(
                        status_code=400,
                        detail=f"No employees found with role '{role_value}'"
                    )
        deleted_ids = existing_ids - incoming_ids   
        is_delete_operation = len(deleted_ids) > 0  
        if not is_delete_operation:

            expected_sequence = list(range(1, len(incoming_orders) + 1))

            if incoming_orders != expected_sequence:
                raise HTTPException(
                    status_code=400,
                    detail=f"Step order must be sequential like {expected_sequence}"
                )
        for step_data in payload.workflow_steps:
            if step_data.id:
                if step_data.id not in existing_step_map:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Step id {step_data.id} not found"
                    )
                step_obj = existing_step_map[step_data.id]
                for key, value in step_data.dict(exclude_unset=True, exclude={"id"}).items():
                    if isinstance(value, Enum):
                        value = value.value
                    setattr(step_obj, key, value)
            else:
                new_step = WorkflowSteps(
                    workflow_id=workflow_id,
                    step_name=step_data.step_name,
                    approver_role=step_data.approver_role,
                    approval_type=step_data.approval_type.value if step_data.approval_type else None,
                    sla_days=step_data.sla_days,
                    step_order=step_data.step_order
                )
                db.add(new_step)
        if is_delete_operation:
            for step in existing_steps:
                if step.id in deleted_ids:
                    db.delete(step)
            db.flush()
            remaining_steps = db.query(WorkflowSteps).filter(
                WorkflowSteps.workflow_id == workflow_id
            ).order_by(WorkflowSteps.step_order).all()

            for index, step in enumerate(remaining_steps, start=1):
                step.step_order = index

    db.commit()
    db.refresh(workflow)
    return workflow
    
    
@router.delete('/{workflow_id}')      
def delete_workflow(workflow_id: int, db: Session=Depends(get_db), current_user=Depends(get_current_user)):
    # company_id = current_user[0].company
    workflow = db.query(Workflows).filter(Workflows.id == workflow_id, Workflows.is_active == True).first()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    instance_exists = db.query(WorkflowInstance).filter(
        WorkflowInstance.workflow_id == workflow_id,
        WorkflowInstance.status == "Pending"
    ).first()
    if instance_exists:
        raise HTTPException(status_code=400, detail="Cannot delete workflow. It is already used in workflow instance")
    workflow.is_active = False
    db.commit()
    return {"message": "Workflow deleted successfully"}


 

# @router.delete('/workflow-step/{workflow_step_id}')
# async def delete_workflow_step(workflow_step_id: int, db: Session=Depends(get_db), current_user=Depends(get_current_user)):
#     workflow_step = db.query(WorkflowSteps).filter(WorkflowSteps.id == workflow_step_id).first()
#     if not workflow_step:
#         raise HTTPException(status_code=404, detail="Workflow step not found")
#     step_in_use = db.query(WorkflowInstance).filter(
#         WorkflowInstance.current_step == workflow_step_id
#     ).first()
#     if step_in_use:
#         raise HTTPException(status_code=400,detail="Cannot delete step. It is already used in active workflow instance")
#     workflow_id = workflow_step.workflow_id
#     deleted_order = workflow_step.step_order
#     db.delete(workflow_step)
#     db.flush()
    
#     db.query(WorkflowSteps).filter(
#         WorkflowSteps.workflow_id == workflow_id, 
#         WorkflowSteps.step_order > deleted_order
#         ).update(
#             {WorkflowSteps.step_order: WorkflowSteps.step_order - 1},
#             synchronize_session=False
#         )
#     db.commit()
#     return {"message": "Workflow step deleted and reordered successfully"}



# @router.post('/', response_model=WorkflowResponseSchema)
# async def create_workflow(payload: WorkflowPostSchema, db: Session=Depends(get_db), current_user = Depends(get_current_user)):
    
#     if payload.module_name not in [e.value for e in AllowedWorkflowModuleEnum]:
#         raise HTTPException(status_code=400, detail='Invalid module name')
    
#     existing_workflow = db.query(Workflows).filter(
#         Workflows.company_id == payload.company_id,
#         Workflows.module_name == payload.module_name,
#         Workflows.is_active == True
#     ).first()
#     if existing_workflow :
#         raise HTTPException(status_code=400, detail=f'Workflow already active for this company')
    
#     new_workflow = Workflows(
#         company_id = payload.company_id,
#         name = payload.name,
#         description = payload.description,
#         module_name = payload.module_name,
#         is_active = payload.is_active,
#         created_by = current_user[0].id
#     )
    
#     db.add(new_workflow)
#     db.commit()
#     db.refresh(new_workflow)
#     return new_workflow

 

        
# @router.patch('/{workflow_id}', response_model=WorkflowResponseSchema)
# async def update_workflow(worflow_id: Optional[int], payload: WorkflowUpdateSchema, db: Session=Depends(get_db)):
#     workflow = db.query(Workflows).filter(Workflows.id == worflow_id).first()
#     if not workflow:
#         raise HTTPException(status_code=404, detail="Workflow not found")
    
#     for key, value in payload.dict(exclude_unset=True).items():
#         setattr(workflow, key, value)
#     db.commit()
#     db.refresh(workflow)
#     return workflow


# WorkflowSteps Crud -------------------------------------------------------------------------------------------------------------

# @router.post('/workflow-step', response_model=WorkflowStepsResponseScehema)
# async def create_worflow_steps(payload: WorkflowStepsPostScehema, db: Session=Depends(get_db)):
#     workflow = db.query(Workflows).filter(Workflows.id == payload.workflow_id).first()
#     if not workflow:
#         raise HTTPException(status_code=400, detail='Invlaid workflow Id')
    
#     company_id = workflow.company_id
#     approver_role = payload.approver_role.value
    
#     #find role in company
#     role = db.query(Roles).filter(Roles.name.ilike(approver_role)).first()
#     if not role:
#         raise HTTPException(status_code=404, detail=f'Role {approver_role} not found')
    
#     employees_with_role = (
#         db.query(Employee)
#         .join(EmployeeRoles, Employee.id == EmployeeRoles.employee_id)
#         .filter(
#             EmployeeRoles.role_id == role.id,
#             Employee.company == company_id,
#             Employee.is_deleted == False
#         )
#         .all()
#         )
#     if len(employees_with_role) == 0:
#         raise HTTPException(status_code=400, detail=f"No employees found with role '{approver_role}' in this company")
        
#     new_workflow_step = WorkflowSteps(
#         workflow_id = payload.workflow_id,
#         step_name = payload.step_name.value,
#         step_order = payload.step_order,
#         approver_role = approver_role,
#         approval_type = payload.approval_type.value
#     )
    
#     db.add(new_workflow_step)
#     db.commit()
#     db.refresh(new_workflow_step)
#     return new_workflow_step


# @router.get('/workflow-steps', response_model=list[WorkflowStepsResponseScehema])
# async def get_worflow_steps(
#     worflow_step_id: Optional[int] = None,
#     workflow_id: Optional[int] = None,
#     db: Session=Depends(get_db),
#     limit: int = 10,
#     offset: Optional[int] = None
# ):
#     if worflow_step_id:
#         workflow_step = db.query(WorkflowSteps).filter(WorkflowSteps.id == worflow_step_id).first()
#         return [workflow_step] if workflow_step else []
#     if workflow_id:
#         workflow_step = (db.query(WorkflowSteps)
#         .filter(WorkflowSteps.workflow_id == workflow_id)
#         .limit(limit)
#         .offset(offset)
#         .all())
#         return workflow_step
    
#     workflow_steps = db.query(WorkflowSteps).limit(limit).offset(offset).all()
#     return workflow_steps


# @router.patch('/workflow-step/{workflow_step_id}', response_model=WorkflowStepsResponseScehema)
# async def update_workflow_step(workflow_step_id: Optional[int], payload: WorkflowStepsUpdateScehema, db: Session=Depends(get_db)):
#     workflow_step = db.query(WorkflowSteps).filter(WorkflowSteps.id == workflow_step_id).first()
#     if not workflow_step:
#         raise HTTPException(status_code=404, detail="Workflow step not found")
    
#     for key, value in payload.dict(exclude_unset=True).items():
#         setattr(workflow_step, key, value)
#     db.commit()
#     db.refresh(workflow_step)
#     return workflow_step

# Approvals ----------------------------------------------------------------------------------------------
       
def get_base_pending_approvals_query(db, current_user, module_name):
    base_query = (
        db.query(
            WorkflowApprovals.id.label("approval_id"),
            WorkflowApprovals.workflow_instance_id,
            WorkflowApprovals.workflow_steps,
            WorkflowApprovals.workflow_step_status,
            WorkflowApprovals.approval_status,
            WorkflowApprovals.comments,
            WorkflowApprovals.created_at,
            WorkflowInstance.module_name,
            WorkflowInstance.record_id,
        )
        .join(WorkflowInstance, WorkflowApprovals.workflow_instance_id == WorkflowInstance.id)
        .join(WorkflowSteps, WorkflowApprovals.workflow_steps == WorkflowSteps.id)
        .filter(
            WorkflowApprovals.approver_id == str(current_user[0].id),
            WorkflowApprovals.workflow_step_status.in_([
                WorkflowStepStatusEnum.PENDING.value,
                WorkflowStepStatusEnum.SKIPPED.value
            ]),
            WorkflowInstance.module_name == module_name
        )
    )
    return base_query



@router.get('/pending-approvals')
async def get_pending_approvals(module_name: AllowedWorkflowModuleEnum, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    base_query = get_base_pending_approvals_query(db, current_user, module_name)
    
    if module_name == AllowedWorkflowModuleEnum.LEAVE.value:
        results = (
            base_query
            .join(EmployeeLeaves, cast(WorkflowInstance.record_id, String) == cast(EmployeeLeaves.id, String))
            .join(Employee, EmployeeLeaves.employees_id == Employee.id)
            .add_columns(
                EmployeeLeaves.id.label("record_id"),
                EmployeeLeaves.start_date,
                EmployeeLeaves.end_date,
                EmployeeLeaves.leave_reason,
                EmployeeLeaves.total_days,
                Employee.first_name,
                Employee.last_name,
                WorkflowSteps.sla_days,
                WorkflowApprovals.due_date
            )
            .filter(WorkflowInstance.module_name == AllowedWorkflowModuleEnum.LEAVE.value)
            .all()
        )
    # elif module_name == AllowedWorkflowModuleEnum.SALARY_REVISION.value:
    #     results = (
    #         base_query
    #         .join(SalaryHistory, cast(WorkflowInstance.record_id, String) == cast(SalaryHistory.id, String))
    #         .join(Employee, SalaryHistory.employees_id == Employee.id)
    #         .add_columns(
    #             SalaryHistory.id.label("record_id"),
    #             SalaryHistory.salary_start_date,
    #             SalaryHistory.salary_end_date,
    #             SalaryHistory.CTC,
    #             Employee.first_name,
    #             Employee.last_name,
    #         )
    #         .filter(WorkflowInstance.module_name == AllowedWorkflowModuleEnum.SALARY_REVISION.value)
    #         .all()
    #     )
    # elif module_name == AllowedWorkflowModuleEnum.PAYROLL_GENERATION.value:
    #     results = (
    #         base_query
    #         .join(SalaryPayroll, cast(WorkflowInstance.record_id, String) == cast(SalaryPayroll.id, String))
    #         .join(Employee, SalaryPayroll.employees_id == Employee.id)
    #         .add_columns(
    #             SalaryPayroll.id.label("record_id"),
    #             Employee.first_name,
    #             Employee.last_name,
    #         )
    #         .filter(WorkflowInstance.module_name == AllowedWorkflowModuleEnum.PAYROLL_GENERATION.value)
    #         .all()
    #     )
        
    elif module_name == AllowedWorkflowModuleEnum.ASSET.value:
        results = (
            base_query
            .join(AssetRequest, cast(WorkflowInstance.record_id, String) == cast(AssetRequest.id, String))
            .join(Employee, AssetRequest.created_by == Employee.id)
            .add_columns(
                AssetRequest.id.label("record_id"),
                Employee.first_name,
                Employee.last_name,
            )
            .filter(WorkflowInstance.module_name == AllowedWorkflowModuleEnum.ASSET.value)
            .all()
        )
        
    elif module_name == AllowedWorkflowModuleEnum.DOCUMENTS.value:
        results = (
            base_query
            .join(EmployeeDocuments, cast(WorkflowInstance.record_id, String) == cast(EmployeeDocuments.id, String))
            .join(Employee, EmployeeDocuments.employee_id == Employee.id)
            .add_columns(
                EmployeeDocuments.id.label("record_id"),
                Employee.first_name,
                Employee.last_name,
            )
            .filter(WorkflowInstance.module_name == AllowedWorkflowModuleEnum.DOCUMENTS.value)
            .all()
        )
    elif module_name == AllowedWorkflowModuleEnum.ATTENDANCE.value:
        results = (
            base_query
            .join(EmployeeAttendance, cast(WorkflowInstance.record_id, String) == cast(EmployeeAttendance.id, String))
            .join(Employee, EmployeeAttendance.employees_id == Employee.id)
            .add_columns(
                EmployeeAttendance.id.label("record_id"),
                Employee.first_name,
                Employee.last_name,
                EmployeeAttendance.check_in,
                EmployeeAttendance.is_half_day
            )
            .filter(WorkflowInstance.module_name == AllowedWorkflowModuleEnum.ATTENDANCE.value)
            .all()
        )
        
    if not results:
        return []

    pending_approvals = []
    for r in results:
        record = {
            "approval_id": r.approval_id,
            "workflow_instance_id": r.workflow_instance_id,
            "module_name": r.module_name,
            "approval_status": r.approval_status,
            "workflow_step_status": r.workflow_step_status,
            "approval_created_at": r.created_at,
            "approval_due_date": r.due_date,
            "sla_days": r.sla_days
        }
        
        if module_name == AllowedWorkflowModuleEnum.LEAVE.value:
            record.update({
                "employee_name": f"{r.first_name} {r.last_name}",
                "leave_period": f"{r.start_date} to {r.end_date}",
                "total_leave_days": r.total_days,
                "leave_reason": r.leave_reason,
            })
        # elif module_name == AllowedWorkflowModuleEnum.SALARY_REVISION.value:
        #     record.update({
        #         "employee_name": f"{r.first_name} {r.last_name}",
        #         "salary_period": f"{r.salary_start_date} to {r.salary_end_date}",
        #         "CTC": r.CTC,
        #     })
        # elif module_name == AllowedWorkflowModuleEnum.PAYROLL_GENERATION.value or module_name == AllowedWorkflowModuleEnum.ASSET.value or module_name == AllowedWorkflowModuleEnum.DOCUMENTS.value:
        #     record.update({
        #         "employee_name": f"{r.first_name} {r.last_name}",
        #     })
        elif module_name == AllowedWorkflowModuleEnum.ATTENDANCE.value:
            record.update({
                "employee_name": f"{r.first_name} {r.last_name}",
                "check_in": r.check_in,
                "is_half_day": r.is_half_day
            })
    pending_approvals.append(record)

    return pending_approvals


def handle_common_approval_logic(db, workflow_instance, approval, action, comments):
    if action == ApprovalActionEnum.REJECT.value:
        approval.approval_status = WorkflowApprovalStatusEnum.COMPLETED.value
        approval.comments = comments
        approval.workflow_step_status = WorkflowStepStatusEnum.REJECTED.value
        workflow_instance.status = WorkflowStepStatusEnum.REJECTED.value
        db.commit()
        return "Rejected"

    elif action == ApprovalActionEnum.APPROVE.value:
        approval.approval_status = WorkflowApprovalStatusEnum.COMPLETED.value
        approval.workflow_step_status = WorkflowStepStatusEnum.APPROVED.value
        approval.comments = comments
        db.commit()

        #check if any other mandatory approval pending
        next_pending = (
            db.query(WorkflowApprovals, WorkflowSteps)
            .join(WorkflowSteps, WorkflowApprovals.workflow_steps == WorkflowSteps.id)
            .filter(
                WorkflowApprovals.workflow_instance_id == workflow_instance.id,
                WorkflowApprovals.workflow_step_status == WorkflowStepStatusEnum.PENDING.value,
                WorkflowApprovals.approval_status == WorkflowApprovalStatusEnum.INACTIVE.value
            ).first()
        )
        
        if next_pending:
            approvals, step = next_pending
            workflow_instance.status = WorkflowStepStatusEnum.PENDING.value
            approvals.approval_status = WorkflowApprovalStatusEnum.ACTIVE.value
            approvals.due_date = datetime.utcnow() + timedelta(days=step.sla_days) if step.sla_days is not None else None
        else:
            workflow_instance.status = WorkflowStepStatusEnum.APPROVED.value

        db.commit()
        return "Approved"

    else:
        raise Exception("Invalid action")


@router.post('/approval-action/{workflow_instance_id}')
async def approve_or_reject_leave(
    workflow_instance_id: int, 
    action: ApprovalActionEnum, 
    comments: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
    ):
    
    workflow_instance = db.query(WorkflowInstance).filter(WorkflowInstance.id == workflow_instance_id).first()
    if not workflow_instance:
        raise HTTPException(status_code=404, detail='Workflow instance not found')
    
    # find pending approvals for approver
    approval = db.query(WorkflowApprovals).filter(
        WorkflowApprovals.workflow_instance_id == workflow_instance_id,
        WorkflowApprovals.approver_id == current_user[0].id,
        WorkflowApprovals.workflow_step_status.in_([
            WorkflowStepStatusEnum.PENDING.value,
            WorkflowStepStatusEnum.SKIPPED.value
        ])
    ).first()
    
    if not approval:
        raise HTTPException(status_code=404, detail='Approval record not found for this approver.')
    if approval.approval_status != WorkflowApprovalStatusEnum.ACTIVE.value:
        raise HTTPException(status_code=400, detail="This workflow step is not active yet. You cannot take action.")
    
    # if approval.due_date and datetime.utcnow() > approval.due_date:
    #     raise HTTPException(status_code=400, detail="SLA time exceeded. Approval not allowed.")
        
    handle_common_approval_logic(db, workflow_instance, approval, action.value, comments)
    
    module_name = workflow_instance.module_name
    if module_name == AllowedWorkflowModuleEnum.LEAVE.value:
        emp_leave = db.query(EmployeeLeaves).filter(EmployeeLeaves.id == workflow_instance.record_id).first()
        if emp_leave:
            # approval_valid_days = db.query(WorkflowSteps).filter(WorkflowSteps.)
            emp_leave.is_approved = (action == ApprovalActionEnum.APPROVE.value) 
            emp_leave.leave_status = 'Approved' if action == ApprovalActionEnum.APPROVE else "Rejected"
            emp_leave.updated_at = datetime.now() 
            approvals = db.query(WorkflowApprovals).filter(
                WorkflowApprovals.workflow_instance_id == workflow_instance.id
            ).all()
            mandatory = []
            for a in approvals:
                step = db.query(WorkflowSteps).get(a.workflow_steps)
                if step.approval_type == ApprovalType.MANDATORY.value:
                    mandatory.append(a)
            pending = [m for m in mandatory if m.workflow_step_status != WorkflowStepStatusEnum.APPROVED.value]
            if len(pending) == 0:
                emp_leave.approved_by = current_user[0].id
    elif module_name == AllowedWorkflowModuleEnum.ASSET.value:
        asset = db.query(AssetRequest).filter(AssetRequest.id == workflow_instance.record_id).first()
        if asset:
            asset.is_approve = (action == ApprovalActionEnum.APPROVE)
    elif module_name == AllowedWorkflowModuleEnum.DOCUMENTS.value:
        document = db.query(EmployeeDocuments).filter(AssetRequest.id == workflow_instance.record_id).first()
        if document:
            document.is_verified = (action == ApprovalActionEnum.APPROVE)
    elif module_name == AllowedWorkflowModuleEnum.ATTENDANCE.value:
        attendance = db.query(EmployeeAttendance).filter(EmployeeAttendance.id == workflow_instance.record_id).first()
        if attendance and workflow_instance.status == WorkflowStepStatusEnum.APPROVED.value:
            if attendance.is_half_day:
                auto_checkout = attendance.check_in + datetime.timedelta(hours=4.5)
            else:   
                auto_checkout = attendance.check_in + datetime.timedelta(hours=9)
            attendance.check_out = auto_checkout
    # elif module_name == AllowedWorkflowModuleEnum.SALARY_REVISION.value:
    #     salary_structure = db.query(SalaryHistory).filter(SalaryHistory.id == workflow_instance.record_id).first()
    #     if salary_structure:
    #         salary_structure.is_salary_verified= (action == ApprovalActionEnum.APPROVE)
    # elif module_name == AllowedWorkflowModuleEnum.PAYROLL_GENERATION.value:
    #     salary_payroll = db.query(SalaryPayroll).filter(SalaryPayroll.id == workflow_instance.record_id).first()
    #     if salary_payroll:
    #         salary_payroll.is_approved = (action == ApprovalActionEnum.APPROVE)
                
    db.commit()
    
    return {'message': f'{module_name} {action.lower()} successfully'}