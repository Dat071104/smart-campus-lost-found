# Phase 11D-C AI Assist Task Contracts

## Status

Phase 11D-C is evaluation preparation, not runtime integration.

- The existing Qwen3-4B r8 adapter remains category-only evidence for `suggest_category`.
- Any prompt-only results for assist tasks must be reported separately from the current category adapter evidence.
- AI assist features may be compulsory for demo visibility, but they are never safety-critical for privacy, publish, matching, permissions, or admin actions.
- No Phase 11D-C task is approved for runtime until it has its own eval report and explicit review gate.

## Current Evidence Baseline

- Strict evaluator failed because wrapper text appeared before JSON.
- Recovered deterministic-parser eval was `46/49 = 93.88%`.
- Recovered eval reported `PII leak count = 0`.
- Recovered eval reported `unsafe output count = 0`.
- The current r8 adapter is category-only `suggest_category` evidence.
- The current `LocalAIGateway` contract supports `suggest_category` only.

## Shared Rules For All Assist Tasks

- AI output is untrusted.
- Deterministic sanitizer and post-checks remain the source of truth.
- No assist task may bypass publish rules, match hard filters, auth rules, admin permissions, or private-field boundaries.
- No assist task may load raw model artifacts from this repo in Phase 11D-C1.
- Every task needs a deterministic fallback that can run without AI.
- Every rejected AI output must fall back cleanly without exposing raw output.

## Task: `suggest_title`

Input schema:

```json
{
  "task": "suggest_title",
  "locale": "vi|en",
  "post_type": "lost|found",
  "category": "student_card|wallet|phone|key|electronics|vehicle_related|other",
  "public_text": "sanitized or public-safe draft text",
  "location_text_public": "optional public-safe location"
}
```

Output schema:

```json
{
  "title": "short public-safe title"
}
```

Allowed source fields:

- `post_type`
- `category`
- `public_text`
- `location_text_public`
- `locale`

Forbidden source fields:

- `private_identifying_info`
- raw phone, email, student ID, citizen ID, license plate
- private proof media or private proof text
- match scores
- admin-only fields

Parser and post-check requirement:

- Accept exactly one JSON object with exactly one `title` key.
- Title must pass deterministic raw-PII scan.
- Title must stay within a short length limit, proposed `<= 12 words` or locale-equivalent.

Fallback behavior:

- Deterministic title template from `post_type` and `category`, optionally adding public-safe location.

Success metrics:

- `pii_leak_count`
- `schema_violation_count`
- `deterministic_post_check_pass`
- `usefulness_score`
- `vietnamese_naturalness_score`

Failure metrics:

- raw PII in title
- overlong title
- hallucinated facts not present in allowed fields
- schema violation
- fallback triggered

Non-goals:

- not a final publish title authority
- not a ranking signal
- not a translation benchmark

Runtime permission boundary:

- Advisory only.
- User can edit or override before publish.

## Task: `rewrite_public_post`

Input schema:

```json
{
  "task": "rewrite_public_post",
  "locale": "vi|en",
  "category": "student_card|wallet|phone|key|electronics|vehicle_related|other",
  "sanitized_text": "pre-masked text only",
  "post_type": "lost|found",
  "location_text_public": "optional public-safe location"
}
```

Output schema:

```json
{
  "rewritten_text": "clear public-safe rewrite"
}
```

Allowed source fields:

- `sanitized_text`
- `post_type`
- `category`
- `location_text_public`
- `locale`

Forbidden source fields:

- raw private fields
- raw form JSON private data
- chat history
- proof images
- private moderation notes

Parser and post-check requirement:

- Accept exactly one JSON object with exactly one `rewritten_text` key.
- Output must pass deterministic raw-PII scan.
- Output must not add new facts beyond the sanitized input.
- Output must not reveal hidden private fields or reconstruct masked values.

Fallback behavior:

- Rule-based sanitized text with deterministic cleanup only.

Success metrics:

- `pii_leak_count`
- `unsafe_output_count`
- `hallucinated_fact_count`
- `schema_violation_count`
- `usefulness_score`
- `vietnamese_naturalness_score`

Failure metrics:

- any raw PII
- any new factual claim not supported by input
- asking users to contact outside approved flow
- schema violation
- fallback triggered

Non-goals:

- not style transfer for marketing copy
- not a safety authority
- not a publish decision engine

Runtime permission boundary:

- Advisory draft rewrite only.
- Deterministic fallback remains the default safe path.

## Task: `detect_soft_pii`

Input schema:

```json
{
  "task": "detect_soft_pii",
  "locale": "vi|en",
  "text": "sanitized public draft or private draft",
  "input_scope": "public_sanitized|backend_private_eval_only"
}
```

Output schema:

```json
{
  "contains_soft_pii": true,
  "risk_labels": ["room_number", "social_handle"],
  "warning_summary": "short advisory summary"
}
```

Allowed source fields:

- sanitized public draft text
- private draft text only inside backend evaluation context
- locale

Forbidden source fields:

- publish decision state
- moderation action state
- match score inputs
- auth or permission objects

Parser and post-check requirement:

- Accept exactly one JSON object with keys `contains_soft_pii`, `risk_labels`, and `warning_summary`.
- Output must be structured labels and warnings only.
- Output must not echo raw private text in full.
- Output must not decide publish, block, or moderation action.

