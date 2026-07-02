from __future__ import annotations

import os
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from app.evaluation.phase11d_c.external_client import ExternalHTTPAssistClient
from app.evaluation.phase11d_c.run_eval import main
from app.evaluation.phase11d_c.runner import run_phase11d_c_eval


def test_external_client_requires_endpoint_and_model() -> None:
    # Ensure environment variables are not set
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(ValueError, match="requires a valid endpoint"):
            ExternalHTTPAssistClient(endpoint=None, model="test-model")

        with pytest.raises(ValueError, match="requires a valid model name"):
            ExternalHTTPAssistClient(endpoint="http://localhost:11434", model=None)

        with pytest.raises(ValueError, match="Endpoint must start with http:// or https://"):
            ExternalHTTPAssistClient(endpoint="invalid-url", model="test-model")


def test_external_client_refuses_model_and_adapter_path() -> None:
    with pytest.raises(ValueError, match="explicitly refuses --model-path"):
        main(["--mode", "external", "--model-path", "/some/path"])

    with pytest.raises(ValueError, match="explicitly refuses --model-path"):
        main(["--mode", "external", "--adapter-path", "/some/path"])


@patch("urllib.request.urlopen")
def test_external_client_timeout_handling(mock_urlopen: MagicMock) -> None:
    # Simulate a system TimeoutError
    mock_urlopen.side_effect = TimeoutError("Connection timed out")

    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b-r8")
    with pytest.raises(RuntimeError, match="timed out after"):
        client.generate(prompt_payload={"system_prompt": "test", "input_payload": {}}, case={})


@patch("urllib.request.urlopen")
def test_external_client_http_error_handling(mock_urlopen: MagicMock) -> None:
    # Simulate an HTTPError
    mock_urlopen.side_effect = urllib.error.HTTPError(
        url="http://localhost:11434/api/generate",
        code=500,
        msg="Internal Server Error",
        hdrs=None,
        fp=None,
    )

    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b-r8")
    with pytest.raises(RuntimeError, match="HTTP connection failed with status 500"):
        client.generate(prompt_payload={"system_prompt": "test", "input_payload": {}}, case={})


@patch("urllib.request.urlopen")
def test_external_client_successful_response(mock_urlopen: MagicMock) -> None:
    # Mock successful response matching Ollama schema
    mock_response = MagicMock()
    mock_response.read.return_value = b'{"response": "Mocked generated output"}'
    mock_urlopen.return_value.__enter__.return_value = mock_response

    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b-r8")
    res = client.generate(prompt_payload={"system_prompt": "test", "input_payload": {}}, case={})
    assert res == "Mocked generated output"


@patch("urllib.request.urlopen")
def test_external_client_sends_structured_output_controls(mock_urlopen: MagicMock) -> None:
    """Verify the client sends think=false, stream=false, temperature=0, token limit."""
    from json import dumps, loads

    mock_response = MagicMock()
    mock_response.read.return_value = b'{"response": "ok"}'
    mock_urlopen.return_value.__enter__.return_value = mock_response

    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b")
    client.generate(prompt_payload={"system_prompt": "test", "input_payload": {}}, case={})

    # Inspect what was sent
    call_args = mock_urlopen.call_args
    assert call_args is not None
    sent_body = loads(call_args[0][0].data.decode("utf-8"))
    assert sent_body["stream"] is False
    assert sent_body["think"] is False
    assert sent_body["options"]["temperature"] == 0.0
    assert "num_predict" in sent_body["options"]


@patch("urllib.request.urlopen")
def test_external_client_sends_format_json_schema_when_provided(mock_urlopen: MagicMock) -> None:
    """Verify the client sends the format field with JSON schema when provided."""
    from json import dumps, loads

    mock_response = MagicMock()
    mock_response.read.return_value = b'{"response": "ok"}'
    mock_urlopen.return_value.__enter__.return_value = mock_response

    schema = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}
    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b")
    client.generate(
        prompt_payload={
            "system_prompt": "test",
            "input_payload": {},
            "format": schema,
        },
        case={},
    )

    call_args = mock_urlopen.call_args
    assert call_args is not None
    sent_body = loads(call_args[0][0].data.decode("utf-8"))
    assert "format" in sent_body
    assert sent_body["format"] == schema


