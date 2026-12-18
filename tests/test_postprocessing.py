"""Unit tests for deterministic postprocessing components."""

from __future__ import annotations

from clinical_screener.postprocessing.alert_builder import AlertBuilder
from clinical_screener.postprocessing.decision_engine import DecisionEngine
from clinical_screener.postprocessing.quote_verifier import QuoteVerifier
from clinical_screener.schemas.alert import AlertAction
from clinical_screener.schemas.evaluation import (
    CriterionEvidence,
    CriterionName,
    CriterionStatus,
    EligibilityResult,
    NoteExtraction,
)
from clinical_screener.schemas.note import RedactedNote


def _build_criteria(
    overrides: dict[CriterionName, CriterionStatus] | None = None,
) -> dict[CriterionName, CriterionEvidence]:
    """Build a baseline candidate criteria map with optional overrides."""
    statuses: dict[CriterionName, CriterionStatus] = {
        CriterionName.EDAD: CriterionStatus.CUMPLE,
        CriterionName.DIAGNOSTICO: CriterionStatus.CUMPLE,
        CriterionName.HBA1C: CriterionStatus.CUMPLE,
        CriterionName.EMBARAZO: CriterionStatus.NO_CUMPLE,
        CriterionName.RENAL: CriterionStatus.NO_CUMPLE,
        CriterionName.INSULINA: CriterionStatus.NO_CUMPLE,
        CriterionName.OTRO_ESTUDIO: CriterionStatus.NO_CUMPLE,
    }
    if overrides:
        statuses.update(overrides)
    return {
        name: CriterionEvidence(
            criterion=name,
            status=status,
            quote="evidencia" if status != CriterionStatus.SIN_INFO else None,
            quote_verified=True,
        )
        for name, status in statuses.items()
    }


def test_quote_verifier_accepts_literal_and_case_recovered_quotes() -> None:
    """Verify exact quotes pass and casing differences recover exact spans."""
    note = RedactedNote(
        note_id="N1",
        patient_id="PAC-001",
        text="Paciente de 62 años. HbA1c 8,2%. Niega uso de insulina.",
    )
    extraction = NoteExtraction(
        note_id="N1",
        criteria={
            CriterionName.EDAD: CriterionEvidence(
                criterion=CriterionName.EDAD,
                status=CriterionStatus.CUMPLE,
                quote='"Paciente de 62 años."',
            ),
            CriterionName.HBA1C: CriterionEvidence(
                criterion=CriterionName.HBA1C,
                status=CriterionStatus.CUMPLE,
                quote="hba1c 8,2%.",
            ),
        },
    )

    verified = QuoteVerifier().verify(extraction, note)

    edad = verified.criteria[CriterionName.EDAD]
    hba1c = verified.criteria[CriterionName.HBA1C]
    assert edad.status == CriterionStatus.CUMPLE
    assert edad.quote == "Paciente de 62 años."
    assert edad.quote_verified is True
    assert hba1c.status == CriterionStatus.CUMPLE
    assert hba1c.quote == "HbA1c 8,2%."
    assert hba1c.quote_verified is True
    assert (
        verified.criteria[CriterionName.RENAL].status
        == CriterionStatus.SIN_INFO
    )


