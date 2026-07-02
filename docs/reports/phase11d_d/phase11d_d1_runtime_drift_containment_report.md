# Phase 11D-D1: Runtime Drift Containment Report

## Status

**COMPLETED — runtime drift contained. No AI runtime feature was added.**

## 1. Decision

D1 performed **runtime drift containment only**. No new AI assist runtime feature
was added. The legacy AI rewrite/soft-PII branch inside
`sanitizer.py::build_public_preview()` has been removed from the default runtime
path.

This decision is consistent with the D0.6 manual review outcome:
- **6/15** cases passed manual review
- **8/15** needed revision (locale drift, meaning drift, usefulness weakness)
- **1/15** blocked (raw social handle echo)
- Net decision: **blocked** — title/rewrite/soft-PII not runtime-ready

## 2. Code Boundary Before/After

### Before (baseline at commit `2b8ad5a`)

`build_public_preview()` in `backend/app/services/sanitizer.py` contained an
optional AI rewrite/soft-PII branch (lines 223-242):

```python
try:
    from app.services.local_ai import local_ai_gateway
    if local_ai_gateway.is_available() and sanitized_desc:
        ai_rewritten = local_ai_gateway.rewrite_public_post(...)
        if ai_rewritten:
            if not contains_raw_pii(ai_rewritten):
                soft_pii_res = local_ai_gateway.detect_soft_pii(...)
                if soft_pii_res and not soft_pii_res.get("contains_pii", False):
                    sanitized_desc = ai_rewritten
except Exception:
    ...
```

This meant every `preview_draft()` and `publish_draft()` call in
`posts.py` could invoke AI rewrite/soft-PII without the full D0 gate stack
(deterministic pre-mask, strict schema post-check, timeout/fallback contract,
feature-specific gating).

### After (D1 containment)

The AI rewrite/soft-PII branch has been replaced with a comment and
deterministic-only behavior. `build_public_preview()` now only:

1. Sanitizes `description_private` via `sanitize_text()` (deterministic mask)
2. Sanitizes `location_text` via `sanitize_text()` (deterministic mask)
3. Builds title deterministically from `post_type` + `category` + `location`
4. Returns `(title, sanitized_desc, sanitized_loc)`

**Preview/publish public output is deterministic-only by default.**

Both `preview_draft()` and `publish_draft()` in `posts.py` call
`build_public_preview()` unchanged — they now receive deterministic-only output.

## 3. Files Changed

| File | Change |
| --- | --- |
| `backend/app/services/sanitizer.py` | Removed `local_ai_gateway.rewrite_public_post()` and `detect_soft_pii()` calls inside `build_public_preview()`. Replaced with D1 containment comment. |
| `backend/app/services/local_ai.py` | Added docstrings to `rewrite_public_post()` and `detect_soft_pii()` explicitly marking them as NOT runtime-approved, available for historical/eval context only. |
| `backend/app/tests/test_sanitizer.py` | Added 6 D1 containment tests proving deterministic-only behavior, raw-PII handling, locale correctness, and no AI dependency. |

## 4. Tests Run and Results

### Test command 1: sanitizer tests
```
cd backend
.venv/Scripts/python -m pytest app/tests/test_sanitizer.py -q --noconftest
```
**Result: ALL PASS (78 tests)** — 72 existing + 6 new D1 tests.

### Test command 2: category/adoption tests
```
.venv/Scripts/python -m pytest app/tests/test_category_output_parser.py \
  app/tests/test_local_ai_category_gateway.py \
  app/tests/test_posts_local_ai_adoption.py -q --noconftest
```
**Result: ALL PASS (29 tests)** — category gateway intact.

### New D1 tests added

| Test | Purpose |
| --- | --- |
| `test_build_public_preview_is_deterministic_only_by_default` | Proves deterministic output even without AI; PII still masked |
| `test_build_public_preview_with_raw_pii_handled_deterministically` | Raw PII input handled by deterministic sanitizer only |
| `test_build_public_preview_en_locale` | English locale produces English deterministic title |
| `test_build_public_preview_vi_locale` | Vietnamese locale produces Vietnamese deterministic title |
| `test_build_public_preview_no_location` | Title without location works deterministically |
| `test_build_public_preview_category_other` | 'other' category falls through deterministically |

## 5. Remaining Limitations

1. **title/rewrite/soft-PII are still not runtime approved.**
   - C3-4R automatic pass did not translate to manual readiness (6/15 pass).
   - No D1 work promotes these features to runtime.

2. **D0.6 manual blocker remains evidence against promotion.**
   - One accepted output echoed a raw social handle (`campusfinder_12`).
   - Locale drift persists (multiple `vi` cases returned English).
   - Meaning drift/added facts appeared in rewrite outputs.

3. **Category gateway unchanged but still uses global toggle.**
   - `USE_LOCAL_AI` / `LOCAL_AI_MODE` remain coarse-grained.
   - Not a D1 concern, but D2 planning should consider feature-specific gating.

## 6. Benefits, Costs, Risks, Time Horizon

### Benefits
- **Safety**: Preview/publish public output is 100% deterministic by default.
  No AI can modify public-facing content through this path.
- **Clarity**: Single deterministic authority for public preview/publish.
- **Evidence alignment**: Matches the blocked D0.6 manual review outcome.
- **Minimal change**: 3 files edited, no schema/API/frontend changes.

### Costs
- **No AI assist in preview/publish** until a future gate stack is designed,
  implemented, and evidence-supported.
- Existing category-only gateway (`suggest_category_ai`) remains separate and
  intact, but users see no rewrite/title/soft-PII enhancement.

### Risks
- If a future developer reintroduces AI into `build_public_preview()` without
  going through the full D0 gate stack, drift will recur. D1 documentation and
  test coverage mitigate this but cannot enforce it.
- Category gateway still exists as a separate path; it could be confused with
  the now-contained rewrite/soft-PII path.

### Time Horizon
- **Immediate**: D1 contained drift. Safe to proceed to D2 planning.
- **Near-term**: D2 should address minimal AI demo surface with category
  suggestion only.

## 7. Next Recommended Step

**Phase 11D-D2: Minimal AI demo surface with category suggestion only.**

- `suggest_category` is the only feature with positive evidence and a working
  gateway with deterministic parser/fallback.
- D2 should prepare a minimal, gated, frontend demo surface for category
  suggestion (draft creation assist only).
- title/rewrite/soft-PII remain deferred until evidence improves.
