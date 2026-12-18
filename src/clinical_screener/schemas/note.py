"""Data schemas for raw and PII-redacted clinical notes."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PiiEntityType(str, Enum):
    """Supported personally identifiable information entity types."""

    RUT = "RUT"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    PERSON = "PERSON"


class PiiMatch(BaseModel):
    """Metadata for a redacted PII span without storing raw values."""

    model_config = ConfigDict(frozen=True)

    entity_type: PiiEntityType
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    placeholder: str
    source: Literal["regex", "ner"]


class RawNote(BaseModel):
    """Unredacted clinical note loaded from external data sources."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    patient_id: str
    text: str
    id_type_code: str | None = None
    biological_sex_code: str | None = None
    physician_id: str | None = None


class RedactedNote(BaseModel):
    """Clinical note after local PII redaction, safe for downstream use."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    patient_id: str
    text: str
    id_type_code: str | None = None
    biological_sex_code: str | None = None
    physician_id: str | None = None
    redactions: tuple[PiiMatch, ...] = Field(default_factory=tuple)
