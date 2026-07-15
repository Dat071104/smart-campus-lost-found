import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status, Query
from sqlalchemy import or_, and_, false
from sqlalchemy.orm import Session, selectinload

from app.api.deps.auth import get_current_user
from app.core.config import get_settings
from app.core.errors import ApiException
from app.core.rate_limit import limiter, rate_limit_exempt, write_rate_limit
from app.core.security import create_preview_token, hash_preview_state, verify_preview_token
from app.db.session import get_db
from app.models.enums import PostStatus, PostType, PostCategory, ReportStatus
from app.models.post import Post
from app.models.report import Report
from app.models.user import User
from app.models.match_candidate import MatchCandidate
from app.schemas.post import (
    DraftCreateRequest,
    DraftDetailResponse,
    DraftPreviewResponse,
    PublishRequest,
    PublishResponse,
    PostPublicResponse,
    PostPublicPaginationResponse,
    ReportCreateRequest,
    ReportResponse,
)
from app.schemas.matching import MatchCandidateResponse, MatchCandidateRunResponse
from app.services.local_ai_category_gateway import CategorySuggestionRequest, suggest_category_ai
from app.services.sanitizer import build_public_preview, contains_raw_pii, sanitize_text
from app.services.matching import MatchingService


router = APIRouter(prefix="/posts")
logger = logging.getLogger(__name__)


def _validate_draft_payload(payload: DraftCreateRequest) -> None:
    if payload.event_time_start is not None and payload.event_time_end is not None:
        if payload.event_time_end < payload.event_time_start:
            raise ApiException(
                status_code=422,
                error_code="invalid_time_range",
                message_key="posts.errors.invalid_time_range",
            )


