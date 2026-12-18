"""OpenAI-compatible LLM client supporting Ollama, Groq, and Gemini."""

from __future__ import annotations

from typing import Any

from openai import OpenAI

from clinical_screener.llm.base import BaseLLMClient, LLMResponse


class OpenAICompatClient(BaseLLMClient):
    """Calls any OpenAI-compatible chat completions endpoint in JSON mode."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.0,
        timeout_seconds: float = 120.0,
        use_json_mode: bool = True,
    ) -> None:
        """Initialize the OpenAI SDK client with provider credentials."""
        self._model = model
        self._temperature = temperature
        self._use_json_mode = use_json_mode
        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout_seconds,
        )

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResponse:
        """Send a chat completion request expecting a JSON string response."""
        kwargs: dict[str, Any] = {
            "model": self._model,
            "temperature": self._temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self._use_json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = self._client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content or "{}"
        usage = response.usage

        return LLMResponse(
            content=content,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            model=response.model or self._model,
        )
