from __future__ import annotations

import io
import logging
import time
from typing import Literal, Protocol, TypedDict

from app.services.sanitizer import contains_raw_pii, sanitize_text

logger = logging.getLogger(__name__)

OCRSource = Literal["ocr", "fallback", "disabled"]
OCRReason = Literal[
    "ok",
    "empty",
    "ocr_unavailable",
    "ocr_error",
    "pii_detected",
    "invalid_image",
]


class OCRResult(TypedDict):
    ok: bool
    text: str
    source: OCRSource
    reason: OCRReason
    latency_ms: int | None


class OCRClient(Protocol):
    """Protocol seam so tests can inject fake OCR output without requiring
    system Tesseract for every unit test."""

    def image_to_string(
        self,
        *,
        image_bytes: bytes,
        lang: str = "vie+eng",
    ) -> str:
        """Return raw OCR text from image bytes. Raise on failure."""


class TesseractOCRClient:
    """Real client wrapping pytesseract. Gracefully degrades if Tesseract
    binary or language data is missing."""

    def __init__(self) -> None:
        self._available: bool | None = None
        self._lang_available: bool | None = None

    def _check_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            import pytesseract  # type: ignore[import-untyped]
            _ = pytesseract.get_tesseract_version()
            self._available = True
            return True
        except Exception:
            self._available = False
            return False

    def image_to_string(
        self,
        *,
        image_bytes: bytes,
        lang: str = "vie+eng",
    ) -> str:
        if not self._check_available():
            raise RuntimeError("Tesseract binary not available on this system.")

        import pytesseract  # type: ignore[import-untyped]
        from PIL import Image, ImageOps

        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        return pytesseract.image_to_string(img, lang=lang)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def extract_text_from_image(
    *,
    image_bytes: bytes,
    client: OCRClient | None = None,
) -> OCRResult:
    """OCR gateway: extract text from image bytes, sanitize, check PII.

    Returns an OCRResult with sanitized text on success or a clean empty
    fallback on any failure.  Never returns raw OCR output directly.
    """
    _client = client or TesseractOCRClient()
    started = time.perf_counter()

    # --- 1. Attempt OCR ---
    try:
        raw_text = _client.image_to_string(image_bytes=image_bytes, lang="vie+eng")
    except RuntimeError:
        latency_ms = _elapsed_ms(started)
        logger.info("OCR unavailable (Tesseract binary or language data missing).")
        return _empty(source="fallback", reason="ocr_unavailable", latency_ms=latency_ms)
    except Exception:
        latency_ms = _elapsed_ms(started)
        logger.exception("OCR client raised an unexpected error.", extra={"latency_ms": latency_ms})
        return _empty(source="fallback", reason="ocr_error", latency_ms=latency_ms)

    latency_ms = _elapsed_ms(started)

    # --- 2. Empty output ---
    stripped = (raw_text or "").strip()
    if not stripped:
        return _empty(source="ocr", reason="empty", latency_ms=latency_ms)

    # --- 3. Sanitize ---
    sanitized = sanitize_text(stripped)

    # --- 4. Raw PII check on sanitized output ---
    if contains_raw_pii(sanitized):
        logger.warning(
            "OCR sanitized output still contains raw PII — rejecting.",
            extra={"source": "ocr", "input_len": len(stripped), "latency_ms": latency_ms},
        )
        return _empty(source="fallback", reason="pii_detected", latency_ms=latency_ms)

    # --- 5. Success ---
    logger.info(
        "OCR succeeded with sanitized output.",
        extra={
            "source": "ocr",
            "reason": "ok",
            "input_len": len(stripped),
            "output_len": len(sanitized),
            "latency_ms": latency_ms,
        },
    )
    return {
        "ok": True,
        "text": sanitized or stripped,
        "source": "ocr",
        "reason": "ok",
        "latency_ms": latency_ms,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _empty(
    *,
    source: OCRSource,
    reason: OCRReason,
    latency_ms: int | None,
) -> OCRResult:
    return {"ok": False, "text": "", "source": source, "reason": reason, "latency_ms": latency_ms}


def _elapsed_ms(started: float) -> int:
    return max(0, int(round((time.perf_counter() - started) * 1000)))
