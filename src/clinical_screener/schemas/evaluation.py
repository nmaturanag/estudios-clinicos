"""Data schemas for criterion extraction and eligibility decisions."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class CriterionName(str, Enum):
    """Clinical trial EST-01 inclusion and exclusion criteria."""

    EDAD = "edad"
    DIAGNOSTICO = "diagnostico"
    HBA1C = "hba1c"
    EMBARAZO = "embarazo"
    RENAL = "renal"
    INSULINA = "insulina"
    OTRO_ESTUDIO = "otro_estudio"


INCLUSION_CRITERIA: frozenset[CriterionName] = frozenset(
    {
        CriterionName.EDAD,
        CriterionName.DIAGNOSTICO,
        CriterionName.HBA1C,
    }
)

EXCLUSION_CRITERIA: frozenset[CriterionName] = frozenset(
    {
        CriterionName.EMBARAZO,
        CriterionName.RENAL,
        CriterionName.INSULINA,
        CriterionName.OTRO_ESTUDIO,
    }
)


class CriterionStatus(str, Enum):
    """Evaluation status for a single eligibility criterion."""

    CUMPLE = "cumple"
    NO_CUMPLE = "no_cumple"
    SIN_INFO = "sin_info"
    NO_APLICA = "no_aplica"


class EligibilityResult(str, Enum):
    """Final patient-level eligibility classification."""

    CANDIDATO = "candidato"
    NO_CANDIDATO = "no_candidato"
    REVISAR = "revisar"


class CriterionEvidence(BaseModel):
    """Extracted criterion status paired with its verbatim note quote."""

    model_config = ConfigDict(frozen=True)

    criterion: CriterionName
    status: CriterionStatus
    quote: str | None = None
    quote_verified: bool = False


class NoteExtraction(BaseModel):
    """Raw criterion-level extraction produced by an extractor strategy."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    criteria: dict[CriterionName, CriterionEvidence]
    icd10_code: str | None = None
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)


class PatientDecision(BaseModel):
    """Deterministic eligibility decision derived from verified criteria."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    patient_id: str
    result: EligibilityResult
    criteria: dict[CriterionName, CriterionEvidence]
    icd10_code: str | None = None
    missing_criteria: tuple[CriterionName, ...] = Field(default_factory=tuple)
