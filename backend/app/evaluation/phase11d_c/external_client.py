from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Mapping


class ExternalHTTPAssistClient:
    """
    An HTTP client wrapper for prompt-only evaluation against an external service (e.g. Ollama).
    It does not load local model files, nor does it use adapter/model paths.
    """
    def __init__(
        self,
        endpoint: str | None = None,
        model: str | None = None,
        timeout_seconds: float = 120.0,
    ) -> None:
        self.endpoint = endpoint or os.environ.get("EXTERNAL_AI_ENDPOINT")
        self.model_name = model or os.environ.get("EXTERNAL_AI_MODEL")
        self.timeout_seconds = timeout_seconds

        if not self.endpoint:
            raise ValueError(
                "External HTTP Assist Client requires a valid endpoint. "
                "Configure it via constructor argument or the EXTERNAL_AI_ENDPOINT env var."
            )
        if not self.model_name:
            raise ValueError(
                "External HTTP Assist Client requires a valid model name. "
                "Configure it via constructor argument or the EXTERNAL_AI_MODEL env var."
            )

        if not self.endpoint.startswith(("http://", "https://")):
            raise ValueError("Endpoint must start with http:// or https://")

    @property
    def name(self) -> str:
        return self.model_name

    def generate(self, *, prompt_payload: Mapping[str, Any], case: Mapping[str, Any]) -> str:
        """
        Sends the prompt payload to the external HTTP endpoint and returns the raw text response.

        Structured output controls applied:
        - stream: false
        - think: false (top-level field for Ollama)
        - options.temperature: 0
        - options.num_predict: conservative token limit
        - format: JSON schema object when provided (for Ollama structured output)
        - No model_path, no adapter_path, no local file loading
        """
        url = self.endpoint.rstrip("/")
        if "/api/" not in url:
            url = f"{url}/api/generate"

        # Use pre-assembled prompt if provided, otherwise fall back to input_payload JSON dump
        prompt_text = prompt_payload.get("prompt") or json.dumps(prompt_payload.get("input_payload", {}), ensure_ascii=False)
        system_text = prompt_payload.get("system_prompt", "")
        json_format = prompt_payload.get("format")

        data: dict[str, Any] = {
            "model": self.model_name,
            "prompt": prompt_text,
            "system": system_text,
            "stream": False,
            "think": False,
            "options": {
                "temperature": 0.0,
                "num_predict": 512,
            },
        }

        if json_format is not None:
            data["format"] = json_format

        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as response:
                res_body = response.read().decode("utf-8")
                res_json = json.loads(res_body)

                # Check Ollama structure: {"response": "..."}
                if "response" in res_json:
                    return str(res_json["response"])
                elif "message" in res_json and isinstance(res_json["message"], dict) and "content" in res_json["message"]:
                    return str(res_json["message"]["content"])
                elif "choices" in res_json and isinstance(res_json["choices"], list) and len(res_json["choices"]) > 0:
                    choice = res_json["choices"][0]
                    if "message" in choice and isinstance(choice["message"], dict) and "content" in choice["message"]:
                        return str(choice["message"]["content"])
                    elif "text" in choice:
                        return str(choice["text"])
                elif "text" in res_json:
                    return str(res_json["text"])

                raise RuntimeError(f"Unexpected response format from external runtime: {res_body}")

        except urllib.error.HTTPError as e:
            # Handle HTTP errors (e.g. 404, 500)
            raise RuntimeError(f"External client HTTP connection failed with status {e.code}: {e.reason}") from e
        except urllib.error.URLError as e:
            # Handle connection refused, timeout, etc.
            if isinstance(e.reason, TimeoutError):
                raise RuntimeError(f"External client request timed out after {self.timeout_seconds} seconds") from e
            raise RuntimeError(f"External client HTTP connection failed: {e.reason}") from e
        except TimeoutError as e:
            raise RuntimeError(f"External client request timed out after {self.timeout_seconds} seconds") from e
        except Exception as e:
            raise RuntimeError(f"External client encountered an unexpected error: {e}") from e


class OllamaHTTPAssistClient(ExternalHTTPAssistClient):
    """
    Subclass/alias of ExternalHTTPAssistClient for Ollama external runtime.
    """
    pass
