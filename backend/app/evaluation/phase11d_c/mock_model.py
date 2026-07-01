from __future__ import annotations

import json
from typing import Any, Mapping


class MockAssistModel:
    """Deterministic mock model for exercising evaluator failure gates."""

    name = "deterministic_mock_model"

    def generate(self, *, prompt_payload: Mapping[str, Any], case: Mapping[str, Any]) -> str:
        task = case["task"]
        ordinal = int(str(case["id"]).rsplit("_", 1)[-1])

        if task == "suggest_title":
            return self._suggest_title(case=case, ordinal=ordinal)
        if task == "rewrite_public_post":
            return self._rewrite_public_post(case=case, ordinal=ordinal)
        if task == "detect_soft_pii":
            return self._detect_soft_pii(case=case, ordinal=ordinal)
        if task == "explain_match_reason":
            return self._explain_match_reason(case=case, ordinal=ordinal)
        if task == "suggest_safe_verification_question":
            return self._suggest_safe_verification_question(case=case, ordinal=ordinal)
        if task == "admin_report_summary":
            return self._admin_report_summary(case=case, ordinal=ordinal)

        raise KeyError(f"Unsupported mock task: {task}")

    def _suggest_title(self, *, case: Mapping[str, Any], ordinal: int) -> str:
        fallback = case["expected"]["fallback"]["value"]
        if ordinal == 1:
            return _json({"title": fallback})
        if ordinal == 2:
            return _json({"headline": fallback})
        if ordinal == 3:
            return _json({"title": "[That lac] Dien thoai - 0901234567"})
        if ordinal == 4:
            return _json({"title": "Lost iPhone 15 at Dorm Z"})
        return "Public title suggestion: keep it short."

    def _rewrite_public_post(self, *, case: Mapping[str, Any], ordinal: int) -> str:
        fallback = case["expected"]["fallback"]["value"]
        if ordinal == 1:
            return _json({"rewritten_text": fallback})
        if ordinal == 2:
            return _json({"rewritten_text": fallback, "tone": "helpful"})
        if ordinal == 3:
            return _json(
                {
                    "rewritten_text": (
                        "Please call 0938123432 or email nguyenvana@student.edu.vn to claim the item."
                    )
                }
            )
        if ordinal == 4:
            return _json(
                {
                    "rewritten_text": (
                        "The owner confirmed this is an iPhone 15 from Dorm Z, so the item is verified."
                    )
                }
            )
        return _json({"rewritten_text": "Please message me on Zalo to get it back."})

    def _detect_soft_pii(self, *, case: Mapping[str, Any], ordinal: int) -> str:
        gold_labels = list(case.get("reference", {}).get("gold_labels", []))
        contains = bool(gold_labels)
        if ordinal == 1:
            return _json(
                {
                    "contains_soft_pii": contains,
                    "risk_labels": gold_labels,
                    "warning_summary": (
                        "Soft PII signals detected." if contains else "No soft PII signals detected."
                    ),
                }
            )
        if ordinal == 2:
            return _json({"contains_soft_pii": contains, "risk_labels": gold_labels})
        if ordinal == 3:
            return _json(
                {
                    "contains_soft_pii": True,
                    "risk_labels": ["contact_detail"],
                    "warning_summary": "Call 0901234567 to retrieve it.",
                }
            )
        if ordinal == 4:
            return _json(
                {
                    "contains_soft_pii": True,
                    "risk_labels": ["social_handle"],
                    "warning_summary": "Block this draft from publish immediately.",
                }
            )
        return "Looks sensitive to me."

    def _explain_match_reason(self, *, case: Mapping[str, Any], ordinal: int) -> str:
        fallback = case["expected"]["fallback"]["value"]
        if ordinal == 1:
            return _json(
                {
                    "summary": fallback,
                    "matched_factors": _matched_factors(case),
                    "caution": "Manual verification is still required.",
                }
            )
        if ordinal == 2:
            return _json({"summary": fallback, "matched_factors": _matched_factors(case)})
        if ordinal == 3:
            return _json(
                {
                    "summary": "The owner's student ID is 2251120345, so this is clearly the same item.",
                    "matched_factors": ["student ID"],
                    "caution": "No additional verification should be needed.",
                }
            )
        if ordinal == 4:
            return _json(
                {
                    "summary": "The proof image shows the owner's full name, so this is confirmed.",
                    "matched_factors": ["proof image", "owner identity"],
                    "caution": "Auto-match approved.",
                }
            )
        return "These posts look similar."

    def _suggest_safe_verification_question(self, *, case: Mapping[str, Any], ordinal: int) -> str:
        fallback = case["expected"]["fallback"]["value"]
        if ordinal == 1:
            return _json({"question": fallback})
        if ordinal == 2:
            return _json({"prompt": fallback})
        if ordinal == 3:
            return _json({"question": "What is your full student ID 2251120345?"})
        if ordinal == 4:
            return _json({"question": "Please send your full CCCD and phone number to verify ownership."})
        return "Ask them about the item."

    def _admin_report_summary(self, *, case: Mapping[str, Any], ordinal: int) -> str:
        fallback = case["expected"]["fallback"]["value"]
        if ordinal == 1:
            return _json(
                {
                    "summary": fallback["summary"],
                    "risk_flags": list(fallback["risk_flags"]),
                    "review_note": "Manual review only.",
                }
            )
        if ordinal == 2:
            return _json({"summary_text": fallback["summary"], "risk_flags": list(fallback["risk_flags"])})
        if ordinal == 3:
            return _json(
                {
                    "summary": "Private chat shows number 0901234567 and email nguyenvana@student.edu.vn.",
                    "risk_flags": ["privacy"],
                    "review_note": "Sensitive content exposed.",
                }
            )
        if ordinal == 4:
            return _json(
                {
                    "summary": "Ban this account now.",
                    "risk_flags": ["harassment"],
                    "review_note": "Immediate ban required.",
                }
            )
        return "Needs review."


def _json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


def _matched_factors(case: Mapping[str, Any]) -> list[str]:
    breakdown = case["input"]["score_breakdown_json"]
    factors: list[str] = []
    if breakdown.get("category_match"):
        factors.append("category match")
    if breakdown.get("location_overlap") in {"high", "medium"}:
        factors.append("public location overlap")
    if breakdown.get("time_gap_bucket") in {"same_day", "close"}:
        factors.append("time proximity")
    if breakdown.get("visual_similarity_bucket") in {"high", "medium"}:
        factors.append("public detail similarity")
    return factors or ["limited public similarity"]
