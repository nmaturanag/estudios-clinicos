"""Verbatim quote verification against redacted clinical notes (R3 / CA2)."""

from __future__ import annotations

import re

from clinical_screener.schemas.evaluation import (
    CriterionEvidence,
    CriterionName,
    CriterionStatus,
    NoteExtraction,
)
from clinical_screener.schemas.note import RedactedNote

_WRAPPER_CHARS = " \t\n\r\"'«»“”"
_EVIDENCE_REQUIRED = frozenset(
    {CriterionStatus.CUMPLE, CriterionStatus.NO_CUMPLE}
)


def _strip_quote_wrappers(quote: str) -> str:
    """Remove surrounding whitespace and quotation marks from a quote."""
    return quote.strip(_WRAPPER_CHARS)


def _find_verbatim_span(
    text: str,
    quote: str,
    *,
    allow_case_insensitive: bool = True,
) -> str | None:
    """Return the exact substring from text matching quote, or None."""
    cleaned = _strip_quote_wrappers(quote)
    if not cleaned:
        return None

    if cleaned in text:
        return cleaned

    if not allow_case_insensitive:
        return None

    # Recover exact original casing/spacing without altering text meaning
    parts = [re.escape(token) for token in cleaned.split()]
    if not parts:
        return None
    pattern = re.compile(r"\s+".join(parts), flags=re.IGNORECASE)
    match = pattern.search(text)
    return text[match.start() : match.end()] if match else None


class QuoteVerifier:
    """Validates that every extracted quote appears literally in the note."""

    def __init__(self, *, allow_case_insensitive: bool = True) -> None:
        """Initialize the verifier with case-matching configuration."""
        self._allow_case_insensitive = allow_case_insensitive

    def verify_criterion(
        self,
        evidence: CriterionEvidence,
        note_text: str,
    ) -> CriterionEvidence:
        """Verify a single criterion quote and downgrade unverified claims."""
        raw_quote = evidence.quote
        matched = (
            _find_verbatim_span(
                note_text,
                raw_quote,
                allow_case_insensitive=self._allow_case_insensitive,
            )
            if raw_quote
            else None
        )

        if evidence.status in _EVIDENCE_REQUIRED:
            if matched is not None:
                return CriterionEvidence(
                    criterion=evidence.criterion,
                    status=evidence.status,
                    quote=matched,
                    quote_verified=True,
                )
            return CriterionEvidence(
                criterion=evidence.criterion,
                status=CriterionStatus.SIN_INFO,
                quote=None,
                quote_verified=False,
            )

        # For SIN_INFO or NO_APLICA, keep quote only if literally verified
        if raw_quote and matched is None:
            return CriterionEvidence(
                criterion=evidence.criterion,
                status=CriterionStatus.SIN_INFO,
                quote=None,
                quote_verified=False,
            )

        return CriterionEvidence(
            criterion=evidence.criterion,
            status=evidence.status,
            quote=matched,
            quote_verified=True,
        )

    def verify(
        self,
        extraction: NoteExtraction,
        note: RedactedNote,
    ) -> NoteExtraction:
        """Verify all criteria in a NoteExtraction against its RedactedNote."""
        verified: dict[CriterionName, CriterionEvidence] = {}

        for criterion in CriterionName:
            evidence = extraction.criteria.get(criterion)
            if evidence is None:
                verified[criterion] = CriterionEvidence(
                    criterion=criterion,
                    status=CriterionStatus.SIN_INFO,
                    quote=None,
                    quote_verified=False,
                )
            else:
                verified[criterion] = self.verify_criterion(
                    evidence,
                    note.text,
                )

        return NoteExtraction(
            note_id=extraction.note_id,
            criteria=verified,
            icd10_code=extraction.icd10_code,
            prompt_tokens=extraction.prompt_tokens,
            completion_tokens=extraction.completion_tokens,
        )
