from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session

from app.api.employee.endpoints import get_current_user
from app.api.notification.schemas import NotificationOut, NotificationCreate, NotificationUpdate
from app.db.models import Notifications
from app.dependencies import get_db

router = APIRouter()

@router.post("/", response_model=NotificationOut)
def create_notification(notification: NotificationCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_notification = Notifications(**notification.dict())
    db.add(db_notification)
    db.commit()
    db.refresh(db_notification)
    return db_notification


@router.get("/", response_model=List[NotificationOut])
def get_notifications(notification_to: Optional[str] = None, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    query = db.query(Notifications)
    if notification_to:
        query = query.filter(Notifications.notification_to == notification_to)
    notifications = query.all()
    return notifications


@router.get("/{notification_id}", response_model=NotificationOut)
def get_notification(notification_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    notification = db.query(Notifications).filter(Notifications.id == notification_id).first()
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notification


@router.patch("/{notification_id}", response_model=NotificationOut)
def update_notification(notification_id: str, notification: NotificationUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_notification = db.query(Notifications).filter(Notifications.id == notification_id).first()
    if not db_notification:
        raise HTTPException(status_code=404, detail="Notification not found")

    for key, value in notification.dict(exclude_unset=True).items():
        setattr(db_notification, key, value)

    db.commit()
    db.refresh(db_notification)
    return db_notification


@router.delete("/{notification_id}", response_model=dict)
def delete_notification(notification_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    db_notification = db.query(Notifications).filter(Notifications.id == notification_id).first()
    if not db_notification:
        raise HTTPException(status_code=404, detail="Notification not found")

    db.delete(db_notification)
    db.commit()
    return {"message": "Notification deleted successfully"}