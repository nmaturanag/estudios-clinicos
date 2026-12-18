"""Simple keyword and regex baseline extractor for EST-01 (R8)."""

from __future__ import annotations

import re

from clinical_screener.extraction.base import BaseExtractor
from clinical_screener.schemas.evaluation import (
    CriterionEvidence,
    CriterionName,
    CriterionStatus,
    NoteExtraction,
)
from clinical_screener.schemas.note import RedactedNote

_AGE_RE = re.compile(r"\b(\d{1,3})\s*años\b", re.IGNORECASE)
_HBA1C_RE = re.compile(
    r"\b(?:hba1c|hemoglobina\s+glicosilada)[^\d%]{0,20}"
    r"(\d{1,2}(?:[.,]\d+)?)\s*%?",
    re.IGNORECASE,
)
_DM2_RE = re.compile(
    r"\b(?:diabetes\s+(?:mellitus\s+)?tipo\s*2|dm\s*2|dm2|e11)\b",
    re.IGNORECASE,
)
_NOTE_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_DIAG_YEARS_RE = re.compile(r"\bhace\s+(\d+)\s*años?\b", re.IGNORECASE)
_DIAG_MONTHS_RE = re.compile(r"\bhace\s+(\d+)\s*mes(?:es)?\b", re.IGNORECASE)
_DIAG_YEAR_RE = re.compile(
    r"\b(?:diagnosticad[ao]|desde|año)\b[^\d]{0,25}(20\d{2}|19\d{2})\b",
    re.IGNORECASE,
)

_EXCLUSION_PATTERNS: dict[CriterionName, re.Pattern[str]] = {
    CriterionName.EMBARAZO: re.compile(
        r"\b(?:embaraz\w*|gestaci[oó]n|gestante)\b",
        re.IGNORECASE,
    ),
    CriterionName.RENAL: re.compile(
        r"\b(?:insuficiencia\s+renal|enfermedad\s+renal\s+cr[oó]nica|"
        r"erc\s*(?:etapa|estadio|g)?\s*[45]|di[aá]lisis)\b",
        re.IGNORECASE,
    ),
    CriterionName.INSULINA: re.compile(
        r"\b(?:insulina|glargina|nph|lispro|aspart)\b",
        re.IGNORECASE,
    ),
    CriterionName.OTRO_ESTUDIO: re.compile(
        r"\b(?:otro\s+estudio|ensayo\s+cl[ií]nico|"
        r"estudio\s+cl[ií]nico|protocolo\s+de\s+investigaci[oó]n)\b",
        re.IGNORECASE,
    ),
}


def _extract_sentence(text: str, start: int, end: int) -> str:
    """Return the verbatim sentence containing the given character span."""
    left = text.rfind(".", 0, start)
    left = max(left, text.rfind("\n", 0, start))
    sentence_start = 0 if left == -1 else left + 1

    right_dot = text.find(".", end)
    right_nl = text.find("\n", end)
    candidates = [pos for pos in (right_dot, right_nl) if pos != -1]
    sentence_end = min(candidates) + 1 if candidates else len(text)

    return text[sentence_start:sentence_end].strip()


