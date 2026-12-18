"""Abstract interface for clinical criterion extraction strategies."""

from __future__ import annotations

from abc import ABC, abstractmethod

from clinical_screener.schemas.evaluation import NoteExtraction
from clinical_screener.schemas.note import RedactedNote


class BaseExtractor(ABC):
    """Contract implemented by all criterion extraction strategies."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return a short identifier for the extraction strategy."""

    @abstractmethod
    def extract(self, note: RedactedNote) -> NoteExtraction:
        """Extract EST-01 criteria and verbatim quotes from a redacted note."""
