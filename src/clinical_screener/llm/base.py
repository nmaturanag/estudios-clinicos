"""Abstract client interface and response model for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResponse:
    """Raw JSON completion payload and token usage returned by an LLM."""

    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""


class BaseLLMClient(ABC):
    """Contract implemented by all local, external, and mock LLM clients."""

    @abstractmethod
    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResponse:
        """Request a JSON-formatted completion from the underlying model."""
