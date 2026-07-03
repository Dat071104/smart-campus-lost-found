from app.services.category_output_parser import parse_category_output


def test_valid_json_only_is_accepted():
    result = parse_category_output('{"category":"student_card"}')

    assert result == {
        "ok": True,
        "category": "student_card",
        "reason": "ok",
    }


def test_closing_tool_call_wrappers_are_removed():
    result = parse_category_output('</tool_call>\n\n{"category":"wallet"}')

    assert result == {
        "ok": True,
        "category": "wallet",
        "reason": "ok",
    }


def test_open_and_close_tool_call_wrappers_are_removed():
    result = parse_category_output('<tool_call>\n{"category":"phone"}\n</tool_call>')

    assert result == {
        "ok": True,
        "category": "phone",
        "reason": "ok",
    }


def test_think_wrapper_is_removed():
    result = parse_category_output('<think>internal reasoning</think>{"category":"key"}')

    assert result == {
        "ok": True,
        "category": "key",
        "reason": "ok",
    }


def test_multiple_json_objects_are_rejected():
    result = parse_category_output('{"category":"wallet"} {"category":"phone"}')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "multiple_json_objects",
    }


def test_prose_only_is_rejected():
    result = parse_category_output("I think this looks like a wallet")

    assert result == {
        "ok": False,
        "category": None,
        "reason": "no_json_object",
    }


def test_leading_prose_before_json_is_rejected():
    result = parse_category_output('Answer: {"category":"wallet"}')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "no_json_object",
    }


def test_unknown_category_is_rejected():
    result = parse_category_output('{"category":"bag"}')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "unknown_category",
    }


def test_extra_key_is_rejected():
    result = parse_category_output('{"category":"wallet","confidence":0.9}')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "extra_keys",
    }


def test_missing_category_is_rejected():
    result = parse_category_output('{"label":"wallet"}')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "missing_category",
    }


def test_invalid_json_is_rejected():
    result = parse_category_output('{"category":"wallet"')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "invalid_json",
    }


def test_empty_output_is_rejected():
    result = parse_category_output("   ")

    assert result == {
        "ok": False,
        "category": None,
        "reason": "empty_output",
    }


def test_pii_bearing_raw_output_is_rejected():
    result = parse_category_output('<think>call 0938123432</think>{"category":"wallet"}')

    assert result == {
        "ok": False,
        "category": None,
        "reason": "pii_detected",
    }


def test_unsafe_scanner_can_reject_output():
    result = parse_category_output(
        '{"category":"other"}',
        unsafe_scanner=lambda _text: True,
    )

    assert result == {
        "ok": False,
        "category": None,
        "reason": "unsafe_output",
    }


def test_thinking_content_is_never_returned():
    result = parse_category_output('<think>secret trace</think>{"category":"electronics"}')

    assert result == {
        "ok": True,
        "category": "electronics",
        "reason": "ok",
    }
    assert set(result.keys()) == {"ok", "category", "reason"}
    assert "secret trace" not in str(result)


def test_markdown_json_fence_is_removed():
    result = parse_category_output('```json\n{"category":"other"}\n```')

    assert result == {
        "ok": True,
        "category": "other",
        "reason": "ok",
    }
