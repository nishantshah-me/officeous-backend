from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.models import Employee, Story
from app.dependencies import get_db
from .schemas import StoryCreate, StoryResponse, StoryUpdate

router = APIRouter()


def _serialize_story(
    story: Story,
    owner: Optional[Employee] = None,
) -> dict:
    story_data = {column.name: getattr(story, column.name) for column in Story.__table__.columns}
    owner_name = None
    if owner:
        owner_name = f"{owner.first_name or ''} {owner.last_name or ''}".strip() or None
    story_data["owner_name"] = owner_name
    return story_data


@router.post("/", response_model=StoryResponse, status_code=201)
def create_story(story: StoryCreate, db: Session = Depends(get_db)):
    db_story = Story(**story.dict())
    db.add(db_story)
    db.commit()
    db.refresh(db_story)
    owner = None
    if db_story.owner_id:
        owner = db.query(Employee).filter(Employee.id == db_story.owner_id).first()
    return _serialize_story(db_story, owner)


@router.get("/", response_model=List[StoryResponse])
def read_stories(
    skip: int = 0,
    limit: int = 10,
    owner_id: Optional[str] = None,
    assigned_to: Optional[str] = None,
    reviewed_by: Optional[str] = None,
    epic_id: Optional[str] = None,
    priority: Optional[str] = None,
    status: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
):
    query = db.query(Story)
    filters = []

    if owner_id:
        filters.append(Story.owner_id == owner_id)
    if assigned_to:
        filters.append(Story.assigned_to == assigned_to)
    if reviewed_by:
        filters.append(Story.reviewed_by == reviewed_by)
    if epic_id:
        filters.append(Story.epic_id == epic_id)
    if priority:
        filters.append(Story.priority == priority)
    if status:
        filters.append(Story.status == status)
    if start_date:
        filters.append(Story.start_date >= start_date)
    if end_date:
        filters.append(Story.end_date <= end_date)

    if filters:
        query = query.filter(*filters)

    results = (
        query.outerjoin(Employee, Employee.id == Story.owner_id)
        .with_entities(Story, Employee)
        .offset(skip)
        .limit(limit)
        .all()
    )
    if not results:
        raise HTTPException(status_code=404, detail="Story not found")
    return [_serialize_story(story, owner) for story, owner in results]


@router.get("/{story_id}", response_model=StoryResponse)
def read_story(story_id: str, db: Session = Depends(get_db)):
    result = (
        db.query(Story, Employee)
        .outerjoin(Employee, Employee.id == Story.owner_id)
        .filter(Story.id == story_id)
        .first()
    )
    if not result:
        raise HTTPException(status_code=404, detail="Story not found")
    story, owner = result
    return _serialize_story(story, owner)


@router.put("/{story_id}", response_model=StoryResponse)
def update_story(story_id: str, story: StoryUpdate, db: Session = Depends(get_db)):
    db_story = db.query(Story).filter(Story.id == story_id).first()
    if not db_story:
        raise HTTPException(status_code=404, detail="Story not found")

    for key, value in story.dict(exclude_unset=True).items():
        setattr(db_story, key, value)

    db.commit()
    db.refresh(db_story)
    owner = None
    if db_story.owner_id:
        owner = db.query(Employee).filter(Employee.id == db_story.owner_id).first()
    return _serialize_story(db_story, owner)


@router.delete("/{story_id}", response_model=dict)
def delete_story(story_id: str, db: Session = Depends(get_db)):
    db_story = db.query(Story).filter(Story.id == story_id).first()
    if not db_story:
        raise HTTPException(status_code=404, detail="Story not found")

    db.delete(db_story)
    db.commit()
    return {"message": "Story deleted successfully"}
