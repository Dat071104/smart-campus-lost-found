from fastapi import APIRouter

from app.api.routes import health
from app.core.config import get_settings

settings = get_settings()

router = APIRouter()
router.include_router(health.router, tags=["health"])

versioned_router = APIRouter(prefix=settings.api_v1_prefix)
versioned_router.include_router(health.router, tags=["health"])