def _post_to_draft_detail(post: Post) -> DraftDetailResponse:
    return DraftDetailResponse(
        id=post.id,
        owner_user_id=post.owner_user_id,
        post_type=post.post_type,
        category=post.category,
        title_public=post.title_public,
        description_public=post.description_public,
        description_private=post.description_private,
        raw_form_json_private=post.raw_form_json_private,
        location_text=post.location_text,
        location_normalized=post.location_normalized,
        event_time_start=post.event_time_start,
        event_time_end=post.event_time_end,
        status=post.status.value,
        public_image_ids=post.public_image_ids,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


def _get_request_locale(current_user: User) -> str:
    if hasattr(current_user, "locale") and current_user.locale:
        return current_user.locale.value
    return "vi"


def _resolve_category_for_draft(payload: DraftCreateRequest, current_user: User) -> PostCategory:
    if payload.category != PostCategory.OTHER:
        return payload.category

    settings = get_settings()
    if not settings.use_local_ai or settings.local_ai_mode == "disabled":
        return payload.category

    sanitized_description = sanitize_text(payload.description)
    if not sanitized_description:
        return payload.category

    try:
        result = suggest_category_ai(
            CategorySuggestionRequest(
                sanitized_text=sanitized_description,
                locale=_get_request_locale(current_user),
            ),
            settings=settings,
        )
    except Exception:
        logger.exception("AI category suggestion path failed closed.")
        return payload.category

    if result["ok"] and result["category"] is not None:
        try:
            return PostCategory(result["category"])
        except ValueError:
            logger.warning(
                "AI category suggestion returned an unmappable category.",
                extra={"source": result["source"], "reason": result["reason"]},
            )

    return payload.category


def _build_preview_response(post: Post, locale: str) -> DraftPreviewResponse:
    title_public, description_public, location_public = build_public_preview(
        post_type=post.post_type.value,
        category=post.category.value,
        description_private=post.description_private,
        location_text=post.location_text,
        locale=locale,
    )
    private_content_hash = hash_preview_state(
        post.post_type.value,
        post.category.value,
        post.description_private,
        post.location_text,
        post.event_time_start.isoformat() if post.event_time_start else None,
        post.event_time_end.isoformat() if post.event_time_end else None,
    )
    public_content_hash = hash_preview_state(
        title_public,
        description_public,
        location_public,
    )
    preview_token = create_preview_token(
        post_id=post.id,
        owner_user_id=post.owner_user_id,
        updated_at=post.updated_at,
        private_content_hash=private_content_hash,
        public_content_hash=public_content_hash,
    )
    return DraftPreviewResponse(
        id=post.id,
        post_type=post.post_type,
        category=post.category,
        title_public=title_public,
        description_public=description_public,
        location_public=location_public,
        preview_token=preview_token,
        event_time_start=post.event_time_start,
        event_time_end=post.event_time_end,
        status=post.status.value,
    )


def _ensure_publishable_draft(post: Post | None, current_user: User) -> Post:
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

    if post.status != PostStatus.DRAFT:
        raise ApiException(
            status_code=400,
            error_code="invalid_post_status",
            message_key="posts.errors.invalid_post_status",
        )

    return post


@router.post("/drafts", response_model=DraftDetailResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(write_rate_limit, exempt_when=rate_limit_exempt)
def create_draft(
    request: Request,
    payload: DraftCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DraftDetailResponse:
    _validate_draft_payload(payload)

    # Combine user description and private identifying info into description_private.
    # title_public and description_public stay empty/null until Phase 4 sanitizer.
    description_private_parts: list[str] = []
    if payload.description:
        description_private_parts.append(payload.description)
    if payload.private_identifying_info:
        description_private_parts.append("[PRIVATE INFO] " + payload.private_identifying_info)
    combined_description_private = "\n\n".join(description_private_parts) if description_private_parts else None

    category_to_use = _resolve_category_for_draft(payload, current_user)

    post = Post(
        owner_user_id=current_user.id,
        post_type=payload.post_type,
        category=category_to_use,
        title_public="",
        description_public=None,
        description_private=combined_description_private,
        raw_form_json_private=payload.raw_form_json_private,
        location_text=payload.location_text,
        location_normalized=Post.compute_location_search(payload.location_text),
        event_time_start=payload.event_time_start,
        event_time_end=payload.event_time_end,
        status=PostStatus.DRAFT,
    )

    db.add(post)
    db.commit()
    db.refresh(post)

    return _post_to_draft_detail(post)


@router.get("/drafts/{post_id}", response_model=DraftDetailResponse)
def get_draft(
    post_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DraftDetailResponse:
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

    return _post_to_draft_detail(post)


@router.post("/drafts/{post_id}/preview", response_model=DraftPreviewResponse)
def preview_draft(
    post_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DraftPreviewResponse:
    post = _ensure_publishable_draft(db.get(Post, post_id), current_user)
    return _build_preview_response(post, _get_request_locale(current_user))


@router.post("/drafts/{post_id}/publish", response_model=PublishResponse)
def publish_draft(
    post_id: UUID,
    payload: PublishRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PublishResponse:
    post = _ensure_publishable_draft(db.get(Post, post_id), current_user)

    if not payload.confirm:
        raise ApiException(
            status_code=400,
            error_code="publish_not_confirmed",
            message_key="posts.errors.not_confirmed",
        )

    if not payload.preview_token:
        raise ApiException(
            status_code=400,
            error_code="preview_required",
            message_key="posts.errors.preview_required",
        )

    preview_response = _build_preview_response(post, _get_request_locale(current_user))
    if not verify_preview_token(preview_response.preview_token, payload.preview_token):
        raise ApiException(
            status_code=400,
            error_code="invalid_preview_token",
            message_key="posts.errors.invalid_preview_token",
        )

    # Re-run sanitizer server-side using current draft state, not client input.
    title_public, description_public, location_public = build_public_preview(
        post_type=post.post_type.value,
        category=post.category.value,
        description_private=post.description_private,
        location_text=post.location_text,
        locale=_get_request_locale(current_user),
    )

    # Save to DB and change status to active
    post.title_public = title_public
    post.description_public = description_public
    post.location_normalized = Post.compute_location_search(post.location_text)
    post.status = PostStatus.ACTIVE

    # Generate and store embedding
    try:
        from app.services.embeddings import get_embedding_provider, get_post_embedding_text
        provider = get_embedding_provider()
        emb_text = get_post_embedding_text(post)
        post.embedding = provider.generate_embedding(emb_text)
    except Exception as e:
        logger.error(f"Failed to generate embedding for post {post.id}: {e}")

    db.add(post)
    db.commit()
    db.refresh(post)

    # Build the publish response from the committed active post first.
    # Stage H1 candidate generation is best-effort only and must never alter
    # this successful publish contract or roll back the active post.
    publish_response = PublishResponse(
        id=post.id,
        owner_user_id=post.owner_user_id,
        post_type=post.post_type,
        category=post.category,
        title_public=post.title_public,
        description_public=post.description_public,
        location_public=location_public,
        event_time_start=post.event_time_start,
        event_time_end=post.event_time_end,
        status=post.status.value,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )

    # Stage H1: one automatic candidate scan after successful publish.
    # Reuses MatchingService only; does not create Match / Conversation /
    # Notification / resolution. Failures are logged and ignored.
    try:
        generated_count = MatchingService.run_candidate_generation(db, post)
        logger.info(
            "post_publish_candidate_scan_complete post_id=%s generated_count=%s",
            post.id,
            generated_count,
        )
    except Exception:
        logger.exception(
            "post_publish_candidate_scan_failed post_id=%s",
            post.id,
        )
        try:
            db.rollback()
        except Exception:
            logger.exception(
                "post_publish_candidate_scan_rollback_failed post_id=%s",
                post.id,
            )

    return publish_response


@router.get("", response_model=PostPublicPaginationResponse)
def get_public_posts(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=100),
    post_type: PostType | None = Query(default=None),
    category: PostCategory | None = Query(default=None),
    location: str | None = Query(default=None, max_length=100),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> PostPublicPaginationResponse:
    query = db.query(Post).options(selectinload(Post.images)).filter(Post.status == PostStatus.ACTIVE)

    if post_type is not None:
        query = query.filter(Post.post_type == post_type)
    if category is not None:
        query = query.filter(Post.category == category)
    if keyword is not None:
        keyword_search = f"%{keyword}%"
        query = query.filter(
            or_(
                Post.title_public.ilike(keyword_search),
                Post.description_public.ilike(keyword_search),
            )
        )
    if location is not None:
        # Close the PII oracle: a query that itself contains structured raw PII
        # (phone, student/citizen ID, license, email) must never confirm a hidden
        # value, so it returns no results. Non-PII location terms match normally on
        # the lowercased location. (We match a lowercased column, not the raw one,
        # so casing can't be used to distinguish rows either.)
        if contains_raw_pii(location):
            query = query.filter(false())
        else:
            query = query.filter(Post.location_normalized.ilike(f"%{location.lower()}%"))
    if start_date is not None:
        query = query.filter(Post.event_time_start >= start_date)
    if end_date is not None:
        query = query.filter(Post.event_time_start <= end_date)

    total = query.count()
    query = query.order_by(Post.created_at.desc())
    offset = (page - 1) * size
    items = query.offset(offset).limit(size).all()
    pages = (total + size - 1) // size if total > 0 else 0

    return PostPublicPaginationResponse(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=pages,
    )


@router.get("/my", response_model=list[DraftDetailResponse])
def get_my_posts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DraftDetailResponse]:
    posts = (
        db.query(Post)
        .options(selectinload(Post.images))
        .filter(Post.owner_user_id == current_user.id)
        .order_by(Post.created_at.desc())
        .all()
    )
    return [_post_to_draft_detail(p) for p in posts]


@router.get("/{post_id}", response_model=PostPublicResponse)
def get_public_post(
    post_id: UUID,
    db: Session = Depends(get_db),
) -> PostPublicResponse:
    post = (
        db.query(Post)
        .options(selectinload(Post.images))
        .filter(Post.id == post_id, Post.status == PostStatus.ACTIVE)
        .first()
    )
    if post is None:
        raise ApiException(
            status_code=404,
            error_code="post_not_found",
            message_key="posts.errors.not_found",
        )
    return post


@router.post("/{post_id}/resolve", response_model=PublishResponse)
def resolve_post(
    post_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PublishResponse:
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

    if post.status != PostStatus.ACTIVE:
        raise ApiException(
            status_code=400,
            error_code="invalid_post_status",
            message_key="posts.errors.invalid_post_status",
        )

    post.status = PostStatus.RETURNED
    db.add(post)
    db.commit()
    db.refresh(post)

    _, _, location_public = build_public_preview(
        post_type=post.post_type.value,
        category=post.category.value,
        description_private=post.description_private,
        location_text=post.location_text,
        locale=_get_request_locale(current_user),
    )

    return PublishResponse(
        id=post.id,
        owner_user_id=post.owner_user_id,
        post_type=post.post_type,
        category=post.category,
        title_public=post.title_public,
        description_public=post.description_public,
        location_public=location_public,
        event_time_start=post.event_time_start,
        event_time_end=post.event_time_end,
        status=post.status.value,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


@router.post("/{post_id}/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def report_post(
    post_id: UUID,
    payload: ReportCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReportResponse:
    post = db.get(Post, post_id)
    if post is None or post.status != PostStatus.ACTIVE:
        raise ApiException(
            status_code=404,
            error_code="post_not_found",
            message_key="posts.errors.not_found",
        )

    report = Report(
        reporter_user_id=current_user.id,
        post_id=post.id,
        reason_key=payload.reason_key,
        status=ReportStatus.OPEN,
    )

    db.add(report)
    db.commit()
    db.refresh(report)

    return report


@router.post("/{post_id}/match-candidates/run", response_model=MatchCandidateRunResponse)
def run_match_candidates(
    post_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatchCandidateRunResponse:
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

    if post.status != PostStatus.ACTIVE:
        raise ApiException(
            status_code=400,
            error_code="invalid_post_status",
            message_key="posts.errors.invalid_post_status",
        )

    count = MatchingService.run_candidate_generation(db, post)
    return MatchCandidateRunResponse(count=count, message="Candidate check completed.")


@router.get("/{post_id}/match-candidates", response_model=list[MatchCandidateResponse])
def get_match_candidates(
    post_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MatchCandidateResponse]:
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

    if post.status != PostStatus.ACTIVE:
        return []

    candidates = (
        db.query(MatchCandidate)
        .join(MatchCandidate.candidate_post)
        .filter(
            and_(
                MatchCandidate.source_post_id == post_id,
                MatchCandidate.system_status == "active",
                Post.status == PostStatus.ACTIVE,
            )
        )
        .all()
    )

    # Note: candidates relationship automatically loads the candidate_post.
    # To return correct responses, each match candidate contains candidate_post
    # which is mapped to PostPublicResponse, naturally hiding private fields.
    return candidates
