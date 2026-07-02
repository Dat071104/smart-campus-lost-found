# AI Mode Demo Script

## Objective

Demonstrate the two app modes safely:

- **Mode 0**: AI disabled — full deterministic app flow works without any AI.
- **Mode 1**: AI enabled — category suggestion via existing backend gateway.
- **Fallback**: AI unavailable/timeout/malformed — app keeps working.

## Script Conventions

- Text in `[brackets]` is a UI label or field name.
- Text after `→` is expected behavior.
- Config variables are set in `.env` or `backend/app/core/config.py`.

---

## Prerequisites

| Requirement | Mode 0 | Mode 1 |
| --- | --- | --- |
| Running backend + frontend + Postgres | Required | Required |
| Local AI endpoint (Ollama, etc.) | Not required | Required |
| `USE_LOCAL_AI` | `false` (default) | `true` |
| `LOCAL_AI_MODE` | `disabled` (default) | `local_demo` |

---

## Scenario A — Mode 0: Deterministic Draft → Preview → Publish

**Config:** `USE_LOCAL_AI=false` (default)

**Goal:** Show the app works without AI.

1. **Log in** as a student user.
2. **Create draft** → select `lost` → select `wallet` → fill description,
   location `Thư viện tầng 1`, private info → submit.
3. **Preview shows:**
   - `[Thất lạc] Ví - Thư viện tầng 1` ← deterministic title
   - Description has PII masked (phone → `093 *** **32`, name → `N**** V**** A`)
4. **Confirm checkbox** → **Publish**.
5. **Public feed** shows the post with sanitized public fields.
6. **Matching** and **chat** work normally if other posts exist.

**Verification:** No AI endpoint needed. Full flow works deterministically.

---

## Scenario B — Mode 1: Category Suggestion via AI

**Config:** `USE_LOCAL_AI=true`, `LOCAL_AI_MODE=local_demo`
**Requires:** Running local AI endpoint (e.g., Ollama with any compatible model)

**Goal:** Show category suggestion working when user selects `other`.

1. **Start local AI** (example with Ollama):
   ```bash
   ollama serve
   ollama pull qwen3:4b   # or any compatible model
   ```

2. **Set config:**
   ```bash
   USE_LOCAL_AI=true
   LOCAL_AI_MODE=local_demo
   LOCAL_AI_URL=http://localhost:11434
   LOCAL_AI_MODEL=qwen3:4b
   ```

3. **Log in** as a student user.

4. **Create draft** → select `found` → select `other` as category.

5. **Write description** with enough context for category inference:
   ```
   Nhat duoc mot chiec vi da mau nau gan dai phun nuoc thu vien.
   ```

6. **Backend** resolves the category:
   - Sanitizes text (no PII present).
   - Calls `suggest_category_ai()` → gateway builds prompt → AI returns
     `{"category": "wallet"}` → parser validates → category accepted.
   - Draft stored with `category=wallet`.

7. **Preview shows:**
   - `[Nhặt được] Ví - <location>` ← title reflects resolved category `wallet`,
     not `other`.
   - Description sanitized deterministically (no AI rewrite).

8. **Confirm checkbox** → **Publish**.
   - Published post has `category=wallet` in public feed.

**Verification:** Category changed from `other` to `wallet` due to AI suggestion.
Preview/publish remain deterministic (D1 containment intact).

---

## Scenario C — Mode 1 with Category Already Selected

**Config:** Same as Scenario B.

**Goal:** Show that AI is NOT called when user explicitly selects a non-other
category.

1. **Create draft** → select `lost` → select `phone` (not `other`).

2. **Description:** "Lost my phone near the canteen."

3. **Backend** skips `_resolve_category_for_draft()` because
   `payload.category != PostCategory.OTHER`. No AI call is made.

4. **Preview shows** `[Thất lạc] Điện thoại - <location>` — user's choice kept.

**Verification:** AI only activates for `category=other`. User choice is respected.

---

## Scenario D — Fallback: AI Unavailable

**Config:** `USE_LOCAL_AI=true`, **no** running AI endpoint.

**Goal:** Show the app works when AI is not reachable.

1. **Create draft** → select `lost` → select `other`.

2. **Write description:** "Found a backpack near the sports field."

3. **Backend** calls `suggest_category_ai()` → HTTP request times out →
   `reason=fallback_timeout` → category stays `other`.

4. **Preview shows** `[Thất lạc] Khác - <location>`.

5. Confirm → Publish → post shows `category=other` in feed.

**Verification:** Category remains `other`, app works normally. No crash.

---

## Scenario E — Fallback: Malformed AI Output

**Config:** Same as Scenario B. AI endpoint returns prose instead of JSON.

**Goal:** Show parser rejects malformed output.

This can be simulated by setting a model or prompt that returns non-JSON text
(e.g., a general-purpose model without JSON format enforcement).

1. **Create draft** → select `found` → select `other`.

2. **Write description:** "Found a set of keys near the gate."

3. **AI endpoint returns** prose like: "This looks like a key item."

4. **Parser** rejects → `reason=fallback_malformed_output` → category stays
   `other`.

5. **Preview shows** `[Nhặt được] Khác - <location>`.

**Verification:** Malformed output does not break the app.

---

## Scenario F — Fallback: Unknown Category

**Config:** Same as Scenario B.

**Goal:** Show parser rejects unknown category.

1. **AI endpoint returns** `{"category": "backpack"}` (not in allowed list).

2. **Parser** validates → `backpack` not in `ALLOWED_CATEGORIES` →
   `reason=fallback_unknown_category` → category stays `other`.

**Verification:** Unknown category value is rejected. App stays safe.

---

## Scenario G — Fallback: PII in AI Output

**Config:** Same as Scenario B.

**Goal:** Show parser rejects PII-bearing output.

1. **AI endpoint returns** `<think>call 0938123432</think>{"category": "wallet"}`.

2. **Parser** scans raw output → detects phone number → `reason=pii_detected` →
   category stays `other`.

**Verification:** Even in `<think>` blocks, PII is detected and rejected.

---

## Acceptance Criteria

| Criterion | Scenario | Expected |
| --- | --- | --- |
| Mode 0 deterministic behavior safe | A | Full flow works without AI |
| Mode 1 category suggestion works | B | `other` → resolved category |
| AI not called for explicit category | C | User choice respected |
| AI unavailable does not break app | D | `other` kept |
| Malformed AI output does not break app | E | `other` kept |
| Unknown category rejected | F | `other` kept |
| PII-bearing output rejected | G | `other` kept |
| Preview/publish deterministic-only | All | No AI rewrite/soft-PII applied |

## Notes

- **No frontend changes** were made for D2. The category suggestion works
  transparently through the existing backend route and frontend form.
- **Mode 0 is the default.** Mode 1 requires explicit operator config.
- **Title/rewrite/soft-PII are not runtime-approved.** D1 containment ensures
  they are not called during preview or publish.
- **The demo does not require a running AI endpoint for Mode 0 or fallback
  scenarios.** Only Scenario B (mode 1 success path) requires it.
