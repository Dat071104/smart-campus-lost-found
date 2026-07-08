import logging

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.health import HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)
router = APIRouter()


def _probe_redis() -> str:
    """Attempt a Redis ping. Returns 'ok', 'unavailable', or 'not_configured'."""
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
        logger.warning("Readiness probe: Redis ping failed.")
        return "unavailable"


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    return HealthResponse(status="ok", service="campus-lost-found-api")


def probe_database_readiness(db: Session) -> None:
    db.execute(text("SELECT 1"))


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def get_readiness(db: Session = Depends(get_db)) -> ReadinessResponse | JSONResponse:
    db_status = "ok"
    try:
        probe_database_readiness(db)
    except Exception:
        db_status = "unavailable"

    redis_status = _probe_redis()
    settings = get_settings()
    overall = "ok"
    if db_status == "unavailable":
        overall = "degraded"
    # If Redis is configured but unavailable, mark degraded for hosted-AI paths
    if settings.ai_store_backend == "redis" and redis_status == "unavailable":
        overall = "degraded"

    if overall == "degraded":
        payload = ReadinessResponse(
            status="degraded",
            service="campus-lost-found-api",
            database=db_status,
            store_backend=settings.ai_store_backend,
            redis=redis_status,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    return ReadinessResponse(
        status="ok",
        service="campus-lost-found-api",
        database="ok",
        store_backend=settings.ai_store_backend,
        redis=redis_status,
    )
