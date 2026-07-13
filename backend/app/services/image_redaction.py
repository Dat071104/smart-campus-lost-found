"""Server-side student-card redaction derivatives.

Manual user-directed rectangles only. No OCR, face detection, or automatic
masking claims. Burns opaque black rectangles with Pillow and re-encodes so
source metadata is not retained on the public derivative.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageDraw

from app.core.errors import ApiException

# Normalized rectangle bounds (fractions of image width/height in [0, 1]).
_MIN_AREA = 1e-6
_MAX_RECTS = 32


@dataclass(frozen=True)
class NormalizedRect:
    x: float
    y: float
    w: float
    h: float


def parse_and_validate_rectangles(raw: object) -> list[NormalizedRect]:
    """Validate client-supplied normalized rectangles. Fail closed."""
    if not isinstance(raw, list) or len(raw) == 0:
        raise ApiException(
            status_code=400,
            error_code="redaction_rectangles_required",
            message_key="images.errors.redaction_rectangles_required",
        )
    if len(raw) > _MAX_RECTS:
        raise ApiException(
            status_code=400,
            error_code="redaction_rectangles_invalid",
            message_key="images.errors.redaction_rectangles_invalid",
            details={"max_rects": _MAX_RECTS, "received": len(raw)},
        )

    rects: list[NormalizedRect] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ApiException(
                status_code=400,
                error_code="redaction_rectangles_invalid",
                message_key="images.errors.redaction_rectangles_invalid",
            )
        try:
            x = float(item["x"])
            y = float(item["y"])
            w = float(item["w"])
            h = float(item["h"])
        except (KeyError, TypeError, ValueError):
            raise ApiException(
                status_code=400,
                error_code="redaction_rectangles_invalid",
                message_key="images.errors.redaction_rectangles_invalid",
            ) from None

        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ApiException(
                status_code=400,
                error_code="redaction_rectangles_invalid",
                message_key="images.errors.redaction_rectangles_invalid",
            )
        if w <= 0.0 or h <= 0.0:
            raise ApiException(
                status_code=400,
                error_code="redaction_rectangles_invalid",
                message_key="images.errors.redaction_rectangles_invalid",
            )
        if x + w > 1.0 + 1e-9 or y + h > 1.0 + 1e-9:
            raise ApiException(
                status_code=400,
                error_code="redaction_rectangles_invalid",
                message_key="images.errors.redaction_rectangles_invalid",
            )
        if (w * h) < _MIN_AREA:
            raise ApiException(
                status_code=400,
                error_code="redaction_rectangles_invalid",
                message_key="images.errors.redaction_rectangles_invalid",
            )
        rects.append(NormalizedRect(x=x, y=y, w=w, h=h))

    return rects


def burn_server_redacted_derivative(
    source_bytes: bytes,
    rectangles: list[NormalizedRect],
) -> tuple[bytes, str]:
    """Burn opaque black rectangles and re-encode as PNG (metadata stripped).

    Returns (png_bytes, content_type).
    """
    if not rectangles:
        raise ApiException(
            status_code=400,
            error_code="redaction_rectangles_required",
            message_key="images.errors.redaction_rectangles_required",
        )

    try:
        with Image.open(io.BytesIO(source_bytes)) as src:
            # Flatten to RGB so black burn is opaque and format-agnostic.
            img = src.convert("RGB")
            width, height = img.size
            if width < 1 or height < 1:
                raise ValueError("empty image")
            draw = ImageDraw.Draw(img)
            for rect in rectangles:
                left = int(rect.x * width)
                top = int(rect.y * height)
                right = int((rect.x + rect.w) * width)
                bottom = int((rect.y + rect.h) * height)
                # Ensure at least a 1px burn when geometry rounds down.
                if right <= left:
                    right = min(width, left + 1)
                if bottom <= top:
                    bottom = min(height, top + 1)
                left = max(0, min(width - 1, left))
                top = max(0, min(height - 1, top))
                right = max(left + 1, min(width, right))
                bottom = max(top + 1, min(height, bottom))
                draw.rectangle([left, top, right - 1, bottom - 1], fill=(0, 0, 0))

            out = io.BytesIO()
            # Re-encode PNG: drops EXIF/ancillary source metadata.
            img.save(out, format="PNG", optimize=True)
            png_bytes = out.getvalue()
    except ApiException:
        raise
    except Exception as exc:
        raise ApiException(
            status_code=400,
            error_code="redaction_derivative_failed",
            message_key="images.errors.redaction_derivative_failed",
        ) from exc

    if not png_bytes:
        raise ApiException(
            status_code=400,
            error_code="redaction_derivative_failed",
            message_key="images.errors.redaction_derivative_failed",
        )
    return png_bytes, "image/png"
