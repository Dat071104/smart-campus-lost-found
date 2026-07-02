# Phase 11D-D2: Minimal AI Demo Surface Report

## Status

**COMPLETED — docs-demo-script only. No runtime code was changed.**

D2 adds no new code, no schema changes, no frontend edits, and no AI features.
The existing `suggest_category` path (gateway/parser/fallback) already works and
is now documented for demo use.

## 1. Decision

D2 exposes **category suggestion only** as the minimal AI demo surface.

- **Mode 0** (`USE_LOCAL_AI=false` / `LOCAL_AI_MODE=disabled`) remains the
  primary safe mode. Full deterministic app flow works without AI.
- **Mode 1** (`USE_LOCAL_AI=true` / `LOCAL_AI_MODE=local_demo`) enables category
  suggestion via the existing backend gateway when user selects `category=other`.
- **Fallback** is built in: if AI is disabled, unavailable, times out, returns
  malformed output, returns an unknown category, or detects PII, the category
  stays `other` and the app continues to work.

## 2. Included

| Feature | Path | Evidence |
| --- | --- | --- |
| `suggest_category` | `posts.py::_resolve_category_for_draft()` → `local_ai_category_gateway.py::suggest_category_ai()` → `category_output_parser.py::parse_category_output()` | 11D-A experiment, 11D-B gateway/parser/adoption, 11D-B3 stabilization |
| Deterministic fallback | PII guard, timeout, malformed output, unknown category → category stays `other` | 29 category/adoption tests |
| Category whitelist | Backend `PostCategory` enum + parser allowlist | `category_output_parser.py` |

## 3. Excluded

| Feature | Excluded Because |
| --- | --- |
| `suggest_title` | D0.6 manual review: only 2/5 title cases passed; locale drift present |
| `rewrite_public_post` | D0.6 manual review: only 2/5 rewrite cases passed; meaning drift/added facts |
| `detect_soft_pii` | D0.6 manual review: 1/5 pass, 1 blocked (raw social handle echo `campusfinder_12`) |
| OCR / YOLO / vision | Not scope of 11D-D; deferred to future phases |
| Matching / chat / admin AI authority | No evidence; not in scope |
| Frontend AI settings UI | Not needed; demo uses backend config only |

## 4. Mode 0 Demo Steps (Deterministic Only)

**Config:** `USE_LOCAL_AI=false` (default) or `LOCAL_AI_MODE=disabled`

1. Start backend and frontend (requires Postgres).
2. Log in as a student user.
3. Click "Create Post" → select `lost` type → select any category (e.g., `wallet`).
4. Fill in description, location, private info → submit draft.
5. **Preview** shows deterministic title `[Thất lạc] Ví - <location>` and
   sanitized description (PII masked).
6. Confirm checkbox → **Publish** → post appears in public feed.
7. Feed, matching, and chat all work without AI dependency.

**Verification:** No AI call is attempted. App fully functional.

## 5. Mode 1 Demo Steps (Category Suggestion)

**Config:** `USE_LOCAL_AI=true` and `LOCAL_AI_MODE=local_demo`
**Requires:** A running local AI endpoint (Ollama with Qwen3-4B or similar)

1. Start backend with AI config pointed to local endpoint.
2. Log in as a student user.
3. Click "Create Post" → select `found` type → select `other` category.
4. Write a descriptive text: e.g., "Found a brown leather wallet near the library fountain."
5. Fill in location, private info → submit draft.
6. **Backend** runs `_resolve_category_for_draft()`:
   - Sanitizes description (masks any PII).
   - Calls `suggest_category_ai()` with sanitized text.
   - Gateway sends prompt to local AI endpoint.
   - Parser validates the raw JSON output against strict contract.
   - If valid category returned (e.g., `wallet`), draft category is updated.
7. **Preview** shows deterministic title `[Nhặt được] Ví - <location>` — the
   category label reflects the AI-suggested value, not `other`.
8. Confirm checkbox → **Publish** → post appears in feed with resolved category.
9. Feed, matching, and chat work identically to Mode 0. No AI rewrite or
   soft-PII was applied to public text.

**Verification:** Draft created with `category=other` is stored with a resolved
category (e.g., `wallet`). Preview title uses the correct deterministic label.

## 6. Fallback Demo Steps

**Config:** `USE_LOCAL_AI=true`, no running AI endpoint, or slow/malformed AI

1. Repeat Mode 1 steps with AI endpoint **stopped** or **unreachable**.
   - Gateway times out → `source=fallback`, `reason=fallback_timeout`.
   - Category remains `other`.
   - Draft, preview, and publish work normally.
