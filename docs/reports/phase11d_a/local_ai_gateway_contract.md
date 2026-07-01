# Local AI Gateway Contract

## Scope

This document defines the Phase 11D-B service-only contract for AI-based
category suggestion.

The Qwen3-4B r8 adapter is a demo candidate for category suggestion behind deterministic parsing and fallback. It is not a strict-JSON-clean final model and is not a safety authority.

## Modes

Mode 0: `disabled`

- `USE_LOCAL_AI=false` or `LOCAL_AI_MODE=disabled`
- Service returns `source=disabled`, `reason=disabled`
- No model call is attempted

Mode 1: `local_demo`

- Intended for guarded demo usage only
- The service may call a local or operator-controlled AI process behind timeout
  and deterministic fallback
- Current limitation: only `suggest_category` is in scope

Mode 2: `internal_server`

- Intended for a future internal inference server boundary
- Still subject to the same parser, timeout, whitelist, and fallback contract
- Not a safety-critical authority

## Current Limitation

- The current r8 adapter supports `suggest_category` evidence only.
- This contract does not claim support for rewrite, soft-PII detection,
  multitask behavior, OCR, YOLO, or image redaction.

## Request Boundary

Expected request shape at the service boundary:

- sanitized or public-safe text only
- optional locale
- optional category candidate subset
- no raw private PII by default

If raw PII is detected in the request text, the gateway must fail closed and
return fallback rather than send that text to AI.

## Response Contract

```json
{
  "ok": true,
  "category": "wallet",
  "source": "ai",
  "reason": "ok",
  "latency_ms": 42
}
```

Reason codes currently expected:

- `disabled`
- `ok`
- `fallback_timeout`
- `fallback_malformed_output`
- `fallback_unknown_category`
- `fallback_pii_detected`
- `fallback_unsafe_output`
- `fallback_ai_error`

## Failure Behavior

- Timeout: reject AI result and return deterministic fallback metadata
- Malformed output: reject and fall back
- Unknown category: reject and fall back
- PII-bearing output: reject and fall back
- Unsafe output: reject and fall back
- Client or transport error: reject and fall back

The parser strips only the known wrappers defined in Phase 11D-A and still
requires exactly one JSON object with exactly one `category` key.

## Timeout And Fallback

- `LOCAL_AI_TIMEOUT_MS` sets a bounded upper limit for this contract
- Any timeout returns `source=fallback` and `reason=fallback_timeout`
- Any parser or contract failure returns `source=fallback`
- The fallback path remains deterministic and independent of AI success

## Why AI Can Be Compulsory For Demo Features But Not Safety-Critical Paths

The data shows AI can be useful for demo-category suggestion, especially when
paired with deterministic parsing and fallback. The data does not support making
AI a safety authority.

Project policy remains:

- Rule-based sanitizer / deterministic masking is source of truth.
- AI output is untrusted.
- AI must not self-publish.
- AI must not bypass deterministic post-checks.
- AI must not decide match creation.
- AI must not reveal private fields.
- AI must not become a runtime safety dependency.
- Current adapter is category-only suggest_category evidence, not rewrite/soft-PII/multitask evidence.

## Non-Goals

- no model loading in this task
- no publish integration
- no matching hard-filter integration
- no rewrite/soft-PII claim
- no OCR/YOLO/image redaction

## Phase 11D-B2 adoption status

- Existing AI route/service found: `backend/app/api/routes/posts.py` draft creation
  path for `category=other`, which previously called the legacy
  `app.services.local_ai.local_ai_gateway.suggest_category(...)` helper.
- Wired to the gateway: yes. The draft creation route now calls
  `app.services.local_ai_category_gateway.suggest_category_ai(...)` with
  sanitized description text only and adopts the category only when the strict
  contract returns `ok=true`.
- Intentionally not integrated: no publish flow wiring, no preview wiring, no
  rewrite integration, no soft-PII integration, no matching integration, no
  chat integration, no admin integration, and no new public AI endpoint.
- Why publish/matching/admin flows remain untouched: the data shows the current
  tested contract is `suggest_category` only. Those other flows are different
  safety and product boundaries, and this task was explicitly limited to
  integration hardening for existing category suggestion paths.
- Current scope remains `suggest_category` only. This adoption does not expand
  support to rewrite, detect_soft_pii, explain_match_reason, OCR, YOLO, image
  redaction, or any model-loading path.

## Phase 11D-B3 Review Status

**Date:** 2026-07-01
**HEAD:** `9380a7a`
**Task:** Phase 11D-B3 — Stabilization / Review Gate before Phase 11D-C

### Files Reviewed
- `.gitignore` — added `.agent_ops/` ignore entry
- `backend/app/core/config.py` — added `local_ai_mode`, `local_ai_timeout_ms`, `local_ai_model_path`
- `backend/app/api/routes/posts.py` — added `_resolve_category_for_draft()` replacing inline AI suggestion block
- `backend/app/services/category_output_parser.py` — strict deterministic parser (new)
- `backend/app/services/local_ai_category_gateway.py` — gateway with timeout/fallback/PII guard (new)
- `backend/app/tests/test_category_output_parser.py` — 15/15 pass
- `backend/app/tests/test_local_ai_category_gateway.py` — 10/10 pass
- `backend/app/tests/test_posts_local_ai_adoption.py` — 4/4 pass
- `docs/reports/phase11d_a/` — 7 doc files (experiment report, contracts, metrics, manifest, confusion matrix)

### Pass Criteria
| Criterion | Status |
| --- | --- |
| Parser has no exposure of raw/prompt/chain-of-thought in API | ✅ Pass |
| USE_LOCAL_AI=false is default-disabled and safe | ✅ Pass |
| `local_ai_mode` default is `disabled` | ✅ Pass |
| Route adoption is `suggest_category` only | ✅ Pass |
| publish/preview/sanitizer/matching/chat/admin flows not expanded | ✅ Pass |
| `.agent_ops/` is in `.gitignore` and not staged | ✅ Pass |
| No forbidden artifact files tracked | ✅ Pass |
| Docs state strict JSON failed; recovered eval is diagnostic | ✅ Pass |
| Safety wording preserved verbatim | ✅ Pass |
| py_compile passes for all changed Python files (6/6) | ✅ Pass |
| Unit tests: parser (15), gateway (10), adoption (4) — all pass | ✅ Pass |
| E2E route-level draft creation test attempted | ⚠️ Deferred (no live PostgreSQL — requires DB fixture) |

### Commands Run
```bash
git status --short
git rev-parse --short HEAD
git diff --stat
cd backend && .venv/Scripts/python -m pytest app/tests/test_category_output_parser.py -q --noconftest
cd backend && .venv/Scripts/python -m pytest app/tests/test_local_ai_category_gateway.py -q --noconftest
cd backend && .venv/Scripts/python -m pytest app/tests/test_posts_local_ai_adoption.py -q --noconftest
cd backend && .venv/Scripts/python -m py_compile app/services/category_output_parser.py ...
git ls-files | grep -E '(gguf|safetensors|...)'
```

### Result
**PASS** — Phase 11D-B3 stabilization review passes. It is safe to proceed to Phase 11D-C.
Known limitation: E2E draft creation route test is deferred until a lightweight DB fixture or testcontainers setup is available. The existing unit test suite (29 tests) validates the parser, gateway, and route adoption logic at the unit level.
