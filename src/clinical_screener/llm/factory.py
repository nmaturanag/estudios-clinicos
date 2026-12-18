"""Factory for instantiating the configured LLM client."""

from __future__ import annotations

from clinical_screener.config import Settings
from clinical_screener.llm.base import BaseLLMClient
from clinical_screener.llm.mock_client import MockLLMClient
from clinical_screener.llm.openai_compat import OpenAICompatClient

_PLACEHOLDER_KEYS = frozenset({"", "gsk_your_groq_api_key_here"})


def create_llm_client(settings: Settings | None = None) -> BaseLLMClient:
    """Create a BaseLLMClient instance from application settings."""
    cfg = settings or Settings()
    provider = cfg.llm_provider.strip().lower()

    if provider == "mock":
        return MockLLMClient(model=cfg.llm_model)

    if provider != "ollama" and cfg.llm_api_key.strip() in _PLACEHOLDER_KEYS:
        raise ValueError(
            f"Missing LLM_API_KEY for provider '{provider}'. "
            "Copy .env.example to .env and set your API key."
        )

    return OpenAICompatClient(
        base_url=cfg.llm_base_url,
        api_key=cfg.llm_api_key,
        model=cfg.llm_model,
        temperature=cfg.llm_temperature,
        timeout_seconds=cfg.llm_timeout_seconds,
    )