2. Repeat Mode 1 steps with AI endpoint returning **malformed output** (e.g., prose).
   - Parser rejects with `fallback_malformed_output`.
   - Category remains `other`.
3. Repeat Mode 1 steps with AI endpoint returning **unknown category** (e.g., `backpack`).
   - Parser rejects with `fallback_unknown_category`.
   - Category remains `other`.
4. Repeat Mode 1 steps with AI endpoint returning **PII-bearing output**.
   - Parser rejects with `fallback_pii_detected`.
   - Category remains `other`.

**Verification:** In all fallback cases, the draft is created with
`category=other`, preview shows `[Khác]` label, and the app continues to work.

## 7. Benefits, Costs, Risks, Time Horizon

### Benefits
- **No code change needed.** Existing backend already supports category suggestion.
- **Safe by default.** Mode 0 is the default. Mode 1 requires explicit config.
- **Deterministic preview/publish preserved.** D1 containment ensures no AI
  rewrite/soft-PII can affect public content.
- **Fallback proven.** 29 category/adoption tests cover all failure scenarios.

### Costs
- **Demo requires backend config change.** No frontend toggle exists.
  Operator must set env vars or config file.
- **Category suggestion only.** Users see no AI rewrite, title suggestion, or
  soft-PII warning in the UI.

### Risks
- **Local AI endpoint may be unavailable** during a live demo, causing fallback.
  The fallback is safe but the demo won't show AI behavior. Mitigation: test
  the endpoint before the demo.
- **Config confusion.** An operator could accidentally set `USE_LOCAL_AI=true`
  without a running endpoint. The app still works (falls back), but the operator
  might expect AI behavior. Mitigation: documented clearly in the demo script.
- **No hard runtime dependency.** This is intentional. The app is designed to
  work without AI.

### Time Horizon
- **Immediate**: D2 complete. Category suggestion is demoable and documented.
- **Near-term**: D3 can prepare a final evidence package consolidating all 11D
  phases. After that, the project can consider Phase 12 (admin, expiry, testing,
  final demo hardening).

## 8. Tests Run and Results

| Test Suite | Command | Result |
| --- | --- | --- |
| Sanitizer | `pytest app/tests/test_sanitizer.py -q --noconftest` | **78 pass** |
| Category + adoption | `pytest app/tests/test_category_output_parser.py app/tests/test_local_ai_category_gateway.py app/tests/test_posts_local_ai_adoption.py -q --noconftest` | **29 pass** |
| Phase 11D-C eval | `pytest app/tests/test_phase11d_c3_external_client.py app/tests/test_phase11d_c_evaluators.py app/tests/test_phase11d_c_runner_mock.py -q --noconftest` | **31 pass** |
| **Total** | | **138 pass** |

No DB-backed integration tests were run (Postgres unavailable). The unit tests
prove gateway/parser/adoption behavior at the correct layer.

## 9. Artifact Guard Result

```
git ls-files | grep -E '(gguf|safetensors|adapter|...)'
Result: empty — no model artifacts in repo.
```

## 10. Code Boundary

D2 did not modify any runtime code. The existing boundary is:

```
create_draft()
  → _resolve_category_for_draft()    # AI only when category=other
    → sanitize_text()
    → suggest_category_ai()
      → contains_raw_pii guard
      → _build_prompt()
      → HttpLocalAICategoryClient.generate_category_output()
      → parse_category_output()
        → reject empty/PII/unsafe/malformed/unknown
    → PostCategory(result["category"]) if ok else payload.category

preview_draft() / publish_draft()
  → build_public_preview()            # deterministic-only (D1)
    → sanitize_text()
    → deterministic title template
```

## 11. Remaining Limitations

1. **Category suggestion is the only AI feature.** Title, rewrite, and soft-PII
   are not runtime-approved per D0.6 manual review.
2. **Demo requires manual config.** No frontend settings page or toggle exists.
3. **No feature-specific gating.** `USE_LOCAL_AI` and `LOCAL_AI_MODE` control
   all AI paths globally. If a future operator enables both suggest_category and
   rewrite without per-feature gating, the broader path is not governor-restricted.
4. **Qwen3-4B r8 strict JSON is not proven.** The recovered eval shows
   diagnostic evidence only. The parser handles wrapper text, but expecting raw
   JSON-clean output from the current model family is not supported.

## 12. Next Recommended Step

**Phase 11D-D3: Final evidence package** — Consolidate all 11D phase reports,
test results, and demo documentation into a single evidence package. This allows
the project to close the 11D workstream formally and proceed to Phase 12
(admin, expiry, testing, final demo hardening).
