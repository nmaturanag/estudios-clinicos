"""Unit tests for local PII redaction components."""

from __future__ import annotations

from dataclasses import dataclass

from clinical_screener.privacy.ner_redactor import NerRedactor
from clinical_screener.privacy.redactor import PiiRedactor
from clinical_screener.privacy.regex_redactor import RegexRedactor
from clinical_screener.schemas.note import PiiEntityType, RawNote


@dataclass(frozen=True)
class _FakeEnt:
    """Minimal spaCy entity stub for unit testing."""

    text: str
    label_: str
    start_char: int
    end_char: int


@dataclass(frozen=True)
class _FakeDoc:
    """Minimal spaCy doc stub for unit testing."""

    ents: tuple[_FakeEnt, ...]


def test_regex_redactor_masks_rut_phone_and_email() -> None:
    """Verify RUT, mobile phone, and email are masked without clinical loss."""
    text = (
        "Paciente RUT 12.345.678-K, fono +56 9 8765 4321, "
        "correo juan.perez@clinica.cl. HbA1c 8.4%, PA 130/80 mmHg."
    )
    redactor = RegexRedactor()

    redacted, matches = redactor.redact(text)

    assert "12.345.678-K" not in redacted
    assert "8765 4321" not in redacted
    assert "juan.perez@clinica.cl" not in redacted
    assert "HbA1c 8.4%" in redacted
    assert "PA 130/80 mmHg" in redacted
    assert [m.entity_type for m in matches] == [
        PiiEntityType.RUT,
        PiiEntityType.PHONE,
        PiiEntityType.EMAIL,
    ]


def test_regex_redactor_handles_unformatted_rut_and_landline() -> None:
    """Verify unformatted RUN and landline numbers are properly masked."""
    text = "RUN: 9876543k. Contacto: 2 2345 6789. Diagnóstico hace 3 años."
    redactor = RegexRedactor()

    redacted, matches = redactor.redact(text)

    assert "9876543k" not in redacted
    assert "2 2345 6789" not in redacted
    assert "3 años" in redacted
    assert [m.entity_type for m in matches] == [
        PiiEntityType.RUT,
        PiiEntityType.PHONE,
    ]


def test_pii_redactor_combines_regex_and_ner() -> None:
    """Verify combined redactor masks names and preserves clinical terms."""
    text = (
        "Paciente María González, RUT 12.345.678-9, usa metformina. "
        "Correo maria@ejemplo.cl."
    )
    fake_ents = (
        _FakeEnt("María González", "PER", 9, 23),
        _FakeEnt("metformina", "PER", 47, 57),
    )
    ner = NerRedactor(nlp=lambda _: _FakeDoc(ents=fake_ents))
    redactor = PiiRedactor(ner_redactor=ner)
    raw = RawNote(note_id="N1", patient_id="PAC-001", text=text)

    result = redactor.redact(raw)

    assert "María González" not in result.text
    assert "12.345.678-9" not in result.text
    assert "maria@ejemplo.cl" not in result.text
    assert "metformina" in result.text
    assert "[PERSON]" in result.text
    assert "[RUT]" in result.text
    assert "[EMAIL]" in result.text
