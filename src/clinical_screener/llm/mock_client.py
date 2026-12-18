"""Deterministic mock LLM client for offline unit and integration tests."""

from __future__ import annotations

from collections.abc import Callable

from clinical_screener.llm.base import BaseLLMClient, LLMResponse


class MockLLMClient(BaseLLMClient):
    """Returns canned or callable-generated JSON responses without network."""

    def __init__(
        self,
        response: str | Callable[[str, str], str] = "{}",
        model: str = "mock-llm",
    ) -> None:
        """Initialize the mock with a static JSON string or responder fn."""
        self._response = response
        self._model = model
        self.calls: list[tuple[str, str]] = []

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResponse:
        """Record the prompt pair and return the configured JSON payload."""
        self.calls.append((system_prompt, user_prompt))
        content = (
            self._response(system_prompt, user_prompt)
            if callable(self._response)
            else self._response
        )
        return LLMResponse(content=content, model=self._model)
