"""Acceptance tests validating EST-01 criteria CA1 through CA6."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from clinical_screener.extraction.llm_extractor import LLMExtractor
from clinical_screener.io.loaders import load_clinical_notes, load_labels
from clinical_screener.llm.mock_client import MockLLMClient
from clinical_screener.pipeline import ScreeningPipeline, ScreeningResult
from clinical_screener.postprocessing.alert_builder import AlertBuilder
from clinical_screener.privacy.redactor import PiiRedactor
from clinical_screener.privacy.regex_redactor import RegexRedactor
from clinical_screener.schemas.alert import AlertAction
from clinical_screener.schemas.evaluation import (
    CriterionName,
    CriterionStatus,
    EligibilityResult,
)
from clinical_screener.schemas.note import RawNote

RAW_NOTES_PATH = Path("data/01_raw/notas_clinicas.csv")
LABELS_PATH = Path("data/01_raw/etiquetas.csv")
SAVED_RUN_PATH = Path(
    "data/03_processed/runs/groq_gpt_oss_120b_v1/predictions.json"
)


def _load_saved_results() -> list[ScreeningResult]:
    """Load saved ScreeningResult objects from the benchmark LLM run."""
    if not SAVED_RUN_PATH.exists():
        pytest.skip(f"Saved run not found: {SAVED_RUN_PATH}")
    payload = json.loads(SAVED_RUN_PATH.read_text(encoding="utf-8"))
    return [ScreeningResult.model_validate(item) for item in payload]


def test_ca1_no_candidate_classified_as_no_candidato() -> None:
    """CA1: None of the 10 labeled candidates is classified no_candidato."""
    labels = load_labels(LABELS_PATH)
    results = _load_saved_results()

    expected_candidates = set(
        labels.loc[labels["resultado"] == "candidato", "nota_id"]
    )
    assert len(expected_candidates) == 10

    preds_by_id = {r.decision.note_id: r.decision.result for r in results}
    critical_fn = [
        nid
        for nid in expected_candidates
        if preds_by_id.get(nid) == EligibilityResult.NO_CANDIDATO
    ]
    assert critical_fn == []


def test_ca2_all_output_quotes_appear_literally_in_note() -> None:
    """CA2: Every surviving quote is a literal substring of the note."""
    note = RawNote(
        note_id="CA2-NOTE",
        patient_id="PAC-201",
        biological_sex_code="1",
        physician_id="MED-01",
        text=(
            "Paciente hombre de 58 años. Diabetes mellitus tipo 2 "
            "diagnosticada en marzo de 2020. HbA1c 8,4 %. "
            "VFG estimada 72 mL/min. No usa insulina. "
            "No participa en otros estudios clínicos."
        ),
    )
    mock_payload = json.dumps(
        {
            "icd10_code": "E11",
            "criteria": {
                "edad": {
                    "status": "cumple",
                    "quote": "Paciente hombre de 58 años.",
                },
                "diagnostico": {
                    "status": "cumple",
                    "quote": "Cita inventada que no existe en la nota.",
                },
                "hba1c": {"status": "cumple", "quote": "HbA1c 8,4 %."},
                "embarazo": {"status": "no_aplica", "quote": None},
                "renal": {
                    "status": "no_cumple",
                    "quote": "VFG estimada 72 mL/min.",
                },
                "insulina": {"status": "no_cumple", "quote": "No usa insulina."},
                "otro_estudio": {
                    "status": "no_cumple",
                    "quote": "No participa en otros estudios clínicos.",
                },
            },
        }
    )
    client = MockLLMClient(response=mock_payload)
    pipeline = ScreeningPipeline(extractor=LLMExtractor(client=client))

    res = pipeline.screen_note(note)

    # Fabricated quote must be downgraded to sin_info
    diag = res.decision.criteria[CriterionName.DIAGNOSTICO]
    assert diag.status == CriterionStatus.SIN_INFO
    assert diag.quote is None
    assert res.decision.result == EligibilityResult.REVISAR

    # Every remaining quote must be literal in the redacted note
    for evidence in res.decision.criteria.values():
        if evidence.quote is not None:
            assert evidence.quote in res.redacted_note.text
            assert evidence.quote_verified is True


def test_ca2_saved_run_quotes_are_all_literal() -> None:
    """CA2: Verify all quotes in the saved LLM run appear literally."""
    results = _load_saved_results()

    for res in results:
        for evidence in res.decision.criteria.values():
            if evidence.quote is not None:
                assert evidence.quote in res.redacted_note.text
                assert evidence.quote_verified is True


def test_ca3_pii_redacted_from_outputs_and_external_llm_payload() -> None:
    """CA3: None of the 10 PII notes leaks PII to output or LLM prompts."""
    raw_notes = load_clinical_notes(RAW_NOTES_PATH)
    redactor = PiiRedactor()
    regex_guard = RegexRedactor()
    pii_notes = [n for n in raw_notes if regex_guard.find_matches(n.text)]
    assert len(pii_notes) == 10

    mock_client = MockLLMClient(response='{"icd10_code": null, "criteria": {}}')
    pipeline = ScreeningPipeline(
        extractor=LLMExtractor(client=mock_client),
        redactor=redactor,
    )

    for raw_note in pii_notes:
        result = pipeline.screen_note(raw_note)
        _, sent_user_prompt = mock_client.calls[-1]

        redacted_originals = [
            raw_note.text[m.start : m.end]
            for m in result.redacted_note.redactions
        ]
        assert redacted_originals

        # No structured PII left in redacted text, LLM prompt, or alert
        assert regex_guard.find_matches(result.redacted_note.text) == []
        assert regex_guard.find_matches(sent_user_prompt) == []
        if result.alert is not None:
            assert regex_guard.find_matches(result.alert.message) == []

        # Original redacted spans (including names) never appear downstream
        for secret in redacted_originals:
            assert secret not in result.redacted_note.text
            assert secret not in sent_user_prompt
            for ev in result.decision.criteria.values():
                if ev.quote is not None:
                    assert secret not in ev.quote
            if result.alert is not None:
                assert secret not in result.alert.message


def test_ca4_missing_hba1c_marks_sin_info_and_revisar() -> None:
    """CA4: Note without HbA1c sets hba1c=sin_info and result=revisar."""
    note = RawNote(
        note_id="CA4-NOTE",
        patient_id="PAC-401",
        biological_sex_code="1",
        physician_id="MED-02",
        text=(
            "Paciente hombre de 60 años. Diabetes mellitus tipo 2 "
            "diagnosticada en enero de 2021. Pendiente control de "
            "laboratorio. VFG estimada 80 mL/min. No usa insulina. "
            "No participa en otros estudios clínicos."
        ),
    )
    mock_payload = json.dumps(
        {
            "icd10_code": "E11",
            "criteria": {
                "edad": {
                    "status": "cumple",
                    "quote": "Paciente hombre de 60 años.",
                },
                "diagnostico": {
                    "status": "cumple",
                    "quote": (
                        "Diabetes mellitus tipo 2 diagnosticada en "
                        "enero de 2021."
                    ),
                },
                "hba1c": {"status": "sin_info", "quote": None},
                "embarazo": {"status": "no_aplica", "quote": None},
                "renal": {
                    "status": "no_cumple",
                    "quote": "VFG estimada 80 mL/min.",
                },
                "insulina": {"status": "no_cumple", "quote": "No usa insulina."},
                "otro_estudio": {
                    "status": "no_cumple",
                    "quote": "No participa en otros estudios clínicos.",
                },
            },
        }
    )
    client = MockLLMClient(response=mock_payload)
    pipeline = ScreeningPipeline(extractor=LLMExtractor(client=client))

    res = pipeline.screen_note(note)

    assert (
        res.decision.criteria[CriterionName.HBA1C].status
        == CriterionStatus.SIN_INFO
    )
    assert CriterionName.HBA1C in res.decision.missing_criteria
    assert res.decision.result == EligibilityResult.REVISAR
    assert res.alert is not None
    assert "HbA1c" in res.alert.message


def test_ca5_insulin_use_marks_exclusion_and_no_candidato() -> None:
    """CA5: Insulin use sets insulina=cumple with quote and no_candidato."""
    insulin_phrase = "Usa insulina glargina 20 UI nocturna."
    note = RawNote(
        note_id="CA5-NOTE",
        patient_id="PAC-501",
        biological_sex_code="2",
        physician_id="MED-03",
        text=(
            "Paciente mujer de 64 años. Diabetes mellitus tipo 2 "
            "diagnosticada en mayo de 2018. HbA1c 8,5 %. "
            f"VFG estimada 70 mL/min. {insulin_phrase} "
            "No participa en otros estudios clínicos."
        ),
    )
    mock_payload = json.dumps(
        {
            "icd10_code": "E11",
            "criteria": {
                "edad": {
                    "status": "cumple",
                    "quote": "Paciente mujer de 64 años.",
                },
                "diagnostico": {
                    "status": "cumple",
                    "quote": (
                        "Diabetes mellitus tipo 2 diagnosticada en "
                        "mayo de 2018."
                    ),
                },
                "hba1c": {"status": "cumple", "quote": "HbA1c 8,5 %."},
                "embarazo": {"status": "no_aplica", "quote": None},
                "renal": {
                    "status": "no_cumple",
                    "quote": "VFG estimada 70 mL/min.",
                },
                "insulina": {"status": "cumple", "quote": insulin_phrase},
                "otro_estudio": {
                    "status": "no_cumple",
                    "quote": "No participa en otros estudios clínicos.",
                },
            },
        }
    )
    client = MockLLMClient(response=mock_payload)
    pipeline = ScreeningPipeline(extractor=LLMExtractor(client=client))

    res = pipeline.screen_note(note)

    insulina = res.decision.criteria[CriterionName.INSULINA]
    assert insulina.status == CriterionStatus.CUMPLE
    assert insulina.quote == insulin_phrase
    assert insulina.quote in res.redacted_note.text
    assert insulina.quote_verified is True
    assert res.decision.result == EligibilityResult.NO_CANDIDATO
    assert res.alert is None


def test_ca6_generated_alert_is_within_60_words_and_pii_free() -> None:
    """CA6: Physician alert has <= 60 words, no PII, and tracks actions."""
    note = RawNote(
        note_id="CA6-NOTE",
        patient_id="PAC-601",
        biological_sex_code="2",
        physician_id="MED-04",
        text=(
            "Paciente Fernanda Vergara Pizarro, RUT 12.345.678-9, "
            "correo fernanda@ejemplo.cl, fono +56 9 8765 4321. "
            "Paciente mujer de 61 años. Diabetes mellitus tipo 2 "
            "diagnosticada en junio de 2019. HbA1c 8,1 %. "
            "VFG estimada 85 mL/min. No usa insulina. "
            "No participa en otros estudios clínicos."
        ),
    )
    mock_payload = json.dumps(
        {
            "icd10_code": "E11",
            "criteria": {
                "edad": {
                    "status": "cumple",
                    "quote": "Paciente mujer de 61 años.",
                },
                "diagnostico": {
                    "status": "cumple",
                    "quote": (
                        "Diabetes mellitus tipo 2 diagnosticada en "
                        "junio de 2019."
                    ),
                },
                "hba1c": {"status": "cumple", "quote": "HbA1c 8,1 %."},
                "embarazo": {"status": "no_aplica", "quote": None},
                "renal": {
                    "status": "no_cumple",
                    "quote": "VFG estimada 85 mL/min.",
                },
                "insulina": {"status": "no_cumple", "quote": "No usa insulina."},
                "otro_estudio": {
                    "status": "no_cumple",
                    "quote": "No participa en otros estudios clínicos.",
                },
            },
        }
    )
    client = MockLLMClient(response=mock_payload)
    builder = AlertBuilder()
    pipeline = ScreeningPipeline(
        extractor=LLMExtractor(client=client),
        alert_builder=builder,
    )

    res = pipeline.screen_note(note)
    alert = res.alert

    assert alert is not None
    assert alert.word_count <= 60
    assert len(alert.message.split()) <= 60
    assert "PAC-601" in alert.message
    assert RegexRedactor().find_matches(alert.message) == []
    assert "Fernanda" not in alert.message
    assert "12.345.678-9" not in alert.message
    assert "fernanda@ejemplo.cl" not in alert.message

    # Verify clinician feedback state transitions (R7)
    viewed = builder.record_action(alert, AlertAction.VIEWED)
    accepted = builder.record_action(viewed, AlertAction.ACCEPTED)
    assert viewed.action == AlertAction.VIEWED
    assert accepted.action == AlertAction.ACCEPTED


def test_ca6_saved_run_alerts_respect_limits_and_privacy() -> None:
    """CA6: All alerts in the saved LLM run have <= 60 words and no PII."""
    results = _load_saved_results()
    regex_guard = RegexRedactor()

    alerts = [r.alert for r in results if r.alert is not None]
    assert len(alerts) > 0
    for alert in alerts:
        assert alert.word_count <= 60
        assert len(alert.message.split()) <= 60
        assert alert.patient_id in alert.message
        assert regex_guard.find_matches(alert.message) == []
