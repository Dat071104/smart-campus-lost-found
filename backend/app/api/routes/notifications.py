from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.errors import ApiException
from app.db.session import get_db
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationResponse, NotificationUnreadCountResponse

router = APIRouter(prefix="/notifications")


@router.get("", response_model=list[NotificationResponse])
def get_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[NotificationResponse]:
    notifications = (
        db.query(Notification)
        .filter(Notification.recipient_user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return notifications


@router.get("/unread-count", response_model=NotificationUnreadCountResponse)
def get_unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NotificationUnreadCountResponse:
    count = (
        db.query(Notification)
        .filter(
            and_(
                Notification.recipient_user_id == current_user.id,
                Notification.read_at.is_(None),
            )
        )
        .count()
    )
    return NotificationUnreadCountResponse(unread_count=count)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_as_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NotificationResponse:
    notification = db.get(Notification, notification_id)
    if not notification:
        raise ApiException(
            status_code=404,
            error_code="notification_not_found",
            message_key="notifications.errors.not_found",
        )

    if notification.recipient_user_id != current_user.id:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="posts.errors.forbidden",
        )

    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.add(notification)
        db.commit()
        db.refresh(notification)

    return notification