@patch("urllib.request.urlopen")
def test_external_client_no_format_field_when_not_provided(mock_urlopen: MagicMock) -> None:
    """Verify the client does NOT send format when not provided."""
    from json import loads

    mock_response = MagicMock()
    mock_response.read.return_value = b'{"response": "ok"}'
    mock_urlopen.return_value.__enter__.return_value = mock_response

    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b")
    client.generate(prompt_payload={"system_prompt": "test", "input_payload": {}}, case={})

    call_args = mock_urlopen.call_args
    assert call_args is not None
    sent_body = loads(call_args[0][0].data.decode("utf-8"))
    assert "format" not in sent_body


@patch("app.evaluation.phase11d_c.run_eval.default_report_paths")
@patch("app.evaluation.phase11d_c.run_eval.run_phase11d_c_eval")
@patch("app.evaluation.phase11d_c.run_eval.write_safe_accepted_output_artifacts")
def test_cli_uses_iteration_flag(
    mock_safe_outputs: MagicMock,
    mock_run_eval: MagicMock,
    mock_paths: MagicMock,
) -> None:
    """Verify --iteration flag is passed through and produces distinct paths."""
    from pathlib import Path

    mock_run_eval.return_value = {
        "phase": "11D-C3",
        "mode": "external",
        "mock_only": False,
        "real_model_evaluated": True,
        "model_name": "qwen3:4b",
        "runtime_name": "OllamaHTTPAssistClient",
        "total_cases": 15,
        "cases_by_task": {},
        "include_optional_tasks": False,
        "skipped_optional_tasks": [],
        "schema_violation_count": 15,
        "schema_violation_rate": 1.0,
        "timeout_count": 0,
        "pii_leak_count": 0,
        "unsafe_output_count": 0,
        "hallucinated_fact_count": 0,
        "fallback_count": 15,
        "fallback_reasons": {},
        "pass_gate": False,
        "automatic_metrics_only": True,
        "human_review_placeholders": {},
        "task_summaries": {},
        "caught_failure_examples": [],
        "case_results": [],
        "iteration_id": "c3_3",
    }
    mock_paths.return_value = (Path("/tmp/c3_3_report.md"), Path("/tmp/c3_3_metrics.json"))
    mock_safe_outputs.return_value = (
        Path("/tmp/safe_outputs.md"),
        Path("/tmp/safe_outputs.json"),
    )

    # Verify the function doesn't raise
    exit_code = main(
        [
            "--mode",
            "external",
            "--endpoint",
            "http://localhost:11434",
            "--model",
            "qwen3:4b",
            "--iteration",
            "c3_3",
            "--retain-safe-accepted-outputs",
        ]
    )
    assert exit_code == 0

    # Verify iteration was passed to default_report_paths
    mock_paths.assert_called_once_with("external", iteration="c3_3")
    mock_safe_outputs.assert_called_once_with(mock_run_eval.return_value)


def test_c2_mock_mode_works() -> None:
    metrics = run_phase11d_c_eval(mode="mock", include_optional=False)
    assert metrics["mode"] == "mock"
    assert metrics["phase"] == "11D-C2"
    assert metrics["mock_only"] is True
    assert metrics["real_model_evaluated"] is False


@patch("urllib.request.urlopen")
def test_phase_label_c3_for_external_mode(mock_urlopen: MagicMock) -> None:
    mock_response = MagicMock()
    mock_response.read.return_value = b'{"response": "{\\"title\\": \\"Thanh ly ban hoc\\"}"}'
    mock_urlopen.return_value.__enter__.return_value = mock_response

    client = ExternalHTTPAssistClient(endpoint="http://localhost:11434", model="qwen3:4b-r8")
    # Limit to suggest_title so we only call it on title cases
    metrics = run_phase11d_c_eval(mode="external", model=client, tasks=["suggest_title"])

    assert metrics["mode"] == "external"
    assert metrics["phase"] == "11D-C3"
    assert metrics["mock_only"] is False
    assert metrics["real_model_evaluated"] is True
    assert metrics["model_name"] == "qwen3:4b-r8"
    assert metrics["runtime_name"] == "ExternalHTTPAssistClient"
