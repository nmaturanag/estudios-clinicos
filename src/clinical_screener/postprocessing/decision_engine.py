"""Deterministic eligibility decision engine for EST-01 (R1, R4, R5)."""

from __future__ import annotations

from clinical_screener.schemas.evaluation import (
    EXCLUSION_CRITERIA,
    INCLUSION_CRITERIA,
    CriterionEvidence,
    CriterionName,
    CriterionStatus,
    EligibilityResult,
    NoteExtraction,
    PatientDecision,
)
from clinical_screener.schemas.note import RedactedNote

T2DM_ICD10_CODE = "E11"
MALE_SEX_CODE = "1"
_EXCLUSION_CLEAR = frozenset(
    {CriterionStatus.NO_CUMPLE, CriterionStatus.NO_APLICA}
)


class DecisionEngine:
    """Evaluates verified criteria into a patient-level eligibility result."""

    def _normalize_criteria(
        self,
        extraction: NoteExtraction,
        note: RedactedNote,
    ) -> dict[CriterionName, CriterionEvidence]:
        """Ensure all criteria exist and apply sex-based pregnancy rules."""
        normalized: dict[CriterionName, CriterionEvidence] = {}

        for criterion in CriterionName:
            evidence = extraction.criteria.get(criterion)
            if evidence is None:
                evidence = CriterionEvidence(
                    criterion=criterion,
                    status=CriterionStatus.SIN_INFO,
                    quote=None,
                    quote_verified=False,
                )

            if (
                criterion == CriterionName.EMBARAZO
                and note.biological_sex_code == MALE_SEX_CODE
                and evidence.status == CriterionStatus.SIN_INFO
            ):
                evidence = CriterionEvidence(
                    criterion=criterion,
                    status=CriterionStatus.NO_APLICA,
                    quote=None,
                    quote_verified=True,
                )

            normalized[criterion] = evidence

        return normalized

    def evaluate(
        self,
        extraction: NoteExtraction,
        note: RedactedNote,
    ) -> PatientDecision:
        """Compute PatientDecision from verified criteria and note metadata."""
        criteria = self._normalize_criteria(extraction, note)

        failed_inclusion = any(
            criteria[c].status == CriterionStatus.NO_CUMPLE
            for c in INCLUSION_CRITERIA
        )
        triggered_exclusion = any(
            criteria[c].status == CriterionStatus.CUMPLE
            for c in EXCLUSION_CRITERIA
        )
        all_inclusions_met = all(
            criteria[c].status == CriterionStatus.CUMPLE
            for c in INCLUSION_CRITERIA
        )
        all_exclusions_clear = all(
            criteria[c].status in _EXCLUSION_CLEAR for c in EXCLUSION_CRITERIA
        )

        if failed_inclusion or triggered_exclusion:
            result = EligibilityResult.NO_CANDIDATO
        elif all_inclusions_met and all_exclusions_clear:
            result = EligibilityResult.CANDIDATO
        else:
            result = EligibilityResult.REVISAR

        missing = tuple(
            c
            for c in CriterionName
            if criteria[c].status == CriterionStatus.SIN_INFO
        )

        icd10_code = extraction.icd10_code
        if (
            icd10_code is None
            and criteria[CriterionName.DIAGNOSTICO].status
            == CriterionStatus.CUMPLE
        ):
            icd10_code = T2DM_ICD10_CODE

        return PatientDecision(
            note_id=note.note_id,
            patient_id=note.patient_id,
            result=result,
            criteria=criteria,
            icd10_code=icd10_code,
            missing_criteria=missing,
        )
