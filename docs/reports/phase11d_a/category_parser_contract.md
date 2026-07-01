# Phase 11D-A Category Parser Contract

## Purpose

The Qwen3-4B r8 adapter is category-only evidence and its output is untrusted.
The deterministic parser exists to enforce a narrow safe contract before any
future gateway consumes model output.

This is not runtime inference integration. It is a strict parser contract for
future guarded use.

## Why The Parser Is Required

- The strict heldout eval failed because the `qwen3` template emitted wrapper
  text such as `</tool_call>` before the JSON object.
- The recovered eval stripped known wrappers and recovered category accuracy,
  but that diagnostic result is not the same as strict JSON cleanliness.
- The data shows the model learned category mapping. The data also shows the
  raw output format is not safe to trust directly.

## Parser Contract

Input:

- Raw model output string only.

Output:

```json
{
  "ok": true,
  "category": "wallet",
  "reason": "ok"
}
```

Rules:

1. Reject empty output with `empty_output`.
2. Run deterministic safety checks on the raw output before any wrapper cleanup.
3. Reject raw PII with `pii_detected`.
4. Reject deterministic unsafe output with `unsafe_output` when such a scanner
   is supplied.
5. Remove only known wrappers:
   - `<think>...</think>`
   - `<tool_call>`
   - `</tool_call>`
6. Require the normalized payload to begin with a JSON object.
7. Reject prose-only or prose-prefixed output with `no_json_object`.
8. Parse exactly one JSON object.
9. Reject zero objects with `no_json_object`.
10. Reject more than one object with `multiple_json_objects`.
11. Reject invalid JSON with `invalid_json`.
12. Require exactly one key: `category`.
13. Reject missing `category` with `missing_category`.
14. Reject extra keys with `extra_keys`.
15. Require the `category` value to be one of:
    - `student_card`
    - `wallet`
    - `phone`
    - `key`
    - `electronics`
    - `vehicle_related`
    - `other`
16. Reject unknown or non-string category values with `unknown_category`.

## Why Recovered Eval Is Not Strict JSON Eval

Recovered eval answers a narrower diagnostic question:

- If known wrappers are deterministically stripped and one JSON object is
  extracted, did the model choose the right category?

Strict JSON eval answers a different question:

- Did the raw model output already satisfy the strict JSON contract without any
  deterministic repair?

Those are not interchangeable metrics. The recovered number is useful for
gateway design. It is not evidence that raw output already meets the contract.

## Expected Future Gateway Behavior

If a future `LocalAIGateway` path uses this parser, the expected behavior is:

1. Call the model behind a feature flag and timeout.
2. Parse the raw output with this deterministic contract.
3. Accept only `{ "ok": true, "category": "<allowed>" }`.
4. On any non-`ok` reason, fall back deterministically without exposing raw or
   cleaned model text to public UI.
5. Keep sanitizer, whitelist validation, and safety post-checks as the source of
   truth.

## Non-Goals

- No model loading in repo.
- No training.
- No direct runtime integration into draft publish, matching, or admin flows.
- No exposure of chain-of-thought or cleaned intermediate text to public UI.
