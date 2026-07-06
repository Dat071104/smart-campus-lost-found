from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import router, versioned_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_app_logging, log_request_middleware
from app.core.rate_limit import limiter

settings = get_settings()
configure_app_logging(settings)

app = FastAPI(title=settings.app_name, debug=settings.debug)
app.state.limiter = limiter
register_error_handlers(app)

allowed_origins = settings.allowed_origins_list()
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.middleware("http")(log_request_middleware)
app.include_router(router)
app.include_router(versioned_router)
