from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter()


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
    try:
        probe_database_readiness(db)
    except Exception:
        payload = ReadinessResponse(
            status="degraded",
            service="campus-lost-found-api",
            database="unavailable",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    return ReadinessResponse(
        status="ok",
        service="campus-lost-found-api",
        database="ok",
    )
