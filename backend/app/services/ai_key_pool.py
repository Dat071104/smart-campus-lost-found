"""Bounded, fail-closed API-key selection for hosted AI providers.

The pool is intentionally process-local: a failed slot is cooled down for a
short time, then retried after a restart or expiry. Keys are never logged,
hashed, or returned to callers. This module does not perform network I/O.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx


logger = logging.getLogger(__name__)

_POOL_PREFIXES = {
    "deepseek": "deepseek_api_key",
    "gemini": "gemini_api_key",
    "glm": "zai_api_key",
}
_COOLDOWN_UNTIL: dict[tuple[str, int], float] = {}


@dataclass(frozen=True)
class ProviderKeySlot:
    provider: str
    slot: int
    api_key: str


def configured_key_slots(settings: Any, provider: str) -> list[ProviderKeySlot]:
    """Return configured pool slots, or the legacy key as slot 0.

    Explicit numbered slots win over a legacy singular variable so an operator
    can rotate a pool without keeping a duplicate active key in the environment.
    """
    prefix = _POOL_PREFIXES.get(provider)
    if prefix is None:
        return []

    slots = [
        ProviderKeySlot(provider=provider, slot=index, api_key=value)
        for index in range(1, 4)
        if isinstance((value := getattr(settings, f"{prefix}_slot_{index}", None)), str)
        and value.strip()
    ]
    if slots:
        return slots

    legacy = getattr(settings, prefix, None)
    if isinstance(legacy, str) and legacy.strip():
        return [ProviderKeySlot(provider=provider, slot=0, api_key=legacy.strip())]
    return []


def _ordered_slots(settings: Any, provider: str) -> list[ProviderKeySlot]:
    slots = configured_key_slots(settings, provider)
    if not slots:
        return []

    now = time.monotonic()
    ready = [slot for slot in slots if _COOLDOWN_UNTIL.get((provider, slot.slot), 0.0) <= now]
    if ready:
        return ready
    # All keys are in cooldown. Make one bounded best effort with the key that
    # becomes usable first; refusing all assistance is worse than one retry.
    return [min(slots, key=lambda slot: _COOLDOWN_UNTIL.get((provider, slot.slot), 0.0))]


def _is_immediate_rotation_error(error: Exception) -> bool:
    if not isinstance(error, httpx.HTTPStatusError):
        return False
    status_code = error.response.status_code
    return status_code in {401, 403, 429}


def _is_cooldown_error(error: Exception) -> bool:
    if isinstance(error, (TimeoutError, httpx.TimeoutException)):
        return True
    return isinstance(error, httpx.HTTPStatusError) and error.response.status_code >= 500


def _cool_down(settings: Any, slot: ProviderKeySlot, error: Exception) -> None:
    seconds = max(0.0, float(getattr(settings, "ai_key_cooldown_seconds", 65.0)))
    _COOLDOWN_UNTIL[(slot.provider, slot.slot)] = time.monotonic() + seconds
    reason = "timeout" if isinstance(error, (TimeoutError, httpx.TimeoutException)) else "http_status"
    logger.warning(
        "Hosted AI key slot entered cooldown.",
        extra={"ai_provider": slot.provider, "key_slot": slot.slot, "reason": reason},
    )


def run_with_provider_key_pool(
    *,
    settings: Any,
    provider: str,
    invoke: Callable[[str | None], str],
) -> str:
    """Call one provider with bounded slot rotation.

    Only auth/quota errors rotate immediately across that provider's pool.
    Timeout and 5xx errors cool the slot then bubble to the next *provider*;
    this preserves a responsive user-facing latency budget.
    """
    slots = _ordered_slots(settings, provider)
    if not slots:
        return invoke(None)

    last_error: Exception | None = None
    for slot in slots:
        try:
            return invoke(slot.api_key)
        except Exception as error:
            if _is_immediate_rotation_error(error):
                _cool_down(settings, slot, error)
                last_error = error
                continue
            if _is_cooldown_error(error):
                _cool_down(settings, slot, error)
            raise

    assert last_error is not None
    raise last_error


def reset_key_pool_cooldowns() -> None:
    """Test-only seam; production code deliberately has no reset endpoint."""
    _COOLDOWN_UNTIL.clear()
