import json
from dataclasses import dataclass
from typing import Any

import httpx
import pytest

from core.adapters.ai.llm import (
    LLMConfig,
    LLMError,
    LLMNotConfigured,
    LLMPromptTooLarge,
    OpenAICompatProvider,
    build_provider,
    detect_provider,
    enforce_prompt_budget,
    estimate_tokens,
    resolve_config,
)


@dataclass
class FakeSettings:
    llm_provider: str = "auto"
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_timeout_s: float = 120.0
    llm_temperature: float = 0.4
    llm_max_prompt_chars: int = 120_000
    gemini_model: str = "gemini-2.5-flash"
    gemini_api_key: str = ""


def _config(**overrides: Any) -> LLMConfig:
    base: dict[str, Any] = {
        "provider": "ollama",
        "model": "qwen2.5:3b",
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "timeout_s": 120.0,
        "temperature": 0.4,
        "max_prompt_chars": 120_000,
    }
    base.update(overrides)
    return LLMConfig(**base)


def test_presets_ollama_defaults() -> None:
    config = resolve_config(FakeSettings(), provider="ollama")

    assert config.provider == "ollama"
    assert config.model == "qwen2.5:3b"
    assert config.base_url == "http://localhost:11434/v1"
    assert config.api_key == "ollama"


def test_custom_model_overrides_preset() -> None:
    config = resolve_config(FakeSettings(llm_model="qwen2.5:7b"), provider="ollama")

    assert config.model == "qwen2.5:7b"


def test_auto_prefers_ollama() -> None:
    provider = detect_provider(probe=lambda url: "11434" in url)

    assert provider == "ollama"


def test_auto_falls_to_lmstudio() -> None:
    provider = detect_provider(probe=lambda url: "1234" in url)

    assert provider == "lmstudio"


def test_auto_none_without_local_even_with_cloud_key() -> None:
    settings = FakeSettings(gemini_api_key="qualquer-chave")

    provider = detect_provider(settings, probe=lambda url: False)

    assert provider == "none"
    assert provider not in {"gemini", "groq", "openrouter", "openai"}


def test_explicit_none_resolves_without_network() -> None:
    config = resolve_config(FakeSettings(), provider="none")

    assert config.provider == "none"


def test_unknown_provider_raises() -> None:
    with pytest.raises(LLMNotConfigured, match="desconhecido"):
        build_provider(_config(provider="provider-inexistente"))


def test_prompt_budget_raises() -> None:
    config = _config(max_prompt_chars=10)

    with pytest.raises(LLMPromptTooLarge):
        enforce_prompt_budget(config, "12345678901")


def test_estimate_tokens() -> None:
    assert estimate_tokens("a" * 40) == 10
    assert estimate_tokens("") == 1


def test_openai_compat_parses_content() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"video_summary": "ok"}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatProvider(_config(), client=client)

    text = provider.generate_json(system_prompt="sys", user_prompt="user")

    assert text == '{"video_summary": "ok"}'
    assert seen[0].url.path.endswith("/chat/completions")
    payload = json.loads(seen[0].content)
    assert payload["model"] == "qwen2.5:3b"
    assert payload["messages"][0]["role"] == "system"


def test_openai_compat_retries_without_response_format() -> None:
    payloads: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        payloads.append(payload)
        if "response_format" in payload:
            return httpx.Response(400, json={"error": "unsupported"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatProvider(_config(), client=client)

    assert provider.generate_json(system_prompt="sys", user_prompt="user") == "{}"
    assert len(payloads) == 2
    assert "response_format" not in payloads[1]


def test_openai_compat_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatProvider(_config(), client=client)

    with pytest.raises(LLMError, match="HTTP 500"):
        provider.generate_json(system_prompt="sys", user_prompt="user")


def test_gemini_requires_key() -> None:
    with pytest.raises(LLMNotConfigured, match="GEMINI_API_KEY"):
        build_provider(LLMConfig(provider="gemini", model="gemini-2.5-flash", api_key=None))
