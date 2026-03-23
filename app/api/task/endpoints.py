from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Employee,
    EmployeeDailyTimeLog,
    ProjectEpic,
    Story,
    SubTask,
    SubTaskCommentMentions,
    SubtaskAttachment,
    SubtaskComment,
    Task,
    TaskAttachment,
    TaskComment,
    TaskCommentMentions,
)  # SQLAlchemy model
from app.dependencies import get_db  # Your database dependency
from .schemas import TaskCreate, TaskUpdate, TaskResponse

router = APIRouter()


# Create a new task
@router.post("/", response_model=TaskResponse, status_code=201)
def create_task(task: TaskCreate, db: Session = Depends(get_db)):
    db_task = Task(**task.dict())
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task


# Read all tasks
@router.get("/", response_model=List[TaskResponse])
def read_tasks(
        skip: int = 0,
        limit: int = 10,
        owner_id: Optional[str] = None,
        priority: Optional[str] = None,
        status: Optional[str] = None,
        project_id: Optional[int] = None,
        assigned_to: Optional[str] = None,
        reviewed_by: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        db: Session = Depends(get_db),
):
    # Start with the base query
    query = db.query(Task)

    # Apply filters dynamically
    filters = []
    if owner_id:
        filters.append(Task.owner_id == owner_id)
    if priority:
        filters.append(Task.priority == priority)
    if status:
        filters.append(Task.status == status)
    if project_id:
        filters.append(Task.project_id == project_id)
    if assigned_to:
        filters.append(Task.assigned_to == assigned_to)
    if reviewed_by:
        filters.append(Task.reviewed_by == reviewed_by)
    if start_date:
        filters.append(Task.start_date >= start_date)
    if end_date:
        filters.append(Task.end_date <= end_date)

    # Apply all filters
    if filters:
        query = query.filter(*filters)

    # Apply pagination and return results
    tasks = (
        query.outerjoin(Story, Story.id == Task.story_id)
        .outerjoin(ProjectEpic, ProjectEpic.id == Story.epic_id)
        .outerjoin(Employee, Employee.id == Task.owner_id)
        .with_entities(
            Task,
            Story.name.label("story_name"),
            Story.epic_id.label("epic_id"),
            ProjectEpic.name.label("epic_name"),
            Employee.first_name.label("owner_first_name"),
            Employee.last_name.label("owner_last_name"),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    if not tasks:
        raise HTTPException(status_code=404, detail="Task not found")

    response_data = []
    for task_obj, story_name, epic_id, epic_name, owner_first_name, owner_last_name in tasks:
        task_data = {column.name: getattr(task_obj, column.name) for column in Task.__table__.columns}
        full_name = f"{owner_first_name or ''} {owner_last_name or ''}".strip()
        task_data.update(
            {
                "story_name": story_name,
                "epic_id": epic_id,
                "epic_name": epic_name,
                "owner_name": full_name or None,
            }
        )
        response_data.append(task_data)
    return response_data


# Read a single task by ID
@router.get("/{task_id}", response_model=TaskResponse)
def read_tasks(task_id: str, db: Session = Depends(get_db)):
    db_task = (
        db.query(
            Task,
            Story.name.label("story_name"),
            Story.epic_id.label("epic_id"),
            ProjectEpic.name.label("epic_name"),
            Employee.first_name.label("owner_first_name"),
            Employee.last_name.label("owner_last_name"),
        )
        .outerjoin(Story, Story.id == Task.story_id)
        .outerjoin(ProjectEpic, ProjectEpic.id == Story.epic_id)
        .outerjoin(Employee, Employee.id == Task.owner_id)
        .filter(Task.id == task_id)
        .first()
    )
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    task_obj, story_name, epic_id, epic_name, owner_first_name, owner_last_name = db_task
    task_data = {column.name: getattr(task_obj, column.name) for column in Task.__table__.columns}
    full_name = f"{owner_first_name or ''} {owner_last_name or ''}".strip()
    task_data.update(
        {
            "story_name": story_name,
            "epic_id": epic_id,
            "epic_name": epic_name,
            "owner_name": full_name or None,
        }
    )
    return task_data


# Update a task
@router.put("/{task_id}", response_model=TaskResponse)
def update_task(task_id: str, task: TaskUpdate, db: Session = Depends(get_db)):
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")

    for key, value in task.dict(exclude_unset=True).items():
        setattr(db_task, key, value)

    db.commit()
    db.refresh(db_task)
    return db_task


# Delete a task
@router.delete("/{task_id}", response_model=dict)
def delete_task(task_id: str, db: Session = Depends(get_db)):
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")

    try:
        # Remove task comment mentions and comments
        task_comment_ids = [
            comment_id
            for (comment_id,) in db.query(TaskComment.id).filter(TaskComment.task_id == task_id).all()
        ]
        if task_comment_ids:
            db.query(TaskCommentMentions).filter(
                TaskCommentMentions.task_comment_id.in_(task_comment_ids)
            ).delete(synchronize_session=False)
        db.query(TaskComment).filter(TaskComment.task_id == task_id).delete(synchronize_session=False)

        # Remove direct task attachments
        db.query(TaskAttachment).filter(TaskAttachment.tasks_id == task_id).delete(synchronize_session=False)

        # Resolve and clean subtasks hierarchy
        subtask_ids = [
            subtask_id
            for (subtask_id,) in db.query(SubTask.id).filter(SubTask.task_id == task_id).all()
        ]
        if subtask_ids:
            subtask_comment_ids = [
                comment_id
                for (comment_id,) in db.query(SubtaskComment.id).filter(
                    SubtaskComment.subtask_id.in_(subtask_ids)
                ).all()
            ]
            if subtask_comment_ids:
                db.query(SubTaskCommentMentions).filter(
                    SubTaskCommentMentions.subtask_comment_id.in_(subtask_comment_ids)
                ).delete(synchronize_session=False)

            db.query(SubtaskComment).filter(
                SubtaskComment.subtask_id.in_(subtask_ids)
            ).delete(synchronize_session=False)
            db.query(SubtaskAttachment).filter(
                SubtaskAttachment.subtasks_id.in_(subtask_ids)
            ).delete(synchronize_session=False)

            # Remove timelog linkage to subtasks before deleting subtasks
            db.query(EmployeeDailyTimeLog).filter(
                EmployeeDailyTimeLog.sub_tasks.in_(subtask_ids)
            ).update({EmployeeDailyTimeLog.sub_tasks: None}, synchronize_session=False)

            db.query(SubTask).filter(SubTask.id.in_(subtask_ids)).delete(synchronize_session=False)

        # Remove references to this task before deleting it
        db.query(EmployeeDailyTimeLog).filter(
            EmployeeDailyTimeLog.tasks == task_id
        ).update({EmployeeDailyTimeLog.tasks: None}, synchronize_session=False)
        db.query(Task).filter(Task.prerequisite_tasks == task_id).update(
            {Task.prerequisite_tasks: None},
            synchronize_session=False,
        )

        db.delete(db_task)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Unable to delete task due to linked records.",
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Unable to delete task: {str(e)}")

    return {"message": "Task deleted successfully"}
