"""Data schemas for physician alerts and clinician feedback tracking."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from clinical_screener.schemas.evaluation import EligibilityResult


class AlertAction(str, Enum):
    """Tracked clinician response to a generated screening alert."""

    PENDING = "pendiente"
    VIEWED = "visto"
    ACCEPTED = "acepto_evaluar"
    DISCARDED = "descarto"


class PhysicianAlert(BaseModel):
    """Brief clinical alert for the treating physician (max 60 words)."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    patient_id: str
    physician_id: str | None = None
    result: EligibilityResult
    message: str
    word_count: int = Field(ge=0, le=60)
    action: AlertAction = AlertAction.PENDING
