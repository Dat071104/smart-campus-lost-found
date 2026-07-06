# Security & Privacy Appendix

## Verified Privacy Boundaries

Phase 12B verified 10 privacy boundaries across the full application API surface
using 12 dedicated integration tests.

| Boundary | Test Coverage | Result |
|----------|--------------|--------|
| Public feed omits private fields | Phase 12B, Phase 13B/13C API probe | Verified |
| Post detail omits private fields | Phase 12B, Phase 13B/13C API probe | Verified |
| Non-owner cannot access private post data | Phase 12B | Verified |
| Non-participant cannot access chat | Phase 12B | Verified |
| Non-participant cannot send messages | Phase 12B | Verified |
| Non-owner cannot publish another user's draft | Phase 12B | Verified |
| Non-owner cannot resolve another user's post | Phase 12B | Verified |
| Non-admin cannot access admin endpoints | Phase 12B | Verified |
| Non-owner/admin cannot see notification details | Phase 12B | Verified |
| Image upload privacy scope gates | Phase 12B | Verified |

---

## Rule-Based Privacy Sanitizer

The deterministic sanitizer (`backend/app/services/sanitizer.py`) masks:

- Phone numbers
- Student IDs
- Citizen/ID numbers
- Email addresses
- License plates
- Basic full names

All masking is rule-based, not AI-based. The sanitizer is the authoritative
source of truth for public-safe content.

### Sanitizer Test Coverage

78 unit tests covering:
- Each mask function individually (phone, student_id, etc.)
- Vietnamese characters and punctuation
- Edge cases (short strings, repeated patterns, false-positive avoidance)
- Public preview construction
- D1 containment (no AI rewrite/soft-PII in preview/publish path)

---

## Auth and Role Security

- Passwords hashed with Argon2 via `pwdlib`.
- JWT tokens with configurable expiry.
- Admin role is required for admin endpoints.
- User role is required for user-scoped endpoints.
- Non-authenticated users can view the public feed and detail only.
- Auth guard tests in Phase 12B and Phase 12A.

---

## Image Upload Security

- File size limit: 5 MiB (configurable via `MAX_IMAGE_SIZE_BYTES`).
- Privacy scope gates: public, private, chat.
- Upload directory is outside the application root.

---

## Chat Privacy

- Chat is only available within an authorized match.
- Only match participants can read or send messages.
- Messages are PII-free by default (system messages), user messages go through
  the application layer.

---

## Admin Security

- Admin endpoints require `admin` role.
- Admin report queue exposes only report metadata, post public fields.
- Admin actions (hide/restore/dismiss) are logged in `audit_logs`.

---

## Known Privacy Limitations

- Private field absence from public responses is verified at the API schema
  level, but perfect semantic stripping of every possible private-marker string
  inside `description_public` is not independently proven.
- Image upload privacy is enforced by scope gates plus the manual redaction
  editor. Local OCR is integrated for text extraction, but automated pixel
  redaction / mask suggestion is not implemented.
- Backend pytest targets mutate the demo database. After running tests,
  reseed before any privacy-sensitive demo.
