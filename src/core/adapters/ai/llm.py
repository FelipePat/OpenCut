"""Providers LLM free-first: local por padrão, free-tier opcional.

Nenhum provider aqui exige pagamento. O caminho padrão é Ollama/LM Studio
local; Gemini/Groq/OpenRouter só são usados quando escolhidos explicitamente
via ``OPENCUT_LLM_PROVIDER``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

logger = logging.getLogger(__name__)

LOCAL_PROBE_TIMEOUT_S = 0.5


class LLMError(RuntimeError):
    """Erro base de provider LLM."""


class LLMNotConfigured(LLMError):
    """Nenhum provider LLM disponível/configurado."""


class LLMPromptTooLarge(LLMError):
    """Prompt acima do limite configurado."""


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    base_url: str | None = None
    api_key: str | None = None
    timeout_s: float = 120.0
    temperature: float = 0.4
    max_prompt_chars: int = 120_000


class LLMProvider(Protocol):
    config: LLMConfig

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> str: ...


PRESETS: dict[str, dict[str, str]] = {
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5:3b",
        "api_key": "ollama",
    },
    "lmstudio": {
        "base_url": "http://localhost:1234/v1",
        "model": "local-model",
        "api_key": "lmstudio",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
    },
    "gemini": {
        "model": "gemini-2.5-flash",
    },
}

LOCAL_PROVIDERS = ("ollama", "lmstudio")
CLOUD_PROVIDERS = ("groq", "openrouter", "gemini", "openai")


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def enforce_prompt_budget(config: LLMConfig, *texts: str) -> int:
    total = sum(len(text) for text in texts)
    if total > config.max_prompt_chars:
        raise LLMPromptTooLarge(
            f"Prompt com {total} caracteres excede OPENCUT_LLM_MAX_PROMPT_CHARS="
            f"{config.max_prompt_chars}. Reduza as janelas ou aumente o limite."
        )
    return total


def _settings() -> Any:
    from core.config import get_settings

    return get_settings()


def _http_probe(url: str, timeout_s: float = LOCAL_PROBE_TIMEOUT_S) -> bool:
    """Disponível só se resposta HTTP 2xx/3xx. NÃO contar 404 como provider."""
    try:
        status = httpx.get(url, timeout=timeout_s).status_code
        return 200 <= status < 400
    except Exception:
        return False


def detect_provider(
    settings: Any = None,
    probe: Callable[[str], bool] | None = None,
) -> str:
    """Detecta só providers que rodam sem chave extra (Ollama, LM Studio)."""
    del settings  # mantido na assinatura para simetria com resolve_config
    probe = probe or _http_probe
    if probe(f"{PRESETS['ollama']['base_url'].rstrip('/')}/models"):
        return "ollama"
    if probe(f"{PRESETS['lmstudio']['base_url'].rstrip('/')}/models"):
        return "lmstudio"
    return "none"


def resolve_config(
    settings: Any = None,
    provider: str | None = None,
    model_override: str | None = None,
) -> LLMConfig:
    settings = settings or _settings()
    name = (provider or settings.llm_provider or "auto").strip().lower()
    if name == "auto":
        name = detect_provider(settings)

    preset = PRESETS.get(name, {})
    base_url = settings.llm_base_url or preset.get("base_url")
    if name == "gemini":
        model = (
            settings.llm_model
            or model_override
            or settings.gemini_model
            or preset.get("model")
            or ""
        )
    else:
        model = settings.llm_model or preset.get("model") or ""

    api_key = settings.llm_api_key or preset.get("api_key") or ""
    if name == "gemini" and not api_key:
        api_key = settings.gemini_api_key or ""

    return LLMConfig(
        provider=name,
        model=model,
        base_url=base_url,
        api_key=api_key or None,
        timeout_s=settings.llm_timeout_s,
        temperature=settings.llm_temperature,
        max_prompt_chars=settings.llm_max_prompt_chars,
    )


class OpenAICompatProvider:
    """Cliente para qualquer endpoint OpenAI-compatible (Ollama, LM Studio, Groq...)."""

    def __init__(self, config: LLMConfig, client: httpx.Client | None = None) -> None:
        if not config.base_url:
            raise LLMNotConfigured(f"Provider {config.provider!r} sem base_url configurado.")
        self.config = config
        self._base_url = config.base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=config.timeout_s)

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> str:
        del schema  # no MVP o schema já vai embutido no prompt
        prompt_chars = enforce_prompt_budget(self.config, system_prompt, user_prompt)
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.config.temperature,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {self.config.api_key or 'none'}"}
        url = f"{self._base_url}/chat/completions"

        response = self._client.post(url, json=payload, headers=headers)
        if response.status_code in {400, 404, 422, 501}:
            # Servidores antigos podem não aceitar response_format.
            payload.pop("response_format", None)
            response = self._client.post(url, json=payload, headers=headers)
        if response.status_code >= 400:
            raise LLMError(
                f"{self.config.provider} HTTP {response.status_code}: {response.text[:300]}"
            )
        logger.debug("LLM respondeu com %d chars de prompt", prompt_chars)
        return self._extract_content(response.json())

    @staticmethod
    def _extract_content(data: Any) -> str:
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Resposta OpenAI-compatible sem choices[0].message.content") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Provider retornou conteúdo vazio.")
        return content.strip()


class GeminiProvider:
    """Gemini via google-genai (free tier do AI Studio)."""

    def __init__(self, config: LLMConfig) -> None:
        if not config.api_key:
            raise LLMNotConfigured(
                "Gemini sem chave. Defina GEMINI_API_KEY (free tier do AI Studio) "
                "ou use OPENCUT_LLM_PROVIDER=ollama."
            )
        self.config = config

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> str:
        enforce_prompt_budget(self.config, system_prompt, user_prompt)
        try:
            from google import genai  # type: ignore
        except Exception as exc:  # pragma: no cover - dependência já declarada
            raise LLMError("google-genai não instalado. Rode `uv sync`.") from exc

        client = genai.Client(api_key=self.config.api_key or "")
        config = _gemini_generate_config(genai, schema, system_prompt, self.config.temperature)
        try:
            response = client.models.generate_content(
                model=self.config.model,
                contents=user_prompt,
                config=config,
            )
        except Exception as exc:
            raise LLMError(f"Falha no Gemini ({self.config.model}): {exc}") from exc

        text = _gemini_extract_text(response)
        if not text:
            raise LLMError("Gemini retornou resposta vazia.")
        return text


def _gemini_generate_config(
    genai_module: Any,
    schema: dict[str, Any] | None,
    system_prompt: str,
    temperature: float,
) -> Any:
    types_mod = getattr(genai_module, "types", None)
    config_kwargs: dict[str, Any] = {
        "response_mime_type": "application/json",
        "system_instruction": system_prompt,
        "temperature": temperature,
    }
    if schema:
        config_kwargs["response_json_schema"] = schema

    if types_mod is not None and hasattr(types_mod, "GenerateContentConfig"):
        try:
            return types_mod.GenerateContentConfig(**config_kwargs)
        except Exception:
            fallback = dict(config_kwargs)
            fallback.pop("response_json_schema", None)
            try:
                return types_mod.GenerateContentConfig(**fallback)
            except Exception:
                return fallback
    return config_kwargs


def _gemini_extract_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    try:
        candidates = getattr(response, "candidates", None) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            parts = getattr(content, "parts", None) or []
            texts = [part.text for part in parts if isinstance(getattr(part, "text", None), str)]
            if texts:
                return "\n".join(texts).strip()
    except Exception:
        pass

    try:
        return str(response).strip()
    except Exception:
        return ""


def build_provider(config: LLMConfig) -> LLMProvider:
    if config.provider == "gemini":
        return GeminiProvider(config)
    if config.provider in {"ollama", "lmstudio", "groq", "openrouter", "openai"}:
        return OpenAICompatProvider(config)
    if config.provider == "none":
        raise LLMNotConfigured(
            "Nenhum LLM local detectado; usando curadoria heurística. "
            "Defina OPENCUT_LLM_PROVIDER=ollama (com Ollama de pé) para usar LLM."
        )
    raise LLMNotConfigured(f"Provider LLM desconhecido: {config.provider!r}")


def build_provider_from_settings(
    settings: Any = None,
    *,
    provider: str | None = None,
    model_override: str | None = None,
) -> LLMProvider:
    config = resolve_config(settings, provider=provider, model_override=model_override)
    return build_provider(config)
