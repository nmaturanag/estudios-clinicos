"""End-to-end screening pipeline orchestrating privacy, extraction, rules."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from clinical_screener.extraction.base import BaseExtractor
from clinical_screener.postprocessing.alert_builder import AlertBuilder
from clinical_screener.postprocessing.decision_engine import DecisionEngine
from clinical_screener.postprocessing.quote_verifier import QuoteVerifier
from clinical_screener.privacy.redactor import PiiRedactor
from clinical_screener.schemas.alert import PhysicianAlert
from clinical_screener.schemas.evaluation import (
    NoteExtraction,
    PatientDecision,
)
from clinical_screener.schemas.note import RawNote, RedactedNote


class ScreeningResult(BaseModel):
    """Complete output of screening a single clinical note."""

    model_config = ConfigDict(frozen=True)

    extractor_name: str
    redacted_note: RedactedNote
    verified_extraction: NoteExtraction
    decision: PatientDecision
    alert: PhysicianAlert | None = None


class ScreeningPipeline:
    """Orchestrates PII redaction, extraction, verification, and alerting."""

    def __init__(
        self,
        extractor: BaseExtractor,
        redactor: PiiRedactor | None = None,
        quote_verifier: QuoteVerifier | None = None,
        decision_engine: DecisionEngine | None = None,
        alert_builder: AlertBuilder | None = None,
    ) -> None:
        """Initialize the pipeline with its extraction and rule components."""
        self._extractor = extractor
        self._redactor = redactor or PiiRedactor()
        self._verifier = quote_verifier or QuoteVerifier()
        self._engine = decision_engine or DecisionEngine()
        self._alerts = alert_builder or AlertBuilder()

    def redact_notes(self, notes: Sequence[RawNote]) -> list[RedactedNote]:
        """Redact PII locally for a sequence of raw clinical notes."""
        return [self._redactor.redact(note) for note in notes]

    def screen_redacted(self, note: RedactedNote) -> ScreeningResult:
        """Run extraction, quote verification, decision, and alert on a note."""
        raw_extraction = self._extractor.extract(note)
        verified = self._verifier.verify(raw_extraction, note)
        decision = self._engine.evaluate(verified, note)

        alert = (
            self._alerts.build(decision, physician_id=note.physician_id)
            if self._alerts.should_alert(decision)
            else None
        )

        return ScreeningResult(
            extractor_name=self._extractor.name,
            redacted_note=note,
            verified_extraction=verified,
            decision=decision,
            alert=alert,
        )

    def screen_note(self, note: RawNote) -> ScreeningResult:
        """Redact a single RawNote and run the full screening pipeline."""
        redacted = self._redactor.redact(note)
        return self.screen_redacted(redacted)

    def screen_batch(
        self,
        notes: Sequence[RawNote],
    ) -> list[ScreeningResult]:
        """Redact all notes first, then screen each redacted note."""
        redacted_notes = self.redact_notes(notes)
        return [self.screen_redacted(note) for note in redacted_notes]
