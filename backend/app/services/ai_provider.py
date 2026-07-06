from __future__ import annotations

import base64
from typing import Literal, Protocol

import httpx

LocalAIMode = Literal["disabled", "local_demo", "internal_server"]


class ProviderClient(Protocol):
    """Seam between the text/vision gateways and a concrete AI backend.

    Both the category-suggestion gateway and the vision gateway call
    `generate(...)` the same way; only the concrete provider (Ollama today,
    a hosted provider later) differs in how it talks to the backend over
    the wire. Swapping providers means adding a new class here, never
    touching the gateways or their fail-closed/PII gates.
    """

    def generate(
        self,
        *,
        prompt: str,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
        image_bytes: bytes | None = None,
    ) -> str:
        """Return raw model output text for the given prompt (and optional image)."""


class OllamaProvider:
    """Wraps Ollama's `/api/generate` HTTP contract.

    This is the exact request shape the text-category and vision gateways
    built inline before M3.1; it is only relocated here, not changed.
    """

    def generate(
        self,
        *,
        prompt: str,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
        image_bytes: bytes | None = None,
    ) -> str:
        payload: dict[str, object] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.0},
        }
        if image_bytes is not None:
            payload["images"] = [base64.b64encode(image_bytes).decode("ascii")]

        # LOCAL_AI_MODEL_PATH is config-only in this task. It is reserved for a
        # future external launcher path and is never loaded from this repo here.
        _ = (mode, model_path)

        response = httpx.post(
            f"{url.rstrip('/')}/api/generate",
            json=payload,
            timeout=timeout_ms / 1000.0,
        )
        response.raise_for_status()
        data = response.json()
        raw_output = data.get("response")
        if not isinstance(raw_output, str):
            raise RuntimeError("AI provider response missing string 'response' field.")
        return raw_output


_PROVIDERS: dict[str, ProviderClient] = {"ollama": OllamaProvider()}


def get_provider_client(provider_name: str) -> ProviderClient:
    client = _PROVIDERS.get(provider_name)
    if client is None:
        raise ValueError(f"Unsupported AI provider: {provider_name!r}")
    return client
