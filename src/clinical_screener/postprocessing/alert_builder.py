"""Deterministic physician alert builder and action tracker (R7 / CA6)."""

from __future__ import annotations

from clinical_screener.privacy.regex_redactor import RegexRedactor
from clinical_screener.schemas.alert import AlertAction, PhysicianAlert
from clinical_screener.schemas.evaluation import (
    EXCLUSION_CRITERIA,
    INCLUSION_CRITERIA,
    CriterionName,
    CriterionStatus,
    EligibilityResult,
    PatientDecision,
)

MAX_ALERT_WORDS = 60

_CRITERION_LABELS: dict[CriterionName, str] = {
    CriterionName.EDAD: "edad",
    CriterionName.DIAGNOSTICO: "diagnóstico DM2",
    CriterionName.HBA1C: "HbA1c",
    CriterionName.EMBARAZO: "embarazo",
    CriterionName.RENAL: "función renal",
    CriterionName.INSULINA: "insulina",
    CriterionName.OTRO_ESTUDIO: "otro estudio",
}

_RESULT_LABELS: dict[EligibilityResult, str] = {
    EligibilityResult.CANDIDATO: "posible candidato",
    EligibilityResult.REVISAR: "revisar",
    EligibilityResult.NO_CANDIDATO: "no candidato",
}


class AlertBuilder:
    """Builds concise, PII-free alerts for the treating physician."""

    def __init__(
        self,
        study_id: str = "EST-01",
        pii_guard: RegexRedactor | None = None,
    ) -> None:
        """Initialize the builder with a study identifier and PII guard."""
        self._study_id = study_id
        self._pii_guard = pii_guard or RegexRedactor()

    def should_alert(self, decision: PatientDecision) -> bool:
        """Return True when the decision warrants notifying the physician."""
        return decision.result in {
            EligibilityResult.CANDIDATO,
            EligibilityResult.REVISAR,
        }

    def _format_criteria_list(self, criteria: list[CriterionName]) -> str:
        """Format criterion enums into a concise Spanish comma list."""
        if not criteria:
            return "ninguno"
        return ", ".join(_CRITERION_LABELS[c] for c in criteria)

    def build(
        self,
        decision: PatientDecision,
        physician_id: str | None = None,
    ) -> PhysicianAlert:
        """Generate a validated PhysicianAlert within the 60-word limit."""
        met = [
            c
            for c in CriterionName
            if c in INCLUSION_CRITERIA
            and decision.criteria[c].status == CriterionStatus.CUMPLE
        ]
        disqualifying = [
            c
            for c in CriterionName
            if (
                c in INCLUSION_CRITERIA
                and decision.criteria[c].status == CriterionStatus.NO_CUMPLE
            )
            or (
                c in EXCLUSION_CRITERIA
                and decision.criteria[c].status == CriterionStatus.CUMPLE
            )
        ]
        missing = list(decision.missing_criteria)

        code_tag = f" ({decision.icd10_code})" if decision.icd10_code else ""
        status_text = _RESULT_LABELS[decision.result]
        header = (
            f"{self._study_id} | Paciente "
            f"{decision.patient_id}{code_tag}: {status_text}."
        )

        parts = [
            header,
            f"Cumple: {self._format_criteria_list(met)}.",
        ]
        if disqualifying:
            disq_text = self._format_criteria_list(disqualifying)
            parts.append(f"No elegible por: {disq_text}.")
        parts.append(f"Faltan: {self._format_criteria_list(missing)}.")
        if self.should_alert(decision):
            parts.append("Evaluar elegibilidad.")

        message = " ".join(parts)
        words = message.split()
        if len(words) > MAX_ALERT_WORDS:
            message = " ".join(words[:MAX_ALERT_WORDS])
            words = message.split()

        if self._pii_guard.find_matches(message):
            raise ValueError("Generated physician alert contains PII.")

        return PhysicianAlert(
            note_id=decision.note_id,
            patient_id=decision.patient_id,
            physician_id=physician_id,
            result=decision.result,
            message=message,
            word_count=len(words),
            action=AlertAction.PENDING,
        )

    def record_action(
        self,
        alert: PhysicianAlert,
        action: AlertAction,
    ) -> PhysicianAlert:
        """Return a new PhysicianAlert recording the clinician's action."""
        return alert.model_copy(update={"action": action})
