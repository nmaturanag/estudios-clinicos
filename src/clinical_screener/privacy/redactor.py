"""Combined local PII redaction pipeline (regex + NER)."""

from __future__ import annotations

from clinical_screener.privacy.ner_redactor import NerRedactor
from clinical_screener.privacy.regex_redactor import RegexRedactor
from clinical_screener.schemas.note import PiiMatch, RawNote, RedactedNote

_SOURCE_PRIORITY: dict[str, int] = {"regex": 0, "ner": 1}


def _resolve_overlaps(matches: list[PiiMatch]) -> list[PiiMatch]:
    """Resolve overlapping PII spans preferring regex and longer matches."""
    ordered = sorted(
        matches,
        key=lambda m: (
            m.start,
            -(m.end - m.start),
            _SOURCE_PRIORITY.get(m.source, 99),
        ),
    )

    resolved: list[PiiMatch] = []
    last_end = -1
    for match in ordered:
        if match.start < last_end:
            continue
        resolved.append(match)
        last_end = match.end
    return resolved


def _apply_redactions(text: str, matches: list[PiiMatch]) -> str:
    """Replace non-overlapping PII spans with their typed placeholders."""
    if not matches:
        return text

    chunks: list[str] = []
    cursor = 0
    for match in matches:
        chunks.append(text[cursor : match.start])
        chunks.append(match.placeholder)
        cursor = match.end
    chunks.append(text[cursor:])
    return "".join(chunks)


class PiiRedactor:
    """Orchestrates regex and NER redactors to produce a RedactedNote."""

    def __init__(
        self,
        regex_redactor: RegexRedactor | None = None,
        ner_redactor: NerRedactor | None = None,
        use_ner: bool = True,
    ) -> None:
        """Initialize the combined redactor with regex and optional NER."""
        self._regex = regex_redactor or RegexRedactor()
        self._ner = (ner_redactor or NerRedactor()) if use_ner else None

    def redact(self, note: RawNote) -> RedactedNote:
        """Redact structured and name-based PII from a RawNote."""
        matches = self._regex.find_matches(note.text)
        if self._ner is not None:
            matches.extend(self._ner.find_matches(note.text))

        resolved = _resolve_overlaps(matches)
        redacted_text = _apply_redactions(note.text, resolved)

        return RedactedNote(
            note_id=note.note_id,
            patient_id=note.patient_id,
            text=redacted_text,
            id_type_code=note.id_type_code,
            biological_sex_code=note.biological_sex_code,
            physician_id=note.physician_id,
            redactions=tuple(resolved),
        )
