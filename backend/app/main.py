from fastapi import FastAPI

from app.api.router import router, versioned_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers

settings = get_settings()

app = FastAPI(title=settings.app_name, debug=settings.debug)
register_error_handlers(app)
app.include_router(router)
app.include_router(versioned_router)
