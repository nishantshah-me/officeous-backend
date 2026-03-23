from typing import List, Union

from fastapi import APIRouter, Depends, Query, status
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.models import (Project, ProjectReportingInfo, ProjectSMTPInfo, ProjectTeamMember, Employee,
                           ProjectEpic, EpicAttachment, EpicComment, EpicCommentMentions,
                           Story, StoryAttachment, StoryComment, StoryCommentMentions,
                           Task, TaskAttachment, TaskComment, TaskCommentMentions,
                           SubTask, SubtaskAttachment, SubtaskComment, SubTaskCommentMentions,
                           EmployeeDailyTimeLog)  # SQLAlchemy models
from app.dependencies import get_db
from .schemas import (
    ProjectCreate,
    ProjectReportingInfoCreate,
    ProjectReportingInfoResponse,
    ProjectReportingInfoUpdate,
    ProjectSMTPInfoCreate,
    ProjectSMTPInfoResponse,
    ProjectSMTPInfoUpdate,
    ProjectUpdate,
    ProjectResponse,
    ProjectTeamMemberCreate,
    ProjectTeamMemberUpdate,
    ProjectTeamMemberResponse,
)

router = APIRouter()


def _serialize_project_team_member(member: ProjectTeamMember, employee: Employee | None) -> dict:
    return {
        "id": member.id,
        "project_id": member.project_id,
        "team_member_id": member.team_member_id,
        "created_at": member.created_at,
        "employee": {
            "employee_id": employee.employee_id,
            "first_name": employee.first_name,
            "last_name": employee.last_name,
            "job_title": employee.job_title,
            "employment_type": employee.employment_type.value if employee and employee.employment_type else None,
        } if employee else None,
    }


def _serialize_project_smtp_info(smtp_info: ProjectSMTPInfo) -> dict:
    return {
        "id": smtp_info.id,
        "project_id": smtp_info.project_id,
        "smtp_host": smtp_info.smtp_host,
        "smtp_port": smtp_info.smtp_port,
        "smtp_username": smtp_info.smtp_username,
        "smtp_password": None,
        "from_name": smtp_info.from_name,
        "from_email": smtp_info.from_email,
        "reply_to_email": smtp_info.reply_to_email,
        "encryption": smtp_info.encryption,
        "use_smtp_authentication": smtp_info.use_smtp_authentication,
        "created_at": smtp_info.created_at,
        "updated_at": smtp_info.updated_at,
    }



# Create a new project
@router.post("/", response_model=ProjectResponse, status_code=201)
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    try: 
        db_project = Project(**project.dict())
        db.add(db_project)
        db.commit()
        db.refresh(db_project)
        return db_project
    except Exception as e:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail=f'Unable to create Project ------- {e}')  


