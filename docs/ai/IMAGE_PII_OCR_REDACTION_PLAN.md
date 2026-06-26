# Image PII OCR & Redaction Plan

## Phase Designation

**Phase 12B** (if inserted before Phase 12 admin/expiry) or **Phase 13**
(after Phase 12). The exact phase number depends on whether the mentor
requires image redaction for the final demo. If required earlier, this
becomes Phase 12B.

## Objective

Close the image-format PII gap: images of student cards, CCCD, wallets,
license plates, or documents contain sensitive information in pixels that
the current text-only sanitizer cannot reach.

## Scope

- Privacy warning on image upload for sensitive categories.
- Optional OCR-based text detection and auto-fill suggestion.
- User-previewed, user-confirmed redaction for public derivative generation.
- EXIF/metadata stripping (preserve existing Phase 9 behavior).
- Strict access control: original private, redacted derivative public.

## Out of Scope

- No automatic identity verification from OCR.
- No automatic publication of OCR-extracted text.
- No cloud OCR API dependency.
- No facial recognition or biometric data extraction.
- No automatic image classification model.
- No production claim that OCR or redaction is perfect.
- No modification to existing text sanitizer (Phase 4/11A).

## Implementation Phases

### Phase A — Warning UX

**Effort**: Low (frontend-only)

1. Detect image upload for categories `student_card`, `wallet`,
   `vehicle_related`, or any category where image resembles a document.
2. Show privacy warning modal.
3. Let user choose: private-only / create redacted copy / remove.
4. Store `is_redacted` flag on post image record.

### Phase B — Manual Redaction

**Effort**: Medium (backend + frontend)

1. User draws rectangles over sensitive regions on a preview canvas.
2. Backend applies opaque black rectangles to the image.
3. Redacted derivative is saved as a separate file.
4. Original remains private. Derivative is published if user confirms.

### Phase C — OCR Assist (Optional Enhancement)

**Effort**: High (backend dependency + UX)

1. Integrate Tesseract OCR or PaddleOCR (local, no cloud dependency).
2. Run OCR on original image; detect text regions.
3. Present detected regions to user for review.
4. User can accept/reject each region before redaction.
5. If redaction is applied, OCR-extracted text is discarded.
6. Never store OCR output in the database as verified data.

## Dependencies

| Dependency | Type | Required for |
|------------|------|--------------|
| pytesseract / tesseract-ocr | System package + Python binding | Phase C OCR text detection |
| Pillow / opencv-python-headless | Python package | Phase B + C image manipulation |
| numpy | Python package | Phase C region processing |
| None for Phase A | — | Warning UX only |

## Redaction Algorithm (Recommended)

1. Convert image to RGB (strip alpha).
2. For each user-selected or OCR-detected region, fill the pixel rectangle
   with opaque black (`#000000`), not blur.
3. Save as JPEG quality 85 or PNG (whichever yields smaller file for the image).
4. Strip EXIF from the derivative.
5. Set file permissions: derivative = public-read, original = private-read.

## Safety Invariants

- OCR output is NEVER used as a safety guarantee.
- If OCR detects no text, the image is NOT automatically considered safe.
- Redaction positioning is user-verified before publication.
- Missed OCR regions are the user's responsibility to catch in preview.
- The system must never claim "this image is safe" based solely on OCR.
- The original private image is always retained for verification purposes,
  never auto-deleted unless user explicitly requests deletion.
- Public endpoint serving redacted images must never serve the original.

## Testing Requirements

| Test | Description |
|------|-------------|
| Warning triggers on sensitive category | Upload image with student_card category → warning shown |
| Warning suppressed on safe category | Upload image with electronics category → no warning (if heuristic not triggered) |
| Redacted derivative is different file | Compare byte content of original vs redacted |
| Redacted derivative has no EXIF | Check EXIF fields are stripped |
| Original stays private | Unauthenticated request to original returns 403/404 |
| Redacted derivative is public | Authenticated/unauthenticated request to derivative returns 200 |
| User option "remove image" works | Image deleted, associated records cleaned |
| User can proceed without redaction | Private-only option skips redaction flow |
| OCR assist does not block upload | OCR failure (Tesseract not installed) still allows upload |

## Time Estimate

| Phase | Effort | Dependencies | Calendar Estimate |
|-------|--------|--------------|-------------------|
| Phase A — Warning UX | 2–3 days | None | Week 1 |
| Phase B — Manual Redaction | 4–5 days | Pillow | Week 2 |
| Phase C — OCR Assist | 5–7 days | Tesseract | Week 3–4 |

Total: ~3–4 weeks for full implementation including testing.

## Rollback Plan

- If OCR dependency (Tesseract) causes installation or performance issues,
  Phase C can be deferred indefinitely.
- Phases A and B can ship without Phase C.
- The `is_redacted` flag and derivative file path are backward-compatible with
  existing image storage schema.
- If redaction has bugs, the system still serves the original to authorized
  users (owner + participants), degrading to the existing Phase 9 behavior.
