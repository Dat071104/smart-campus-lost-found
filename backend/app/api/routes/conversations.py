from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.errors import ApiException
from app.core.rate_limit import limiter, rate_limit_exempt, write_rate_limit
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.match import Match
from app.models.message import Message
from app.models.post import Post
from app.models.user import User
from app.schemas.chat import (
    ConversationDetailResponse,
    ConversationShortResponse,
    MessageResponse,
    SendMessageRequest,
)
from app.services.matches import MatchService

router = APIRouter(prefix="/conversations")


@router.get("", response_model=list[ConversationShortResponse])
def get_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ConversationShortResponse]:
    # Find active/cancelled matches where user owns either lost or found post
    user_posts_select = select(Post.id).filter(Post.owner_user_id == current_user.id)

    conversations = (
        db.query(Conversation)
        .join(Match, Conversation.match_id == Match.id)
        .filter(
            or_(
                Match.lost_post_id.in_(user_posts_select),
                Match.found_post_id.in_(user_posts_select),
            )
        )

        .order_by(Conversation.updated_at.desc())
        .all()
    )

    # Attach last message dynamically
    for conv in conversations:
        last_msg = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc())
            .first()
        )
        conv.last_message = last_msg

    # We also need to map lost_post and found_post for the schema.
    # The models are match.lost_post and match.found_post, which are loaded.
    for conv in conversations:
        conv.lost_post = conv.match.lost_post
        conv.found_post = conv.match.found_post

    return conversations


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationDetailResponse:
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise ApiException(
            status_code=404,
            error_code="conversation_not_found",
            message_key="chat.errors.conversation_not_found",
        )

    match = conv.match
    if current_user.id not in [match.lost_post.owner_user_id, match.found_post.owner_user_id]:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="posts.errors.forbidden",
        )

    # Order messages ascending
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    conv.messages = messages
    conv.lost_post = match.lost_post
    conv.found_post = match.found_post

    return conv


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
def get_conversation_messages(
    conversation_id: UUID,
    after: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MessageResponse]:
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise ApiException(
            status_code=404,
            error_code="conversation_not_found",
            message_key="chat.errors.conversation_not_found",
        )

    match = conv.match
    if current_user.id not in [match.lost_post.owner_user_id, match.found_post.owner_user_id]:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="posts.errors.forbidden",
        )

    query = db.query(Message).filter(Message.conversation_id == conversation_id)
    if after is not None:
        query = query.filter(Message.created_at > after)

    messages = query.order_by(Message.created_at.asc()).all()
    return messages


@router.post("/{conversation_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(write_rate_limit, exempt_when=rate_limit_exempt)
def send_message(
    request: Request,
    conversation_id: UUID,
    payload: SendMessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    return MatchService.send_text_message(db, conversation_id, current_user, payload.body)


@router.post("", status_code=status.HTTP_404_NOT_FOUND, include_in_schema=False)
def dummy_post_conversations() -> None:
    raise ApiException(
        status_code=404,
        error_code="not_found",
        message_key="auth.errors.request_failed",
    )
