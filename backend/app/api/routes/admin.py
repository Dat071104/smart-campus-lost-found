import logging
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps.auth import require_admin
from app.core.config import get_settings
from app.core.errors import ApiException
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.enums import PostStatus, ReportStatus
from app.models.post import Post
from app.models.report import Report
from app.models.user import User
from app.schemas.admin import (
    AdminReportActionResponse,
    AdminReportPostSummary,
    AdminReportQueueItem,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin")


def _build_post_summary(post: Post) -> AdminReportPostSummary:
    return AdminReportPostSummary(
        id=post.id,
        owner_user_id=post.owner_user_id,
        post_type=post.post_type,
        category=post.category,
        title_public=post.title_public,
        description_public=post.description_public,
        location_public=post.location_public,
        event_time_start=post.event_time_start,
        event_time_end=post.event_time_end,
        status=post.status.value,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


def _build_report_item(report: Report) -> AdminReportQueueItem:
    post = report.post
    if post is None:
        raise ApiException(
            status_code=404,
            error_code="post_not_found",
            message_key="posts.errors.not_found",
        )

    return AdminReportQueueItem(
        id=report.id,
        reporter_user_id=report.reporter_user_id,
        post_id=report.post_id,
        reason_key=report.reason_key,
        status=report.status,
        created_at=report.created_at,
        updated_at=report.updated_at,
        can_hide=report.status == ReportStatus.OPEN and post.status == PostStatus.ACTIVE,
        can_restore=report.status == ReportStatus.ACTIONED and post.status == PostStatus.HIDDEN,
        can_dismiss=report.status == ReportStatus.OPEN,
        post=_build_post_summary(post),
    )


def _get_report_for_admin(db: Session, report_id: UUID) -> Report:
    report = (
        db.query(Report)
        .options(joinedload(Report.post))
        .filter(Report.id == report_id)
        .first()
    )
    if report is None:
        raise ApiException(
            status_code=404,
            error_code="report_not_found",
            message_key="admin.errors.report_not_found",
        )
    if report.post is None:
        raise ApiException(
            status_code=404,
            error_code="post_not_found",
            message_key="posts.errors.not_found",
        )
    return report


def _write_admin_audit_log(
    db: Session,
    *,
    admin_user: User,
    report: Report,
    action: str,
    previous_post_status: PostStatus,
    new_post_status: PostStatus,
    previous_report_status: ReportStatus,
    new_report_status: ReportStatus,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=admin_user.id,
            action=action,
            entity_type="report",
            entity_id=report.id,
            metadata_json={
                "post_id": str(report.post_id),
                "previous_post_status": previous_post_status.value,
                "new_post_status": new_post_status.value,
                "previous_report_status": previous_report_status.value,
                "new_report_status": new_report_status.value,
            },
        )
    )


@router.get("/health")
def admin_health(_: User = Depends(require_admin)) -> dict[str, str]:
    return {
        "status": "ok",
        "scope": "admin",
    }


def _probe_redis_for_admin() -> str:
    """Returns 'ok', 'unavailable', or 'not_configured' based on current config."""
    settings = get_settings()
    if settings.ai_store_backend != "redis":
        return "not_configured"
    try:
        import redis as redis_lib  # noqa: PLC0415

        client = redis_lib.Redis.from_url(
            settings.redis_url,
            socket_timeout=settings.redis_socket_timeout,
        )
        client.ping()
        client.close()
        return "ok"
    except Exception:
        logger.warning("Admin governance probe: Redis ping failed.")
        return "unavailable"


@router.get("/governance-status")
def admin_governance_status(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    """Report current AI governance store configuration and health.

    Returns the active store backend, Redis connectivity status,
    and a summary of today's global budget usage. Requires admin auth.
    """
    settings = get_settings()
    redis_status = _probe_redis_for_admin()
    budget_today_count = 0
    budget_today_cost = 0.0

    if settings.ai_store_backend == "redis" and redis_status == "ok":
        from app.services.redis_usage_store import (  # noqa: PLC0415
            get_global_budget_snapshot,
        )

        snapshot = get_global_budget_snapshot()
        if snapshot is not None:
            budget_today_count, budget_today_cost = snapshot
    else:
        from datetime import UTC, datetime  # noqa: PLC0415

        from app.models.usage_record import GlobalUsage  # noqa: PLC0415

        today = datetime.now(UTC).strftime("%Y-%m-%d")
        global_row = (
            db.query(GlobalUsage)
            .filter(GlobalUsage.date == today)
            .first()
        )
        budget_today_count = global_row.call_count if global_row else 0
        budget_today_cost = round(global_row.estimated_cost, 6) if global_row else 0.0

    return {
        "store_backend": settings.ai_store_backend,
        "quota_enabled": settings.ai_quota_enabled,
        "redis": redis_status,
        "budget_daily_ceiling": settings.ai_budget_daily_ceiling,
        "budget_today_count": budget_today_count,
        "budget_today_cost": budget_today_cost,
    }


@router.get("/reports", response_model=list[AdminReportQueueItem])
def list_reports(
    report_status: ReportStatus = Query(default=ReportStatus.OPEN, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[AdminReportQueueItem]:
    reports = (
        db.query(Report)
        .options(joinedload(Report.post))
        .filter(Report.status == report_status)
        .order_by(Report.created_at.desc())
        .all()
    )
    return [_build_report_item(report) for report in reports]


@router.post("/reports/{report_id}/hide", response_model=AdminReportActionResponse)
def hide_reported_post(
    report_id: UUID,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_admin),
) -> AdminReportActionResponse:
    report = _get_report_for_admin(db, report_id)
    post = report.post
    assert post is not None

    if report.status != ReportStatus.OPEN:
        raise ApiException(
            status_code=400,
            error_code="invalid_report_status",
            message_key="admin.errors.invalid_report_status",
        )
    if post.status != PostStatus.ACTIVE:
        raise ApiException(
            status_code=400,
            error_code="invalid_post_status",
            message_key="posts.errors.invalid_post_status",
        )

    previous_post_status = post.status
    previous_report_status = report.status
    post.status = PostStatus.HIDDEN
    report.status = ReportStatus.ACTIONED
    _write_admin_audit_log(
        db,
        admin_user=admin_user,
        report=report,
        action="admin_hide_post",
        previous_post_status=previous_post_status,
        new_post_status=post.status,
        previous_report_status=previous_report_status,
        new_report_status=report.status,
    )
    db.add(post)
    db.add(report)
    db.commit()
    db.refresh(report)

    return AdminReportActionResponse(action="hide", report=_build_report_item(report))


@router.post("/reports/{report_id}/restore", response_model=AdminReportActionResponse)
def restore_hidden_post(
    report_id: UUID,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_admin),
) -> AdminReportActionResponse:
    report = _get_report_for_admin(db, report_id)
    post = report.post
    assert post is not None

    if report.status != ReportStatus.ACTIONED:
        raise ApiException(
            status_code=400,
            error_code="invalid_report_status",
            message_key="admin.errors.invalid_report_status",
        )
    if post.status != PostStatus.HIDDEN:
        raise ApiException(
            status_code=400,
            error_code="invalid_post_status",
            message_key="posts.errors.invalid_post_status",
        )

    previous_post_status = post.status
    previous_report_status = report.status
    post.status = PostStatus.ACTIVE
    report.status = ReportStatus.REVIEWED
    _write_admin_audit_log(
        db,
        admin_user=admin_user,
        report=report,
        action="admin_restore_post",
        previous_post_status=previous_post_status,
        new_post_status=post.status,
        previous_report_status=previous_report_status,
        new_report_status=report.status,
    )
    db.add(post)
    db.add(report)
    db.commit()
    db.refresh(report)

    return AdminReportActionResponse(action="restore", report=_build_report_item(report))


@router.post("/reports/{report_id}/dismiss", response_model=AdminReportActionResponse)
def dismiss_report(
    report_id: UUID,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_admin),
) -> AdminReportActionResponse:
    report = _get_report_for_admin(db, report_id)
    post = report.post
    assert post is not None

    if report.status != ReportStatus.OPEN:
        raise ApiException(
            status_code=400,
            error_code="invalid_report_status",
            message_key="admin.errors.invalid_report_status",
        )

    previous_post_status = post.status
    previous_report_status = report.status
    report.status = ReportStatus.DISMISSED
    _write_admin_audit_log(
        db,
        admin_user=admin_user,
        report=report,
        action="admin_dismiss_report",
        previous_post_status=previous_post_status,
        new_post_status=post.status,
        previous_report_status=previous_report_status,
        new_report_status=report.status,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return AdminReportActionResponse(action="dismiss", report=_build_report_item(report))
