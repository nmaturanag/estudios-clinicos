"""NER-based redactor for detecting personal names in clinical notes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from clinical_screener.schemas.note import PiiEntityType, PiiMatch

DEFAULT_CLINICAL_ALLOWLIST: frozenset[str] = frozenset(
    {
        "antecedentes",
        "diabetes",
        "diagnóstico",
        "dm2",
        "erc",
        "est-01",
        "examen",
        "hba1c",
        "insulina",
        "laboratorio",
        "metformina",
        "paciente",
        "peso",
        "plan",
        "tratamiento",
    }
)


class NerRedactor:
    """Detects person names using a local spaCy Spanish NER model."""

    def __init__(
        self,
        model_name: str = "es_core_news_md",
        allowlist: frozenset[str] = DEFAULT_CLINICAL_ALLOWLIST,
        nlp: Callable[[str], Any] | None = None,
    ) -> None:
        """Initialize the NER redactor with a spaCy model or callable."""
        self._model_name = model_name
        self._allowlist = frozenset(term.lower() for term in allowlist)
        self._nlp = nlp

    def _get_nlp(self) -> Callable[[str], Any]:
        """Lazily load and return the configured spaCy pipeline."""
        if self._nlp is None:
            import spacy

            self._nlp = spacy.load(self._model_name)
        return self._nlp

    def find_matches(self, text: str) -> list[PiiMatch]:
        """Return person-name PII matches detected by the NER model."""
        doc = self._get_nlp()(text)
        matches: list[PiiMatch] = []

        for ent in doc.ents:
            if ent.label_ not in {"PER", "PERSON"}:
                continue
            normalized = ent.text.strip().lower()
            if not normalized or normalized in self._allowlist:
                continue
            matches.append(
                PiiMatch(
                    entity_type=PiiEntityType.PERSON,
                    start=ent.start_char,
                    end=ent.end_char,
                    placeholder=f"[{PiiEntityType.PERSON.value}]",
                    source="ner",
                )
            )

        return matches
