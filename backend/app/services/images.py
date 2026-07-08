"""Image upload service – Phase 09 + M3.5 EXIF strip.

Responsibilities:
- Validate MIME type using magic bytes (no new dependencies).
- Validate file size ≤ configured limit.
- Generate a randomised server-controlled storage key (UUID + safe extension).
- Persist the file under the upload directory.
- Strip EXIF/metadata from persisted images (M3.5 privacy hardening).
- Never expose raw filesystem paths in API responses.
- Prevent path traversal: storage key is always server-generated.
"""

from __future__ import annotations

import io
import os
import uuid
from pathlib import Path

from fastapi import UploadFile
from PIL import Image

from app.core.config import get_settings
from app.core.errors import ApiException

settings = get_settings()

# Supported MIME types with their corresponding magic byte signatures.
# Validation is done on the first bytes of the file, not the client-supplied
# Content-Type header.
_ALLOWED_TYPES: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": None,  # Handled separately (RIFF...WEBP)
}

_EXTENSION_MAP: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

# How many bytes to read for magic byte detection
_MAGIC_READ_BYTES = 16


def _detect_mime_from_header(data: bytes) -> str | None:
    """Detect MIME type from magic bytes. Returns None if unrecognised."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    # WEBP: starts with RIFF (4 bytes) + 4-byte size + WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _get_upload_dir() -> Path:
    """Return absolute path to upload directory, creating it if needed."""
    base = Path(settings.upload_dir)
    if not base.is_absolute():
        # Resolve relative to the backend working directory
        base = Path.cwd() / base
    base.mkdir(parents=True, exist_ok=True)
    return base


def validate_image_header(header_bytes: bytes) -> str:
    """Validate magic bytes and return detected MIME type.

    Raises ApiException(415) for unsupported types.
    """
    detected = _detect_mime_from_header(header_bytes)
    if detected is None:
        raise ApiException(
            status_code=415,
            error_code="unsupported_image_type",
            message_key="images.errors.unsupported_type",
        )
    return detected


def generate_storage_key(content_type: str) -> str:
    """Return a randomised filename: uuid4 + safe extension.

    The result is used as a filename inside the upload directory.
    No user-supplied data is ever included.
    """
    ext = _EXTENSION_MAP.get(content_type, ".bin")
    return f"{uuid.uuid4().hex}{ext}"


def get_upload_path(storage_key: str) -> Path:
    """Resolve storage_key to an absolute path, preventing path traversal."""
    upload_dir = _get_upload_dir()
    # storage_key must only contain safe characters (hex + extension)
    safe_name = Path(storage_key).name  # strip any directory parts
    resolved = (upload_dir / safe_name).resolve()
    # Ensure the resolved path is still inside upload_dir
    if not str(resolved).startswith(str(upload_dir.resolve())):
        raise ApiException(
            status_code=400,
            error_code="invalid_storage_key",
            message_key="images.errors.invalid_storage_key",
        )
    return resolved


async def read_and_validate_upload(file: UploadFile) -> tuple[bytes, str]:
    """Read the full upload, validate magic bytes and size.

    Returns (file_bytes, detected_content_type).
    Raises ApiException on validation failure.
    """
    max_size = settings.max_image_size_bytes

    # Read header bytes first for magic detection
    header = await file.read(_MAGIC_READ_BYTES)
    detected_mime = validate_image_header(header)

    # Read the rest of the file
    rest = await file.read()
    file_bytes = header + rest

    if len(file_bytes) > max_size:
        raise ApiException(
            status_code=413,
            error_code="image_too_large",
            message_key="images.errors.too_large",
            details={"max_bytes": max_size, "received_bytes": len(file_bytes)},
        )

    return file_bytes, detected_mime


def _strip_exif(image_bytes: bytes) -> bytes:
    """Strip all EXIF/metadata from image bytes using Pillow.

    Handles JPEG, PNG, and WebP.  For PNG (which has no EXIF per se),
    the image is re-encoded to strip ancillary chunks (tEXt, zTXt, etc.).
    Falls back to original bytes on any processing error so uploads are
    never blocked by a metadata-strip failure.
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        # Re-save without EXIF to a fresh buffer.  For JPEG we explicitly
        # pass exif=b"" to drop the EXIF segment.  For PNG/WebP the
        # default save already discards most metadata.
        buf = io.BytesIO()
        fmt = img.format or "JPEG"
        save_kwargs: dict = {"format": fmt}
        if fmt.upper() == "JPEG":
            save_kwargs["exif"] = b""
        # Preserve colour space for WebP by defaulting to lossless when
        # the source has transparency.
        if fmt.upper() == "WEBP":
            save_kwargs["lossless"] = True
        img.save(buf, **save_kwargs)
        stripped = buf.getvalue()
        # Safety: never return an empty buffer; fall back to original.
        return stripped if stripped else image_bytes
    except Exception:
        # Best-effort: if Pillow fails (corrupt image, format issue),
        # save the original bytes rather than blocking the upload.
        return image_bytes


def save_image_bytes(file_bytes: bytes, storage_key: str) -> None:
    """Write image bytes to the upload directory under storage_key.

    EXIF/metadata is stripped before writing to disk (M3.5 privacy).
    """
    path = get_upload_path(storage_key)
    stripped = _strip_exif(file_bytes)
    path.write_bytes(stripped)


def delete_image_file(storage_key: str) -> None:
    """Remove the stored file if it exists (best-effort)."""
    try:
        path = get_upload_path(storage_key)
        if path.exists():
            path.unlink()
    except Exception:
        pass  # Soft failure – DB record may still be soft-deleted
