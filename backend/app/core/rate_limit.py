"""Env-gated rate limiting, mirroring the ALLOWED_ORIGINS CORS gate in app.main:
disabled by default so dev/compose/test behavior is unchanged, opt-in via
RATE_LIMIT_ENABLED for production.

Uses slowapi's default in-memory storage, which is per-process and not shared
across workers/instances. Acceptable for a single-process deployment; a
multi-worker production deployment would need a shared backend (e.g. Redis)
for accurate cross-worker limits. Left as future work.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

limiter = Limiter(key_func=get_remote_address)


def rate_limit_exempt() -> bool:
    return not get_settings().rate_limit_enabled


def login_rate_limit() -> str:
    return get_settings().rate_limit_login


def write_rate_limit() -> str:
    return get_settings().rate_limit_write
