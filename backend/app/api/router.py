from fastapi import APIRouter

from app.api.routes import (
    access_codes,
    admin,
    auth,
    capabilities,
    conversations,
    health,
    images,
    match_candidates,
    matches,
    notifications,
    posts,
    text_ai,
    vision,
)
from app.core.config import get_settings

settings = get_settings()

router = APIRouter()
router.include_router(health.router, tags=["health"])
router.include_router(capabilities.router, tags=["capabilities"])
router.include_router(auth.router, tags=["auth"])
router.include_router(admin.router, tags=["admin"])
router.include_router(access_codes.router, tags=["access_codes"])
router.include_router(posts.router, tags=["posts"])
router.include_router(match_candidates.router, tags=["match_candidates"])
router.include_router(conversations.router, tags=["conversations"])
router.include_router(notifications.router, tags=["notifications"])
router.include_router(matches.router, tags=["matches"])
router.include_router(images.router, tags=["images"])
router.include_router(vision.router, tags=["vision"])
router.include_router(text_ai.router, tags=["text_ai"])

versioned_router = APIRouter(prefix=settings.api_v1_prefix)
versioned_router.include_router(health.router, tags=["health"])
versioned_router.include_router(capabilities.router, tags=["capabilities"])
versioned_router.include_router(auth.router, tags=["auth"])
versioned_router.include_router(admin.router, tags=["admin"])
versioned_router.include_router(access_codes.router, tags=["access_codes"])
versioned_router.include_router(posts.router, tags=["posts"])
versioned_router.include_router(match_candidates.router, tags=["match_candidates"])
versioned_router.include_router(conversations.router, tags=["conversations"])
versioned_router.include_router(notifications.router, tags=["notifications"])
versioned_router.include_router(matches.router, tags=["matches"])
versioned_router.include_router(images.router, tags=["images"])
versioned_router.include_router(vision.router, tags=["vision"])
versioned_router.include_router(text_ai.router, tags=["text_ai"])
