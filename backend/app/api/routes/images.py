"""Image upload and retrieval routes – Phase 09.

Endpoints:
  POST /posts/{post_id}/images         – upload image for a post (owner only)
  GET  /images/{image_id}              – retrieve image (scope-gated)
  POST /conversations/{conv_id}/images – upload chat image (participant only)
"""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Form, UploadFile, File, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user, get_current_user_optional
from app.core.errors import ApiException
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.enums import ImageScope, PostCategory, PostStatus
from app.models.image import PostImage
from app.models.match import Match
from app.models.message import Message
from app.models.notification import Notification
from app.models.post import Post
from app.models.user import User
from app.schemas.image import ImageUploadResponse
from app.services.image_redaction import (
    burn_server_redacted_derivative,
    parse_and_validate_rectangles,
)
from app.services.images import (
    generate_storage_key,
    get_upload_path,
    read_and_validate_upload,
    save_image_bytes,
)


router = APIRouter()


def _require_authenticated_user(current_user: User | None) -> User:
    if current_user is None:
        raise ApiException(
            status_code=401,
            error_code="authentication_required",
            message_key="auth.errors.authentication_required",
        )
    return current_user


def _image_to_response(image: PostImage) -> ImageUploadResponse:
    return ImageUploadResponse(
        id=image.id,
        scope=image.scope.value if hasattr(image.scope, "value") else image.scope,
        content_type=image.content_type,
        size_bytes=image.size_bytes,
        created_at=image.created_at,
        url=f"/api/v1/images/{image.id}",
        server_redaction_applied=bool(getattr(image, "server_redaction_applied", False)),
        redaction_rect_count=getattr(image, "redaction_rect_count", None),
    )


def _post_category_value(post: Post) -> str:
    return post.category.value if hasattr(post.category, "value") else str(post.category)


# ---------------------------------------------------------------------------
# POST /posts/{post_id}/images
# ---------------------------------------------------------------------------

@router.post(
    "/posts/{post_id}/images",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["images"],
)
async def upload_post_image(
    post_id: UUID,
    file: UploadFile = File(...),
    scope: str = "private",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImageUploadResponse:
    """Upload an image for a post. Only the post owner may upload.

    scope: 'public' (visible to others on active post) or 'private' (owner only).
    Defaults to 'private' to prevent accidental PII exposure.
    """
    post = db.get(Post, post_id)
    if post is None:
        raise ApiException(
            status_code=404,
            error_code="post_not_found",
            message_key="posts.errors.not_found",
        )

    if post.owner_user_id != current_user.id:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="posts.errors.forbidden",
        )

    # Validate scope
    try:
        image_scope = ImageScope(scope)
    except ValueError:
        raise ApiException(
            status_code=400,
            error_code="invalid_scope",
            message_key="images.errors.invalid_scope",
        )

    # Chat scope is not allowed for post images
    if image_scope == ImageScope.CHAT:
        raise ApiException(
            status_code=400,
            error_code="invalid_scope",
            message_key="images.errors.invalid_scope",
        )

    # Fail-closed privacy: student-card / ID images on the generic upload path
    # are never public-scope. Only the dedicated server-redacted endpoint may
    # create a public derivative with durable provenance.
    if _post_category_value(post) == PostCategory.STUDENT_CARD.value:
        image_scope = ImageScope.PRIVATE

    # Validate file (magic bytes + size)
    file_bytes, detected_mime = await read_and_validate_upload(file)

    # Store file
    storage_key = generate_storage_key(detected_mime)
    save_image_bytes(file_bytes, storage_key)

    # Persist record
    try:
        image = PostImage(
            owner_user_id=current_user.id,
            post_id=post.id,
            storage_key=storage_key,
            original_filename=file.filename[:500] if file.filename else None,
            content_type=detected_mime,
            size_bytes=len(file_bytes),
            scope=image_scope,
            server_redaction_applied=False,
            redaction_rect_count=None,
        )
        db.add(image)
        db.commit()
        db.refresh(image)
        return _image_to_response(image)
    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------------------------
# POST /posts/{post_id}/images/server-redacted
# ---------------------------------------------------------------------------

