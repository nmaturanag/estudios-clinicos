"""Unit tests for evaluation metrics and error analysis utilities."""

from __future__ import annotations

import pandas as pd

from clinical_screener.evaluation.error_analysis import (
    collect_error_cases,
    format_error_summary_markdown,
    summarize_criterion_errors,
)
from clinical_screener.evaluation.metrics import (
    compare_reports,
    evaluate_predictions,
)
from clinical_screener.pipeline import ScreeningResult
from clinical_screener.schemas.evaluation import (
    CriterionEvidence,
    CriterionName,
    CriterionStatus,
    EligibilityResult,
    NoteExtraction,
    PatientDecision,
)
from clinical_screener.schemas.note import RedactedNote


def _make_result(
    note_id: str,
    result: EligibilityResult,
    overrides: dict[CriterionName, CriterionStatus] | None = None,
    tokens: tuple[int, int] = (100, 50),
) -> ScreeningResult:
    """Build a synthetic ScreeningResult for evaluation unit tests."""
    statuses: dict[CriterionName, CriterionStatus] = {
        CriterionName.EDAD: CriterionStatus.CUMPLE,
        CriterionName.DIAGNOSTICO: CriterionStatus.CUMPLE,
        CriterionName.HBA1C: CriterionStatus.CUMPLE,
        CriterionName.EMBARAZO: CriterionStatus.NO_APLICA,
        CriterionName.RENAL: CriterionStatus.NO_CUMPLE,
        CriterionName.INSULINA: CriterionStatus.NO_CUMPLE,
        CriterionName.OTRO_ESTUDIO: CriterionStatus.NO_CUMPLE,
    }
    if overrides:
        statuses.update(overrides)

    criteria = {
        crit: CriterionEvidence(
            criterion=crit,
            status=st,
            quote="cita" if st != CriterionStatus.SIN_INFO else None,
            quote_verified=True,
        )
        for crit, st in statuses.items()
    }
    note = RedactedNote(
        note_id=note_id,
        patient_id=f"PAC-{note_id}",
        text="Nota de prueba.",
    )
    extraction = NoteExtraction(
        note_id=note_id,
        criteria=criteria,
        prompt_tokens=tokens[0],
        completion_tokens=tokens[1],
    )
    decision = PatientDecision(
        note_id=note_id,
        patient_id=note.patient_id,
        result=result,
        criteria=criteria,
    )
    return ScreeningResult(
        extractor_name="mock_strategy",
        redacted_note=note,
        verified_extraction=extraction,
        decision=decision,
    )


def _sample_labels() -> pd.DataFrame:
    """Return a minimal ground-truth DataFrame with three notes."""
    return pd.DataFrame(
        [
            {
                "nota_id": "N1",
                "resultado": "candidato",
                "edad": "cumple",
                "diagnostico": "cumple",
                "hba1c": "cumple",
                "embarazo": "no_aplica",
                "renal": "no_cumple",
                "insulina": "no_cumple",
                "otro_estudio": "no_cumple",
            },
            {
                "nota_id": "N2",
                "resultado": "candidato",
                "edad": "cumple",
                "diagnostico": "cumple",
                "hba1c": "cumple",
                "embarazo": "no_aplica",
                "renal": "no_cumple",
                "insulina": "no_cumple",
                "otro_estudio": "no_cumple",
            },
            {
                "nota_id": "N3",
                "resultado": "revisar",
                "edad": "cumple",
                "diagnostico": "cumple",
                "hba1c": "sin_info",
                "embarazo": "no_aplica",
                "renal": "no_cumple",
                "insulina": "no_cumple",
                "otro_estudio": "no_cumple",
            },
        ]
    )


def test_evaluate_predictions_computes_metrics_and_critical_fn() -> None:
    """Verify accuracy, candidate recall, critical FN, and cost calculation."""
    results = [
        _make_result("N1", EligibilityResult.CANDIDATO),
        _make_result(
            "N2",
            EligibilityResult.NO_CANDIDATO,
            {CriterionName.INSULINA: CriterionStatus.CUMPLE},
        ),
        _make_result(
            "N3",
            EligibilityResult.REVISAR,
            {CriterionName.HBA1C: CriterionStatus.SIN_INFO},
        ),
    ]
    labels = _sample_labels()

    report = evaluate_predictions(
        results,
        labels,
        input_cost_per_1m=1.0,
        output_cost_per_1m=2.0,
    )

    assert report.evaluated_notes == 3
    assert report.accuracy == round(2 / 3, 4)
    assert report.candidate_recall == 0.5
    assert report.critical_false_negatives == 1
    assert report.per_criterion_accuracy["insulina"] == round(2 / 3, 4)
    assert report.quote_verification_rate == 1.0
    assert report.total_prompt_tokens == 300
    assert report.total_completion_tokens == 150
    assert report.estimated_cost_usd == 0.0006

    table = compare_reports([report])
    assert list(table["extractor"]) == ["mock_strategy"]


def test_error_analysis_flags_critical_fn_and_formats_markdown() -> None:
    """Verify error collection, pattern aggregation, and Markdown output."""
    results = [
        _make_result("N1", EligibilityResult.CANDIDATO),
        _make_result(
            "N2",
            EligibilityResult.NO_CANDIDATO,
            {CriterionName.INSULINA: CriterionStatus.CUMPLE},
        ),
        _make_result(
            "N3",
            EligibilityResult.REVISAR,
            {CriterionName.HBA1C: CriterionStatus.SIN_INFO},
        ),
    ]
    labels = _sample_labels()

    cases = collect_error_cases(results, labels)
    patterns = summarize_criterion_errors(results, labels)
    summary = format_error_summary_markdown(cases, patterns)

    assert len(cases) == 1
    assert cases[0].note_id == "N2"
    assert cases[0].is_critical_fn is True
    assert len(patterns) == 1
    assert patterns[0].criterion == "insulina"
    assert "[CRITICAL FN]" in summary
    assert "| insulina | no_cumple | cumple | 1 |" in summary
