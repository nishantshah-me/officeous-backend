from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Employee, Project, ProjectEpic
from app.dependencies import get_db
from .schemas import EpicCreate, EpicResponse, EpicUpdate

router = APIRouter()


def _serialize_epic(
    epic: ProjectEpic,
    owner: Optional[Employee] = None,
    project: Optional[Project] = None,
) -> dict:
    epic_data = {column.name: getattr(epic, column.name) for column in ProjectEpic.__table__.columns}
    owner_name = None
    if owner:
        owner_name = f"{owner.first_name or ''} {owner.last_name or ''}".strip() or None
    epic_data["owner_name"] = owner_name
    epic_data["project_name"] = project.name if project else None
    return epic_data


def _get_next_epic_number(db: Session) -> str:
    existing_numbers = (
        db.query(ProjectEpic.epic_number)
        .filter(ProjectEpic.epic_number.like("EP-%"))
        .all()
    )
    max_number = 0

    for epic_number, in existing_numbers:
        if not epic_number or not epic_number.startswith("EP-"):
            continue
        suffix = epic_number[3:]
        if suffix.isdigit():
            max_number = max(max_number, int(suffix))

    next_number = max_number + 1
    return f"EP-{next_number:02d}"


@router.post("/", response_model=EpicResponse, status_code=201)
def create_epic(epic: EpicCreate, db: Session = Depends(get_db)):
    epic_payload = epic.dict(exclude={"epic_number"})

    for _ in range(5):
        db_epic = ProjectEpic(
            **epic_payload,
            epic_number=_get_next_epic_number(db),
        )
        db.add(db_epic)
        try:
            db.commit()
            db.refresh(db_epic)
            owner = None
            project = None
            if db_epic.owner_id:
                owner = db.query(Employee).filter(Employee.id == db_epic.owner_id).first()
            if db_epic.project_id:
                project = db.query(Project).filter(Project.id == db_epic.project_id).first()
            return _serialize_epic(db_epic, owner, project)
        except IntegrityError:
            db.rollback()

    raise HTTPException(status_code=409, detail="Unable to generate a unique epic number")


@router.get("/", response_model=List[EpicResponse])
def read_epics(
    skip: int = 0,
    limit: int = 10,
    owner_id: Optional[str] = None,
    project_id: Optional[int] = None,
    priority: Optional[str] = None,
    status: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
):
    query = db.query(ProjectEpic)
    filters = []

    if owner_id:
        filters.append(ProjectEpic.owner_id == owner_id)
    if project_id is not None:
        filters.append(ProjectEpic.project_id == project_id)
    if priority:
        filters.append(ProjectEpic.priority == priority)
    if status:
        filters.append(ProjectEpic.status == status)
    if start_date:
        filters.append(ProjectEpic.start_date >= start_date)
    if end_date:
        filters.append(ProjectEpic.end_date <= end_date)

    if filters:
        query = query.filter(*filters)

    epics = (
        query.outerjoin(Employee, Employee.id == ProjectEpic.owner_id)
        .outerjoin(Project, Project.id == ProjectEpic.project_id)
        .with_entities(ProjectEpic, Employee, Project)
        .offset(skip)
        .limit(limit)
        .all()
    )
    if not epics:
        raise HTTPException(status_code=404, detail="Epic not found")
    return [_serialize_epic(epic, owner, project) for epic, owner, project in epics]


@router.get("/{epic_id}", response_model=EpicResponse)
def read_epic(epic_id: str, db: Session = Depends(get_db)):
    db_epic = (
        db.query(ProjectEpic, Employee, Project)
        .outerjoin(Employee, Employee.id == ProjectEpic.owner_id)
        .outerjoin(Project, Project.id == ProjectEpic.project_id)
        .filter(ProjectEpic.id == epic_id)
        .first()
    )
    if not db_epic:
        raise HTTPException(status_code=404, detail="Epic not found")
    epic, owner, project = db_epic
    return _serialize_epic(epic, owner, project)


@router.put("/{epic_id}", response_model=EpicResponse)
def update_epic(epic_id: str, epic: EpicUpdate, db: Session = Depends(get_db)):
    db_epic = db.query(ProjectEpic).filter(ProjectEpic.id == epic_id).first()
    if not db_epic:
        raise HTTPException(status_code=404, detail="Epic not found")

    for key, value in epic.dict(exclude_unset=True).items():
        setattr(db_epic, key, value)

    db.commit()
    db.refresh(db_epic)
    owner = None
    project = None
    if db_epic.owner_id:
        owner = db.query(Employee).filter(Employee.id == db_epic.owner_id).first()
    if db_epic.project_id:
        project = db.query(Project).filter(Project.id == db_epic.project_id).first()
    return _serialize_epic(db_epic, owner, project)


@router.delete("/{epic_id}", response_model=dict)
def delete_epic(epic_id: str, db: Session = Depends(get_db)):
    db_epic = db.query(ProjectEpic).filter(ProjectEpic.id == epic_id).first()
    if not db_epic:
        raise HTTPException(status_code=404, detail="Epic not found")

    db.delete(db_epic)
    db.commit()
    return {"message": "Epic deleted successfully"}
