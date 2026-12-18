"""Evaluation metrics for clinical eligibility screening (R8 / CA1 / CA7)."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
from pydantic import BaseModel, ConfigDict

from clinical_screener.pipeline import ScreeningResult
from clinical_screener.schemas.evaluation import (
    CriterionName,
    EligibilityResult,
)

_RESULT_LABELS: tuple[str, ...] = tuple(r.value for r in EligibilityResult)


class ClassMetrics(BaseModel):
    """Precision, recall, F1 score, and support for a single class."""

    model_config = ConfigDict(frozen=True)

    precision: float
    recall: float
    f1: float
    support: int


class EvaluationReport(BaseModel):
    """Aggregated performance, safety, and cost metrics for one strategy."""

    model_config = ConfigDict(frozen=True)

    extractor_name: str
    evaluated_notes: int
    accuracy: float
    macro_f1: float
    candidate_recall: float
    critical_false_negatives: int
    per_class: dict[str, ClassMetrics]
    confusion_matrix: dict[str, dict[str, int]]
    per_criterion_accuracy: dict[str, float]
    quote_verification_rate: float
    total_prompt_tokens: int
    total_completion_tokens: int
    estimated_cost_usd: float


def _safe_div(numerator: float, denominator: float) -> float:
    """Return numerator / denominator, or 0.0 when denominator is zero."""
    return numerator / denominator if denominator > 0 else 0.0


def evaluate_predictions(
    results: Sequence[ScreeningResult],
    labels: pd.DataFrame,
    *,
    input_cost_per_1m: float = 0.0,
    output_cost_per_1m: float = 0.0,
) -> EvaluationReport:
    """Compute classification, criterion, quote, and token metrics."""
    by_note = {res.decision.note_id: res for res in results}
    extractor_name = results[0].extractor_name if results else "unknown"

    matrix: dict[str, dict[str, int]] = {
        true_lbl: {pred_lbl: 0 for pred_lbl in _RESULT_LABELS}
        for true_lbl in _RESULT_LABELS
    }
    criterion_hits: dict[str, int] = {c.value: 0 for c in CriterionName}
    criterion_totals: dict[str, int] = {c.value: 0 for c in CriterionName}

    evaluated = 0
    correct_results = 0
    critical_fn = 0
    verified_criteria = 0
    total_criteria = 0
    prompt_tokens = 0
    completion_tokens = 0

    for row in labels.to_dict(orient="records"):
        note_id = str(row["nota_id"]).strip()
        res = by_note.get(note_id)
        if res is None:
            continue

        evaluated += 1
        true_res = str(row["resultado"]).strip()
        pred_res = res.decision.result.value

        if true_res in matrix and pred_res in matrix[true_res]:
            matrix[true_res][pred_res] += 1
        if true_res == pred_res:
            correct_results += 1
        if (
            true_res == EligibilityResult.CANDIDATO.value
            and pred_res == EligibilityResult.NO_CANDIDATO.value
        ):
            critical_fn += 1

        for criterion in CriterionName:
            col = criterion.value
            ev = res.decision.criteria[criterion]
            total_criteria += 1
            if ev.quote_verified:
                verified_criteria += 1
            if col in row:
                criterion_totals[col] += 1
                if ev.status.value == str(row[col]).strip():
                    criterion_hits[col] += 1

        prompt_tokens += res.verified_extraction.prompt_tokens
        completion_tokens += res.verified_extraction.completion_tokens

    per_class: dict[str, ClassMetrics] = {}
    f1_scores: list[float] = []
    for label in _RESULT_LABELS:
        tp = matrix[label][label]
        support = sum(matrix[label].values())
        predicted_pos = sum(matrix[row_lbl][label] for row_lbl in _RESULT_LABELS)
        precision = _safe_div(tp, predicted_pos)
        recall = _safe_div(tp, support)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        per_class[label] = ClassMetrics(
            precision=round(precision, 4),
            recall=round(recall, 4),
            f1=round(f1, 4),
            support=support,
        )
        if support > 0:
            f1_scores.append(f1)

    per_criterion = {
        col: round(_safe_div(criterion_hits[col], criterion_totals[col]), 4)
        for col in criterion_hits
    }

    cost_usd = (
        (prompt_tokens / 1_000_000) * input_cost_per_1m
        + (completion_tokens / 1_000_000) * output_cost_per_1m
    )

    cand_key = EligibilityResult.CANDIDATO.value
    return EvaluationReport(
        extractor_name=extractor_name,
        evaluated_notes=evaluated,
        accuracy=round(_safe_div(correct_results, evaluated), 4),
        macro_f1=round(_safe_div(sum(f1_scores), len(f1_scores)), 4),
        candidate_recall=per_class[cand_key].recall,
        critical_false_negatives=critical_fn,
        per_class=per_class,
        confusion_matrix=matrix,
        per_criterion_accuracy=per_criterion,
        quote_verification_rate=round(
            _safe_div(verified_criteria, total_criteria), 4
        ),
        total_prompt_tokens=prompt_tokens,
        total_completion_tokens=completion_tokens,
        estimated_cost_usd=round(cost_usd, 6),
    )


def compare_reports(reports: Sequence[EvaluationReport]) -> pd.DataFrame:
    """Build a comparison DataFrame across multiple EvaluationReports."""
    rows = [
        {
            "extractor": rep.extractor_name,
            "notes": rep.evaluated_notes,
            "accuracy": rep.accuracy,
            "macro_f1": rep.macro_f1,
            "candidate_recall": rep.candidate_recall,
            "critical_fn": rep.critical_false_negatives,
            "quote_verified_rate": rep.quote_verification_rate,
            "prompt_tokens": rep.total_prompt_tokens,
            "completion_tokens": rep.total_completion_tokens,
            "cost_usd": rep.estimated_cost_usd,
        }
        for rep in reports
    ]
    return pd.DataFrame(rows)
