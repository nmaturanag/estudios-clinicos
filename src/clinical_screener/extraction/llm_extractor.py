"""LLM-backed criterion extractor with structured JSON validation."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from clinical_screener.extraction.base import BaseExtractor
from clinical_screener.extraction.prompts import (
    SYSTEM_PROMPT,
    build_user_prompt,
)
from clinical_screener.llm.base import BaseLLMClient
from clinical_screener.schemas.evaluation import (
    CriterionEvidence,
    CriterionName,
    CriterionStatus,
    NoteExtraction,
)
from clinical_screener.schemas.note import RedactedNote

_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*(.*?)\s*```\s*$",
    re.DOTALL | re.IGNORECASE,
)


class _LLMCriterionPayload(BaseModel):
    """Schema for a single criterion item returned by the LLM."""

    model_config = ConfigDict(extra="ignore")

    status: CriterionStatus = CriterionStatus.SIN_INFO
    quote: str | None = None


class _LLMExtractionPayload(BaseModel):
    """Schema for the full JSON response returned by the LLM."""

    model_config = ConfigDict(extra="ignore")

    icd10_code: str | None = None
    criteria: dict[str, _LLMCriterionPayload] = Field(default_factory=dict)


def _strip_json_fences(raw_text: str) -> str:
    """Extract raw JSON text from optional Markdown code fences."""
    cleaned = raw_text.strip()
    match = _CODE_FENCE_RE.match(cleaned)
    if match:
        return match.group(1).strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _fallback_criteria() -> dict[CriterionName, CriterionEvidence]:
    """Build an all-SIN_INFO criteria map when parsing fails."""
    return {
        criterion: CriterionEvidence(
            criterion=criterion,
            status=CriterionStatus.SIN_INFO,
            quote=None,
        )
        for criterion in CriterionName
    }


class LLMExtractor(BaseExtractor):
    """Extracts EST-01 criteria using any BaseLLMClient implementation."""

    def __init__(
        self,
        client: BaseLLMClient,
        strategy_name: str = "llm_extractor",
        system_prompt: str = SYSTEM_PROMPT,
    ) -> None:
        """Initialize the extractor with an LLM client and system prompt."""
        self._client = client
        self._name = strategy_name
        self._system_prompt = system_prompt

    @property
    def name(self) -> str:
        """Return the extractor strategy identifier."""
        return self._name

    def _parse_payload(self, raw_content: str) -> _LLMExtractionPayload | None:
        """Parse and validate raw LLM JSON content into a typed payload."""
        json_text = _strip_json_fences(raw_content)
        try:
            data = json.loads(json_text)
            return _LLMExtractionPayload.model_validate(data)
        except (json.JSONDecodeError, ValidationError):
            return None

    def extract(self, note: RedactedNote) -> NoteExtraction:
        """Query the LLM with a redacted note and return NoteExtraction."""
        user_prompt = build_user_prompt(note)
        response = self._client.complete_json(
            system_prompt=self._system_prompt,
            user_prompt=user_prompt,
        )
        payload = self._parse_payload(response.content)

        if payload is None:
            return NoteExtraction(
                note_id=note.note_id,
                criteria=_fallback_criteria(),
                icd10_code=None,
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens,
            )

        criteria: dict[CriterionName, CriterionEvidence] = {}
        for criterion in CriterionName:
            item = payload.criteria.get(criterion.value)
            if item is None:
                criteria[criterion] = CriterionEvidence(
                    criterion=criterion,
                    status=CriterionStatus.SIN_INFO,
                    quote=None,
                )
            else:
                criteria[criterion] = CriterionEvidence(
                    criterion=criterion,
                    status=item.status,
                    quote=item.quote,
                )

        return NoteExtraction(
            note_id=note.note_id,
            criteria=criteria,
            icd10_code=payload.icd10_code,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
        )
