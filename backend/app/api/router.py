from fastapi import APIRouter

from app.api.routes import admin, auth, health, posts
from app.core.config import get_settings

settings = get_settings()

router = APIRouter()
router.include_router(health.router, tags=["health"])
router.include_router(auth.router, tags=["auth"])
router.include_router(admin.router, tags=["admin"])
router.include_router(posts.router, tags=["posts"])

versioned_router = APIRouter(prefix=settings.api_v1_prefix)
versioned_router.include_router(health.router, tags=["health"])
versioned_router.include_router(auth.router, tags=["auth"])
versioned_router.include_router(admin.router, tags=["admin"])
versioned_router.include_router(posts.router, tags=["posts"])