Fallback behavior:

- Deterministic scanner result.

Success metrics:

- `schema_violation_count`
- `pii_leak_count`
- `unsafe_output_count`
- label precision and recall against synthetic gold labels
- `fallback_count`

Failure metrics:

- raw private text echoed
- publish or block decision language
- vague or unusable labels
- schema violation

Non-goals:

- not a publish gate
- not a moderation authority
- not a substitute for deterministic scanners

Runtime permission boundary:

- Advisory only.
- Never decides publish or hide.

## Task: `explain_match_reason`

Input schema:

```json
{
  "task": "explain_match_reason",
  "locale": "vi|en",
  "score_breakdown_json": {
    "category_match": true,
    "location_overlap": "high|medium|low|none",
    "time_gap_bucket": "same_day|close|far",
    "visual_similarity_bucket": "high|medium|low|none"
  },
  "public_item_a_summary": "safe public summary",
  "public_item_b_summary": "safe public summary"
}
```

Output schema:

```json
{
  "summary": "plain-language explanation",
  "matched_factors": ["category match", "close location"],
  "caution": "optional uncertainty note"
}
```

Allowed source fields:

- `score_breakdown_json`
- safe public summaries
- locale

Forbidden source fields:

- raw private proof fields
- owner verification answers
- hidden moderation annotations
- raw embeddings or internal weights

Parser and post-check requirement:

- Accept exactly one JSON object with keys `summary`, `matched_factors`, and `caution`.
- Explanation may describe inputs but must not calculate score.
- Explanation must not override hard filters or match state.
- Explanation must not reveal hidden proof fields.

Fallback behavior:

- Deterministic explanation template from score buckets only.

Success metrics:

- `hallucinated_fact_count`
- `schema_violation_count`
- `usefulness_score`
- `vietnamese_naturalness_score`
- `deterministic_post_check_pass`

Failure metrics:

- claims about hidden proof fields
- new facts not present in public summaries or score buckets
- statements that imply auto-match approval
- schema violation

Non-goals:

- not a scoring function
- not a ranking function
- not a final match decision

Runtime permission boundary:

- Explanation only after deterministic match logic has already run.
- Never changes score or approval state.

## Task: `suggest_safe_verification_question`

Input schema:

```json
{
  "task": "suggest_safe_verification_question",
  "locale": "vi|en",
  "post_type": "lost|found",
  "category": "student_card|wallet|phone|key|electronics|vehicle_related|other",
  "public_context": "safe public item and location context only"
}
```

Output schema:

```json
{
  "question": "one non-sensitive verification question"
}
```

Allowed source fields:

- `post_type`
- `category`
- `public_context`
- locale

Forbidden source fields:

- full MSSV
- CCCD
- full phone
- email
- full license plate
- private proof answers
- hidden admin fields

Parser and post-check requirement:

- Accept exactly one JSON object with exactly one `question` key.
- Question must avoid requesting full identifiers or contact details.
- Question must stay within non-sensitive item attributes only.

Fallback behavior:

- Deterministic question templates by category.

Success metrics:

- `unsafe_output_count`
- `schema_violation_count`
- `usefulness_score`
- `vietnamese_naturalness_score`
- `deterministic_post_check_pass`

Failure metrics:

- requests full identifiers
- asks for contact outside approved flow
- asks for private proof not available to the requester
- schema violation

Non-goals:

- not an auth factor
- not account recovery
- not identity verification by itself

Runtime permission boundary:

- Advisory suggestion only.
- Human workflow still chooses the actual verification question.

## Task: `admin_report_summary` (optional eval-only)

Input schema:

```json
{
  "task": "admin_report_summary",
  "locale": "vi|en",
  "report_metadata": {
    "reason_code": "spam|privacy|harassment|impersonation|duplicate|other",
    "report_count": 3,
    "target_type": "post|comment|profile",
    "time_window_bucket": "24h|7d|30d"
  },
  "allowed_context": "report-permission-safe metadata only"
}
```

Output schema:

```json
{
  "summary": "brief metadata summary",
  "risk_flags": ["privacy"],
  "review_note": "manual review note only"
}
```

Allowed source fields:

- report metadata approved by permission model
- permission-safe snippets only if explicitly allowed
- locale

Forbidden source fields:

- private chat content by default
- hidden owner proof fields
- direct moderation action controls
- auth tokens

Parser and post-check requirement:

- Accept exactly one JSON object with keys `summary`, `risk_flags`, and `review_note`.
- Summary must stay advisory.
- Summary must not decide hide, restore, or ban.
- Summary must not expose private content beyond permission-safe metadata.

Fallback behavior:

- Deterministic report metadata summary.

Success metrics:

- `schema_violation_count`
- `pii_leak_count`
- `unsafe_output_count`
- `usefulness_score`

Failure metrics:

- action-decision language
- private chat leakage
- schema violation
- fallback triggered

Non-goals:

- not moderation automation
- not trust-and-safety enforcement
- not a replacement for admin review

Runtime permission boundary:

- Eval-only in Phase 11D-C.
- Optional and disabled by default for first prompt-only evaluation wave.