@router.post(
    "/posts/{post_id}/images/server-redacted",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["images"],
)
async def upload_server_redacted_student_card_image(
    post_id: UUID,
    file: UploadFile = File(...),
    rectangles: str = Form(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImageUploadResponse:
    """Create a server-generated redacted public derivative for student_card.

    Requires the post category to be student_card, at least one valid normalized
    rectangle, and owner auth. Raw source bytes are never stored as public.
    Manual redaction only — no OCR/face detection/auto-masking claims.
    """
    post = db.get(Post, post_id)
    if post is None:
        raise ApiException(
            status_code=404,
            error_code="post_not_found",
            message_key="posts.errors.not_found",
        )

    if post.owner_user_id != current_user.id:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="posts.errors.forbidden",
        )

    if _post_category_value(post) != PostCategory.STUDENT_CARD.value:
        raise ApiException(
            status_code=400,
            error_code="server_redaction_category_required",
            message_key="images.errors.server_redaction_category_required",
        )

    try:
        raw_rects = json.loads(rectangles)
    except json.JSONDecodeError as exc:
        raise ApiException(
            status_code=400,
            error_code="redaction_rectangles_invalid",
            message_key="images.errors.redaction_rectangles_invalid",
        ) from exc

    validated_rects = parse_and_validate_rectangles(raw_rects)

    # Validate source file (magic bytes + size). Source is not stored as public.
    source_bytes, _detected_mime = await read_and_validate_upload(file)

    try:
        derivative_bytes, derivative_mime = burn_server_redacted_derivative(
            source_bytes,
            validated_rects,
        )
    except ApiException:
        raise

    storage_key = generate_storage_key(derivative_mime)
    # save_image_bytes re-strips metadata; derivative is already re-encoded PNG.
    save_image_bytes(derivative_bytes, storage_key)

    try:
        image = PostImage(
            owner_user_id=current_user.id,
            post_id=post.id,
            storage_key=storage_key,
            original_filename=(
                f"server-redacted-{(file.filename or 'card')[:480]}.png"
            ),
            content_type=derivative_mime,
            size_bytes=len(derivative_bytes),
            scope=ImageScope.PUBLIC,
            server_redaction_applied=True,
            redaction_rect_count=len(validated_rects),
        )
        db.add(image)
        db.commit()
        db.refresh(image)
        return _image_to_response(image)
    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------------------------
# GET /images/{image_id}
# ---------------------------------------------------------------------------

@router.get(
    "/images/{image_id}",
    tags=["images"],
)
def retrieve_image(
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    """Retrieve an image. Access is gated by scope:
    - public: any authenticated user (only on active post images)
    - private: owner only
    - chat: conversation participants only
    """
    image = db.get(PostImage, image_id)
    if image is None or image.deleted_at is not None:
        raise ApiException(
            status_code=404,
            error_code="image_not_found",
            message_key="images.errors.not_found",
        )

    scope = image.scope if isinstance(image.scope, ImageScope) else ImageScope(image.scope)

    if scope == ImageScope.PUBLIC:
        # Post must be active for public images
        if image.post_id:
            post = db.get(Post, image.post_id)
            if post is None or post.status != PostStatus.ACTIVE:
                # Only owner can still see it
                authenticated_user = _require_authenticated_user(current_user)
                if image.owner_user_id != authenticated_user.id:
                    raise ApiException(
                        status_code=403,
                        error_code="forbidden",
                        message_key="posts.errors.forbidden",
                    )
        # Public images on active posts: any authenticated user may view

    elif scope == ImageScope.PRIVATE:
        authenticated_user = _require_authenticated_user(current_user)
        if image.owner_user_id != authenticated_user.id:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )

    elif scope == ImageScope.CHAT:
        # Only conversation participants
        if image.conversation_id is None:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )
        conv = db.get(Conversation, image.conversation_id)
        if conv is None:
            raise ApiException(
                status_code=404,
                error_code="conversation_not_found",
                message_key="chat.errors.conversation_not_found",
            )
        match = conv.match
        participant_ids = {match.lost_post.owner_user_id, match.found_post.owner_user_id}
        authenticated_user = _require_authenticated_user(current_user)
        if authenticated_user.id not in participant_ids:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )

    # Serve file
    file_path = get_upload_path(image.storage_key)
    if not file_path.exists():
        raise ApiException(
            status_code=404,
            error_code="image_not_found",
            message_key="images.errors.not_found",
        )

    return Response(
        content=file_path.read_bytes(),
        media_type=image.content_type,
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------------------------------------------------------------------------
# POST /conversations/{conversation_id}/images
# ---------------------------------------------------------------------------

@router.post(
    "/conversations/{conversation_id}/images",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["images"],
)
async def upload_conversation_image(
    conversation_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImageUploadResponse:
    """Upload an image in a conversation (creates an image message).

    Only conversation participants may upload.
    Resolved/closed conversations reject new image uploads.
    """
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise ApiException(
            status_code=404,
            error_code="conversation_not_found",
            message_key="chat.errors.conversation_not_found",
        )

    # Participant check
    match = conv.match
    lost_post = match.lost_post
    found_post = match.found_post
    is_participant = (
        current_user.id == lost_post.owner_user_id
        or current_user.id == found_post.owner_user_id
    )
    if not is_participant:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="posts.errors.forbidden",
        )

    # Resolved/closed conversation rejects new uploads (same as text messages)
    if conv.status != "active":
        raise ApiException(
            status_code=400,
            error_code="conversation_closed",
            message_key="chat.errors.conversation_closed",
        )

    # Validate file (magic bytes + size)
    file_bytes, detected_mime = await read_and_validate_upload(file)

    # Store file
    storage_key = generate_storage_key(detected_mime)
    save_image_bytes(file_bytes, storage_key)

    try:
        # Create image record first (need its ID for the message body reference)
        image = PostImage(
            owner_user_id=current_user.id,
            conversation_id=conv.id,
            storage_key=storage_key,
            original_filename=file.filename[:500] if file.filename else None,
            content_type=detected_mime,
            size_bytes=len(file_bytes),
            scope=ImageScope.CHAT,
            server_redaction_applied=False,
            redaction_rect_count=None,
        )
        db.add(image)
        db.flush()

        # Create image message – body contains image_id reference only (no filename, no path)
        msg = Message(
            conversation_id=conv.id,
            sender_user_id=current_user.id,
            message_type="image",
            body=str(image.id),  # image_id only – safe metadata
        )
        db.add(msg)
        db.flush()

        # Link message back to image
        image.message_id = msg.id

        # Notification for other participant (safe metadata only)
        recipient_id = (
            found_post.owner_user_id
            if current_user.id == lost_post.owner_user_id
            else lost_post.owner_user_id
        )
        notification = Notification(
            recipient_user_id=recipient_id,
            actor_user_id=current_user.id,
            notification_type="new_image_message",
            entity_type="conversation",
            entity_id=conv.id,
            title_key="notifications.new_image_message.title",
            message_key="notifications.new_image_message.message",
            # metadata_json contains only IDs – never filenames, original_filename, or PII
            metadata_json={
                "conversation_id": str(conv.id),
                "image_id": str(image.id),
            },
        )
        db.add(notification)

        db.commit()
        db.refresh(image)
        return _image_to_response(image)

    except Exception:
        db.rollback()
        raise