class KeywordBaselineExtractor(BaseExtractor):
    """Baseline extractor using naive regex and keyword rules."""

    @property
    def name(self) -> str:
        """Return the baseline strategy identifier."""
        return "keyword_baseline"

    def _extract_age(self, text: str) -> CriterionEvidence:
        """Extract age inclusion criterion (40 to 75 years inclusive)."""
        match = _AGE_RE.search(text)
        if not match:
            return CriterionEvidence(
                criterion=CriterionName.EDAD,
                status=CriterionStatus.SIN_INFO,
            )

        age = int(match.group(1))
        status = (
            CriterionStatus.CUMPLE
            if 40 <= age <= 75
            else CriterionStatus.NO_CUMPLE
        )
        quote = _extract_sentence(text, match.start(), match.end())
        return CriterionEvidence(
            criterion=CriterionName.EDAD,
            status=status,
            quote=quote,
        )

    def _extract_diagnosis(self, text: str) -> CriterionEvidence:
        """Extract T2DM diagnosis duration criterion (>= 1 year)."""
        dm_match = _DM2_RE.search(text)
        if not dm_match:
            return CriterionEvidence(
                criterion=CriterionName.DIAGNOSTICO,
                status=CriterionStatus.SIN_INFO,
            )

        sentence = _extract_sentence(text, dm_match.start(), dm_match.end())
        years_match = _DIAG_YEARS_RE.search(sentence)
        if years_match:
            status = (
                CriterionStatus.CUMPLE
                if int(years_match.group(1)) >= 1
                else CriterionStatus.NO_CUMPLE
            )
            return CriterionEvidence(
                criterion=CriterionName.DIAGNOSTICO,
                status=status,
                quote=sentence,
            )

        months_match = _DIAG_MONTHS_RE.search(sentence)
        if months_match:
            status = (
                CriterionStatus.CUMPLE
                if int(months_match.group(1)) >= 12
                else CriterionStatus.NO_CUMPLE
            )
            return CriterionEvidence(
                criterion=CriterionName.DIAGNOSTICO,
                status=status,
                quote=sentence,
            )

        diag_year_match = _DIAG_YEAR_RE.search(sentence)
        note_year_match = _NOTE_YEAR_RE.search(text)
        if diag_year_match and note_year_match:
            diff = int(note_year_match.group(1)) - int(
                diag_year_match.group(1)
            )
            status = (
                CriterionStatus.CUMPLE
                if diff >= 1
                else CriterionStatus.NO_CUMPLE
            )
            return CriterionEvidence(
                criterion=CriterionName.DIAGNOSTICO,
                status=status,
                quote=sentence,
            )

        return CriterionEvidence(
            criterion=CriterionName.DIAGNOSTICO,
            status=CriterionStatus.SIN_INFO,
            quote=sentence,
        )

    def _extract_hba1c(self, text: str) -> CriterionEvidence:
        """Extract HbA1c inclusion criterion (7.5% to 10.0% inclusive)."""
        match = _HBA1C_RE.search(text)
        if not match:
            return CriterionEvidence(
                criterion=CriterionName.HBA1C,
                status=CriterionStatus.SIN_INFO,
            )

        value = float(match.group(1).replace(",", "."))
        status = (
            CriterionStatus.CUMPLE
            if 7.5 <= value <= 10.0
            else CriterionStatus.NO_CUMPLE
        )
        quote = _extract_sentence(text, match.start(), match.end())
        return CriterionEvidence(
            criterion=CriterionName.HBA1C,
            status=status,
            quote=quote,
        )

    def _extract_exclusion(
        self,
        criterion: CriterionName,
        note: RedactedNote,
    ) -> CriterionEvidence:
        """Extract a single exclusion criterion via keyword presence."""
        if (
            criterion == CriterionName.EMBARAZO
            and note.biological_sex_code == "1"
        ):
            return CriterionEvidence(
                criterion=criterion,
                status=CriterionStatus.NO_APLICA,
            )

        pattern = _EXCLUSION_PATTERNS[criterion]
        match = pattern.search(note.text)
        if not match:
            return CriterionEvidence(
                criterion=criterion,
                status=CriterionStatus.SIN_INFO,
            )

        quote = _extract_sentence(note.text, match.start(), match.end())
        return CriterionEvidence(
            criterion=criterion,
            status=CriterionStatus.CUMPLE,
            quote=quote,
        )

    def extract(self, note: RedactedNote) -> NoteExtraction:
        """Run keyword rules across all seven EST-01 criteria."""
        criteria: dict[CriterionName, CriterionEvidence] = {
            CriterionName.EDAD: self._extract_age(note.text),
            CriterionName.DIAGNOSTICO: self._extract_diagnosis(note.text),
            CriterionName.HBA1C: self._extract_hba1c(note.text),
            CriterionName.EMBARAZO: self._extract_exclusion(
                CriterionName.EMBARAZO, note
            ),
            CriterionName.RENAL: self._extract_exclusion(
                CriterionName.RENAL, note
            ),
            CriterionName.INSULINA: self._extract_exclusion(
                CriterionName.INSULINA, note
            ),
            CriterionName.OTRO_ESTUDIO: self._extract_exclusion(
                CriterionName.OTRO_ESTUDIO, note
            ),
        }
        icd10 = "E11" if _DM2_RE.search(note.text) else None
        return NoteExtraction(
            note_id=note.note_id,
            criteria=criteria,
            icd10_code=icd10,
        )
