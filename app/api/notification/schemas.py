from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class NotificationCreate(BaseModel):
    notification_to: Optional[str] = None
    title: str
    message: str
    notification_from: Optional[str] = None
    notification_type: Optional[str] = None
    auto_delete_date: Optional[date] = None
    notification_expiry: Optional[date] = None
    status: Optional[str] = None


class NotificationUpdate(BaseModel):
    title: Optional[str] = None
    message: Optional[str] = None
    status: Optional[str] = None
    notification_to: Optional[str] = None
    notification_type: Optional[str] = None
    auto_delete_date: Optional[date] = None
    notification_expiry: Optional[date] = None


class NotificationOut(BaseModel):
    id: str
    notification_to: Optional[str] = None
    title: str
    message: str
    notification_from: Optional[str] = None
    notification_type: Optional[str] = None
    auto_delete_date: Optional[date] = None
    notification_expiry: Optional[date] = None
    status: str
    created_at: datetime
    updated_at: datetime
