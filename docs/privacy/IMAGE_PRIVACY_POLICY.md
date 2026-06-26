# Image Privacy Policy

## Policy Statement

Images uploaded to Campus Lost & Found may contain personal identifying
information (PII) in pixel form — including full names, student IDs, citizen
IDs, phone numbers, email addresses, QR codes, barcodes, license plates, and
facial images — even when JSON text fields are properly sanitized.

This policy defines how the application handles image privacy to close this gap.

## Guiding Principles

1. **Images are not safe by default.** A photo of a student card or wallet
   contains visible PII even if the post's text description is sanitized.

2. **Deterministic safety is the source of truth.** OCR and redaction are
   assistive tools, not replacements for user judgment or deterministic
   sanitizer rules.

3. **User consent is required.** No auto-publication of image content.
   No auto-extraction of PII without user preview and confirmation.

4. **Original images are private.** Only redacted derivatives may be publicly
   visible, and only when the user explicitly chooses to create them.

## When Privacy Warning Applies

A privacy warning SHOULD be shown when the user uploads an image that is
classified under one of these categories:

- `student_card`
- `wallet`
- `vehicle_related`
- Any category where the uploaded image contains documents, cards, or IDs

The warning MAY also be triggered heuristically if the image contains detected
text regions suggestive of structured document layouts (cards, forms, licenses).

## Warning Message

> "This image may contain personal information such as full names, student IDs,
> citizen IDs, phone numbers, email addresses, QR codes, barcodes, or license
> plates. Publicly displayed images should not show this information."

## User Options After Warning

| Option | Behavior |
|--------|----------|
| Use for private verification only | Image stays private; no public derivative |
| Create redacted public copy | User previews and confirms redacted regions; redacted derivative is published; original stays private |
| Remove image | Image is deleted entirely |

## Redaction Requirements

- Sensitive regions are covered by **opaque rectangles**, not blur (blur may be
  partially reversible or visually readable).
- Rectangles use a neutral dark color (e.g., `#1a1a1a` or `#000000`) with no
  transparency.
- The redacted derivative is saved as a **separate file** from the original.
- The original image retains strict access control (owner + admin only).
- EXIF metadata is stripped from both original and derivative at upload time
  (existing Phase 9 behavior must be preserved).

## OCR Assist (Optional)

OCR is an assistive feature, not mandatory:

- OCR may detect text regions and extract potential field values.
- Extracted text is shown to the user as suggestions only.
- The user must confirm before any extracted text is used to auto-fill form fields.
- OCR output is never automatically published, matched, or stored as verified data.
- OCR errors do not imply the image is safe for public display.
- OCR is always opt-in; a user can upload images without OCR processing.

## Public Display Rules

- An image is displayed publicly ONLY if the user explicitly chooses to create
  and publish a redacted derivative.
- Original images are NEVER displayed on the public feed, public detail page,
  or public search results.
- Conversation participants may view original images within the private chat
  context (existing Phase 9 behavior).
- Redacted derivatives shown on public surfaces are verified by the user
  before publication.

## Admin and Report Flow

- Admins can view original images during report review.
- Admins can hide images (both original and redacted) that violate policy.
- If a reported post contains unsafe images, admins can hide the post entirely.

## Storage Lifecycle

| Object | Access | Retention |
|--------|--------|-----------|
| Original image | Owner, conversation participants, admin | Until post expiration or user delete |
| Redacted derivative | Public (if published), owner, admin | Same as original |
| OCR temporary data | In-memory during session | Discarded after session ends |
| EXIF metadata | Stripped at upload | Not stored |
