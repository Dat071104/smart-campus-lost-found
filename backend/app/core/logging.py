import json
import logging
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter

from fastapi import Request, Response

from app.core.config import Settings, get_settings

APP_LOGGER_NAME = "app"
REQUEST_LOGGER_NAME = "app.request"


class PlainTextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, tz=UTC).isoformat()
        parts = [
            timestamp,
            record.levelname,
            record.name,
            record.getMessage(),
        ]
        for field_name in ("method", "path", "status_code", "duration_ms"):
            if hasattr(record, field_name):
                parts.append(f"{field_name}={getattr(record, field_name)}")
        return " ".join(str(part) for part in parts)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field_name in ("method", "path", "status_code", "duration_ms"):
            if hasattr(record, field_name):
                payload[field_name] = getattr(record, field_name)
        return json.dumps(payload, ensure_ascii=True)


def build_log_formatter(settings: Settings) -> logging.Formatter:
    if settings.log_format == "json":
        return JsonFormatter()
    return PlainTextFormatter()


def configure_app_logging(settings: Settings) -> None:
    app_logger = logging.getLogger(APP_LOGGER_NAME)
    app_logger.setLevel(settings.log_level)
    app_logger.propagate = False

    handler = next(
        (
            existing_handler
            for existing_handler in app_logger.handlers
            if getattr(existing_handler, "_campus_lost_found_handler", False)
        ),
        None,
    )
    if handler is None:
        handler = logging.StreamHandler(sys.stdout)
        handler._campus_lost_found_handler = True  # type: ignore[attr-defined]
        app_logger.handlers = [handler]

    handler.setLevel(settings.log_level)
    handler.setFormatter(build_log_formatter(settings))


async def log_request_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    settings = get_settings()
    if not settings.log_requests_enabled:
        return await call_next(request)

    started_at = perf_counter()
    logger = logging.getLogger(REQUEST_LOGGER_NAME)
    path = request.url.path
    method = request.method
    status_code = 500

    try:
        response = await call_next(request)
        status_code = response.status_code
    except Exception:
        duration_ms = round((perf_counter() - started_at) * 1000, 2)
        logger.info(
            "request.completed",
            extra={
                "method": method,
                "path": path,
                "status_code": status_code,
                "duration_ms": duration_ms,
            },
        )
        raise

    duration_ms = round((perf_counter() - started_at) * 1000, 2)
    logger.info(
        "request.completed",
        extra={
            "method": method,
            "path": path,
            "status_code": status_code,
            "duration_ms": duration_ms,
        },
    )
    return response