# Read all projects
@router.get("/", response_model=List[ProjectResponse])
def read_projects(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return db.query(Project).offset(skip).limit(limit).all()


@router.post("/reporting-info", response_model=ProjectReportingInfoResponse, status_code=201)
def create_project_reporting_info(payload: ProjectReportingInfoCreate, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == payload.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    existing_reporting_info = db.query(ProjectReportingInfo).filter(
        ProjectReportingInfo.project_id == payload.project_id
    ).first()
    if existing_reporting_info:
        raise HTTPException(status_code=400, detail="Reporting info already exists for this project")

    try:
        reporting_info = ProjectReportingInfo(**payload.dict())
        db.add(reporting_info)
        db.commit()
        db.refresh(reporting_info)
        return reporting_info
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to create Project Reporting Info ------- {e}",
        )


@router.get("/reporting-info", response_model=ProjectReportingInfoResponse)
def read_project_reporting_info(project_id: int = Query(...), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    reporting_info = db.query(ProjectReportingInfo).filter(
        ProjectReportingInfo.project_id == project_id
    ).first()
    if not reporting_info:
        raise HTTPException(status_code=404, detail="Project reporting info not found")
    return reporting_info


@router.put("/reporting-info/{project_id}", response_model=ProjectReportingInfoResponse)
def update_project_reporting_info(
    project_id: int,
    payload: ProjectReportingInfoUpdate,
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    reporting_info = db.query(ProjectReportingInfo).filter(
        ProjectReportingInfo.project_id == project_id
    ).first()
    if not reporting_info:
        raise HTTPException(status_code=404, detail="Project reporting info not found")

    for key, value in payload.dict(exclude_unset=True).items():
        setattr(reporting_info, key, value)

    db.commit()
    db.refresh(reporting_info)
    return reporting_info


@router.delete("/reporting-info/{project_id}", response_model=dict)
def delete_project_reporting_info(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    reporting_info = db.query(ProjectReportingInfo).filter(
        ProjectReportingInfo.project_id == project_id
    ).first()
    if not reporting_info:
        raise HTTPException(status_code=404, detail="Project reporting info not found")

    db.delete(reporting_info)
    db.commit()
    return {"message": "Project reporting info deleted successfully"}


@router.post("/smtp-info", response_model=ProjectSMTPInfoResponse, status_code=201)
def create_project_smtp_info(payload: ProjectSMTPInfoCreate, db: Session = Depends(get_db)):
    payload_data = payload.dict(exclude={"smtp_password"})
    smtp_info = ProjectSMTPInfo(**payload_data)
    if payload.smtp_password:
        smtp_info.set_smtp_password(payload.smtp_password)
    db.add(smtp_info)
    db.commit()
    db.refresh(smtp_info)
    return _serialize_project_smtp_info(smtp_info)


@router.get("/smtp-info", response_model=ProjectSMTPInfoResponse)
def read_project_smtp_info(project_id: int = Query(...), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    smtp_info = db.query(ProjectSMTPInfo).filter(
        ProjectSMTPInfo.project_id == project_id
    ).first()
    if not smtp_info:
        raise HTTPException(status_code=404, detail="Project SMTP info not found")
    return _serialize_project_smtp_info(smtp_info)


@router.put("/smtp-info/{project_id}", response_model=ProjectSMTPInfoResponse)
def update_project_smtp_info(
    project_id: int,
    payload: ProjectSMTPInfoUpdate,
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    smtp_info = db.query(ProjectSMTPInfo).filter(
        ProjectSMTPInfo.project_id == project_id
    ).first()
    if not smtp_info:
        raise HTTPException(status_code=404, detail="Project SMTP info not found")

    update_data = payload.dict(exclude_unset=True, exclude={"smtp_password"})
    for key, value in update_data.items():
        setattr(smtp_info, key, value)
    if payload.smtp_password:
        smtp_info.set_smtp_password(payload.smtp_password)

    db.commit()
    db.refresh(smtp_info)
    return _serialize_project_smtp_info(smtp_info)


@router.delete("/smtp-info/{project_id}", response_model=dict)
def delete_project_smtp_info(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    smtp_info = db.query(ProjectSMTPInfo).filter(
        ProjectSMTPInfo.project_id == project_id
    ).first()
    if not smtp_info:
        raise HTTPException(status_code=404, detail="Project SMTP info not found")

    db.delete(smtp_info)
    db.commit()
    return {"message": "Project SMTP info deleted successfully"}


@router.post("/team-members", response_model=Union[ProjectTeamMemberResponse, List[ProjectTeamMemberResponse]], status_code=201)
def create_project_team_member(payload: ProjectTeamMemberCreate, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == payload.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    member_ids = payload.team_member_id if isinstance(payload.team_member_id, list) else [payload.team_member_id]

    # prevent duplicate member ids in the same request
    if len(set(member_ids)) != len(member_ids):
        raise HTTPException(status_code=400, detail="Duplicate team_member_id values in request")

    existing_employees = db.query(Employee.id).filter(Employee.id.in_(member_ids)).all()
    existing_employee_ids = {employee_id for employee_id, in existing_employees}
    missing_member_ids = [member_id for member_id in member_ids if member_id not in existing_employee_ids]
    if missing_member_ids:
        raise HTTPException(
            status_code=404,
            detail=f"Team member(s) not found: {', '.join(missing_member_ids)}"
        )

    existing_member_entries = db.query(ProjectTeamMember).filter(
        ProjectTeamMember.project_id == payload.project_id,
        ProjectTeamMember.team_member_id.in_(member_ids)
    ).all()
    if existing_member_entries:
        existing_member_ids = [entry.team_member_id for entry in existing_member_entries]
        raise HTTPException(
            status_code=400,
            detail=f"Team member(s) already added to project: {', '.join(existing_member_ids)}"
        )

    try:
        created_members = [
            ProjectTeamMember(project_id=payload.project_id, team_member_id=member_id)
            for member_id in member_ids
        ]
        db.add_all(created_members)
        db.commit()
        for member in created_members:
            db.refresh(member)

        if len(created_members) == 1:
            return created_members[0]
        return created_members
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Unable to create Project Team Member ------- {e}")


@router.get("/team-members", response_model=List[ProjectTeamMemberResponse])
def read_project_team_members(
    project_id: int = Query(...),
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    project_team_members = (
        db.query(ProjectTeamMember, Employee)
        .outerjoin(Employee, Employee.id == ProjectTeamMember.team_member_id)
        .filter(ProjectTeamMember.project_id == project_id)
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        _serialize_project_team_member(member, employee)
        for member, employee in project_team_members
    ]


@router.put("/team-members/{project_team_member_id}", response_model=ProjectTeamMemberResponse)
def update_project_team_member(
        project_team_member_id: int,
        payload: ProjectTeamMemberUpdate,
        db: Session = Depends(get_db)
):
    db_project_team_member = db.query(ProjectTeamMember).filter(
        ProjectTeamMember.id == project_team_member_id
    ).first()
    if not db_project_team_member:
        raise HTTPException(status_code=404, detail="Project team member not found")

    update_data = payload.dict(exclude_unset=True)

    if "project_id" in update_data:
        project = db.query(Project).filter(Project.id == update_data["project_id"]).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

    if "team_member_id" in update_data:
        team_member = db.query(Employee).filter(Employee.id == update_data["team_member_id"]).first()
        if not team_member:
            raise HTTPException(status_code=404, detail="Team member not found")

    check_project_id = update_data.get("project_id", db_project_team_member.project_id)
    check_team_member_id = update_data.get("team_member_id", db_project_team_member.team_member_id)
    duplicate_member = db.query(ProjectTeamMember).filter(
        ProjectTeamMember.project_id == check_project_id,
        ProjectTeamMember.team_member_id == check_team_member_id,
        ProjectTeamMember.id != project_team_member_id
    ).first()
    if duplicate_member:
        raise HTTPException(status_code=400, detail="Team member already added to project")

    for key, value in update_data.items():
        setattr(db_project_team_member, key, value)

    db.commit()
    db.refresh(db_project_team_member)
    return db_project_team_member


@router.delete("/team-members/{project_team_member_id}", response_model=dict)
def delete_project_team_member(project_team_member_id: int, db: Session = Depends(get_db)):
    db_project_team_member = db.query(ProjectTeamMember).filter(
        ProjectTeamMember.id == project_team_member_id
    ).first()
    if not db_project_team_member:
        raise HTTPException(status_code=404, detail="Project team member not found")

    db.delete(db_project_team_member)
    db.commit()
    return {"message": "Project team member deleted successfully"}


# Read a single project by ID
@router.get("/{project_id}", response_model=ProjectResponse)
def read_project(project_id: int, db: Session = Depends(get_db)):
    db_project = db.query(Project).filter(Project.id == project_id).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    return db_project


# Update a project
@router.put("/{project_id}", response_model=ProjectResponse)
def update_project(project_id: int, project: ProjectUpdate, db: Session = Depends(get_db)):
    db_project = db.query(Project).filter(Project.id == project_id).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")

    for key, value in project.dict(exclude_unset=True).items():
        setattr(db_project, key, value)

    db.commit()
    db.refresh(db_project)
    return db_project


# Delete a project
@router.delete("/{project_id}", response_model=dict)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    db_project = db.query(Project).filter(Project.id == project_id).first()
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Collect task IDs for this project
    task_ids = [t.id for t in db.query(Task.id).filter(Task.project_id == project_id).all()]

    # Collect subtask IDs for those tasks
    subtask_ids = []
    if task_ids:
        subtask_ids = [s.id for s in db.query(SubTask.id).filter(SubTask.task_id.in_(task_ids)).all()]

    # Delete subtask children
    if subtask_ids:
        subtask_comment_ids = [c.id for c in db.query(SubtaskComment.id).filter(SubtaskComment.subtask_id.in_(subtask_ids)).all()]
        if subtask_comment_ids:
            db.query(SubTaskCommentMentions).filter(SubTaskCommentMentions.subtask_comment_id.in_(subtask_comment_ids)).delete(synchronize_session=False)
        db.query(SubtaskComment).filter(SubtaskComment.subtask_id.in_(subtask_ids)).delete(synchronize_session=False)
        db.query(SubtaskAttachment).filter(SubtaskAttachment.subtasks_id.in_(subtask_ids)).delete(synchronize_session=False)
        db.query(SubTask).filter(SubTask.id.in_(subtask_ids)).delete(synchronize_session=False)

    # Delete employee time logs referencing this project
    db.query(EmployeeDailyTimeLog).filter(EmployeeDailyTimeLog.project_id == project_id).delete(synchronize_session=False)

    # Delete task children
    if task_ids:
        task_comment_ids = [c.id for c in db.query(TaskComment.id).filter(TaskComment.task_id.in_(task_ids)).all()]
        if task_comment_ids:
            db.query(TaskCommentMentions).filter(TaskCommentMentions.task_comment_id.in_(task_comment_ids)).delete(synchronize_session=False)
        db.query(TaskComment).filter(TaskComment.task_id.in_(task_ids)).delete(synchronize_session=False)
        db.query(TaskAttachment).filter(TaskAttachment.tasks_id.in_(task_ids)).delete(synchronize_session=False)
        db.query(Task).filter(Task.id.in_(task_ids)).delete(synchronize_session=False)

    # Collect epic IDs for this project
    epic_ids = [e.id for e in db.query(ProjectEpic.id).filter(ProjectEpic.project_id == project_id).all()]

    # Collect story IDs under those epics
    story_ids = []
    if epic_ids:
        story_ids = [s.id for s in db.query(Story.id).filter(Story.epic_id.in_(epic_ids)).all()]

    # Delete story children
    if story_ids:
        story_comment_ids = [c.id for c in db.query(StoryComment.id).filter(StoryComment.story_id.in_(story_ids)).all()]
        if story_comment_ids:
            db.query(StoryCommentMentions).filter(StoryCommentMentions.story_comment_id.in_(story_comment_ids)).delete(synchronize_session=False)
        db.query(StoryComment).filter(StoryComment.story_id.in_(story_ids)).delete(synchronize_session=False)
        db.query(StoryAttachment).filter(StoryAttachment.story_id.in_(story_ids)).delete(synchronize_session=False)
        db.query(Story).filter(Story.id.in_(story_ids)).delete(synchronize_session=False)

    # Delete epic children
    if epic_ids:
        epic_comment_ids = [c.id for c in db.query(EpicComment.id).filter(EpicComment.epics_id.in_(epic_ids)).all()]
        if epic_comment_ids:
            db.query(EpicCommentMentions).filter(EpicCommentMentions.epic_comment_id.in_(epic_comment_ids)).delete(synchronize_session=False)
        db.query(EpicComment).filter(EpicComment.epics_id.in_(epic_ids)).delete(synchronize_session=False)
        db.query(EpicAttachment).filter(EpicAttachment.epic_id.in_(epic_ids)).delete(synchronize_session=False)
        db.query(ProjectEpic).filter(ProjectEpic.id.in_(epic_ids)).delete(synchronize_session=False)

    # Delete direct project relations
    db.query(ProjectTeamMember).filter(ProjectTeamMember.project_id == project_id).delete(synchronize_session=False)
    db.query(ProjectReportingInfo).filter(ProjectReportingInfo.project_id == project_id).delete(synchronize_session=False)
    db.query(ProjectSMTPInfo).filter(ProjectSMTPInfo.project_id == project_id).delete(synchronize_session=False)

    db.delete(db_project)
    db.commit()
    return {"message": "Project deleted successfully"}
