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