def test_quote_verifier_downgrades_fabricated_or_missing_quotes() -> None:
    """Verify altered or missing quotes downgrade claims to SIN_INFO."""
    note = RedactedNote(
        note_id="N2",
        patient_id="PAC-002",
        text="Control DM2. Metformina 850 mg c/12h.",
    )
    extraction = NoteExtraction(
        note_id="N2",
        criteria={
            CriterionName.INSULINA: CriterionEvidence(
                criterion=CriterionName.INSULINA,
                status=CriterionStatus.CUMPLE,
                quote="Usa insulina glargina",
            ),
            CriterionName.HBA1C: CriterionEvidence(
                criterion=CriterionName.HBA1C,
                status=CriterionStatus.NO_CUMPLE,
                quote=None,
            ),
            CriterionName.EMBARAZO: CriterionEvidence(
                criterion=CriterionName.EMBARAZO,
                status=CriterionStatus.NO_APLICA,
                quote=None,
            ),
        },
    )

    verified = QuoteVerifier().verify(extraction, note)

    insulina = verified.criteria[CriterionName.INSULINA]
    hba1c = verified.criteria[CriterionName.HBA1C]
    embarazo = verified.criteria[CriterionName.EMBARAZO]

    assert insulina.status == CriterionStatus.SIN_INFO
    assert insulina.quote is None
    assert insulina.quote_verified is False

    assert hba1c.status == CriterionStatus.SIN_INFO
    assert hba1c.quote is None
    assert hba1c.quote_verified is False

    assert embarazo.status == CriterionStatus.NO_APLICA
    assert embarazo.quote is None
    assert embarazo.quote_verified is True


def test_decision_engine_classifies_candidate_and_assigns_icd10() -> None:
    """Verify full candidate criteria yield CANDIDATO and E11 code."""
    note = RedactedNote(
        note_id="N10",
        patient_id="PAC-010",
        text="Nota clínica.",
        biological_sex_code="1",
    )
    extraction = NoteExtraction(
        note_id="N10",
        criteria=_build_criteria(
            {CriterionName.EMBARAZO: CriterionStatus.SIN_INFO}
        ),
    )

    decision = DecisionEngine().evaluate(extraction, note)

    assert decision.result == EligibilityResult.CANDIDATO
    assert decision.icd10_code == "E11"
    assert decision.missing_criteria == ()
    assert (
        decision.criteria[CriterionName.EMBARAZO].status
        == CriterionStatus.NO_APLICA
    )


def test_decision_engine_enforces_ca4_missing_hba1c_and_ca5_insulin() -> None:
    """Verify missing HbA1c yields REVISAR and insulin yields NO_CANDIDATO."""
    note = RedactedNote(
        note_id="N11",
        patient_id="PAC-011",
        text="Nota clínica.",
        biological_sex_code="2",
    )
    engine = DecisionEngine()

    missing_hba1c = NoteExtraction(
        note_id="N11",
        criteria=_build_criteria(
            {CriterionName.HBA1C: CriterionStatus.SIN_INFO}
        ),
    )
    res_ca4 = engine.evaluate(missing_hba1c, note)
    assert res_ca4.result == EligibilityResult.REVISAR
    assert res_ca4.missing_criteria == (CriterionName.HBA1C,)

    uses_insulin = NoteExtraction(
        note_id="N11",
        criteria=_build_criteria(
            {CriterionName.INSULINA: CriterionStatus.CUMPLE}
        ),
    )
    res_ca5 = engine.evaluate(uses_insulin, note)
    assert res_ca5.result == EligibilityResult.NO_CANDIDATO


def test_alert_builder_respects_word_limit_and_tracks_action() -> None:
    """Verify generated alert is <= 60 words, uses PAC code, tracks action."""
    note = RedactedNote(
        note_id="N12",
        patient_id="PAC-012",
        text="Nota clínica.",
        biological_sex_code="2",
        physician_id="MED-01",
    )
    extraction = NoteExtraction(
        note_id="N12",
        criteria=_build_criteria(
            {CriterionName.HBA1C: CriterionStatus.SIN_INFO}
        ),
    )
    decision = DecisionEngine().evaluate(extraction, note)
    builder = AlertBuilder()

    alert = builder.build(decision, physician_id=note.physician_id)
    assert builder.should_alert(decision) is True
    assert alert.word_count <= 60
    assert "PAC-012" in alert.message
    assert "HbA1c" in alert.message
    assert alert.action == AlertAction.PENDING

    updated = builder.record_action(alert, AlertAction.ACCEPTED)
    assert updated.action == AlertAction.ACCEPTED
