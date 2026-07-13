from __future__ import annotations

import base64
from typing import Literal, Protocol
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings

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
        image_mime_type: str | None = None,
        api_key: str | None = None,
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
        image_mime_type: str | None = None,
        api_key: str | None = None,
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
        _ = (mode, model_path, image_mime_type, api_key)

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


class DeepSeekProvider:
    """Wraps DeepSeek's OpenAI-compatible `/chat/completions` HTTP contract.

    Text-only: DeepSeek's hosted API has no vision endpoint, and pixel egress to
    a third party is forbidden by design (see `.agent_ops/mode3_host_api/CONTEXT.md`
    §2-3), so any `image_bytes` payload is refused outright before any other check.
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
        image_mime_type: str | None = None,
        api_key: str | None = None,
    ) -> str:
        if image_bytes is not None:
            raise RuntimeError("DeepSeekProvider does not accept image input.")

        settings = get_settings()
        api_key = api_key or settings.deepseek_api_key
        if not api_key:
            raise RuntimeError("DeepSeek API key is not configured.")

        _validate_allowlisted_host(url, settings.ai_egress_allowed_hosts, "DeepSeek")

        # LOCAL_AI_MODEL_PATH is config-only in this task, mirroring OllamaProvider.
        _ = (mode, model_path, image_mime_type)

        payload: dict[str, object] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
        }

        response = httpx.post(
            f"{url.rstrip('/')}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_ms / 1000.0,
        )
        response.raise_for_status()
        data = response.json()
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise RuntimeError("DeepSeek response missing 'choices'.")
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise RuntimeError("DeepSeek response missing string message content.")
        return content


class GeminiProvider:
    """Wraps Gemini's native `generateContent` HTTP contract.

    We call Gemini directly instead of the OpenAI-compat layer because the
    official docs recommend the native API when we are not already bound to
    OpenAI SDKs. This path supports both text-only and image-understanding
    requests while keeping the repo's existing JSON parsing gates in place.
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
        image_mime_type: str | None = None,
        api_key: str | None = None,
    ) -> str:
        settings = get_settings()
        api_key = api_key or settings.gemini_api_key
        if not api_key:
            raise RuntimeError("Gemini API key is not configured.")

        _validate_allowlisted_host(url, settings.ai_egress_allowed_hosts, "Gemini")

        # LOCAL_AI_MODEL_PATH is config-only in this task, mirroring the other providers.
        _ = (mode, model_path)

        parts: list[dict[str, object]] = [{"text": prompt}]
        if image_bytes is not None:
            mime_type = (image_mime_type or "").strip() or "image/jpeg"
            parts.append(
                {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                }
            )

        payload: dict[str, object] = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }

        response = httpx.post(
            f"{url.rstrip('/')}/models/{model}:generateContent",
            json=payload,
            headers={"x-goog-api-key": api_key},
            timeout=timeout_ms / 1000.0,
        )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
            raise RuntimeError("Gemini response missing 'candidates'.")
        candidate = candidates[0]
        content = candidate.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list) or not parts:
            raise RuntimeError("Gemini response missing content parts.")
        text_chunks = [
            part.get("text")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        if not text_chunks:
            raise RuntimeError("Gemini response missing text content.")
        return "\n".join(text_chunks)


class GLMProvider:
    """Wraps Z.AI OpenAI-compatible `/chat/completions` for GLM vision models.

    Official GLM-4.6V docs use `https://api.z.ai/api/paas/v4/chat/completions`
    with Bearer auth and multimodal `content` parts (text + image_url).
    Image bytes are sent as a data-URL when present; text-only is also supported.
    Key material is read only from settings (ZAI_API_KEY); never hard-coded.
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
        image_mime_type: str | None = None,
        api_key: str | None = None,
    ) -> str:
        settings = get_settings()
        api_key = api_key or settings.zai_api_key
        if not api_key:
            raise RuntimeError("Z.AI API key is not configured.")

        _validate_allowlisted_host(url, settings.ai_egress_allowed_hosts, "GLM")

        # LOCAL_AI_MODEL_PATH is config-only; reserved for external launcher paths.
        _ = (mode, model_path)

        content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
        if image_bytes is not None:
            mime_type = (image_mime_type or "").strip() or "image/jpeg"
            data_url = (
                f"data:{mime_type};base64,"
                f"{base64.b64encode(image_bytes).decode('ascii')}"
            )
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": data_url},
                }
            )

        payload: dict[str, object] = {
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "stream": False,
            "temperature": 0.0,
        }

        response = httpx.post(
            f"{url.rstrip('/')}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_ms / 1000.0,
        )
        response.raise_for_status()
        data = response.json()
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise RuntimeError("GLM response missing 'choices'.")
        message = choices[0].get("message")
        raw_content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(raw_content, str):
            raise RuntimeError("GLM response missing string message content.")
        return raw_content


def _parse_allowed_hosts(raw: str) -> set[str]:
    return {host.strip().lower() for host in raw.split(",") if host.strip()}


def _validate_allowlisted_host(url: str, raw_allowed_hosts: str, provider_label: str) -> None:
    host = urlsplit(url).hostname
    if host is None or host.lower() not in _parse_allowed_hosts(raw_allowed_hosts):
        raise RuntimeError(f"{provider_label} egress host is not in the configured allowlist.")


_PROVIDERS: dict[str, ProviderClient] = {
    "ollama": OllamaProvider(),
    "deepseek": DeepSeekProvider(),
    "gemini": GeminiProvider(),
    "glm": GLMProvider(),
}


def get_provider_client(provider_name: str) -> ProviderClient:
    client = _PROVIDERS.get(provider_name)
    if client is None:
        raise ValueError(f"Unsupported AI provider: {provider_name!r}")
    return client
