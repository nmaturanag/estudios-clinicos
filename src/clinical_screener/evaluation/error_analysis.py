"""Error collection and pattern summarization for screening evaluation."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import pandas as pd
from pydantic import BaseModel, ConfigDict

from clinical_screener.pipeline import ScreeningResult
from clinical_screener.schemas.evaluation import (
    CriterionName,
    EligibilityResult,
)


class CriterionMismatch(BaseModel):
    """Single criterion discrepancy between expected and predicted labels."""

    model_config = ConfigDict(frozen=True)

    criterion: str
    expected: str
    predicted: str
    quote: str | None = None


class NoteErrorCase(BaseModel):
    """Note-level prediction error with its underlying criterion mismatches."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    expected_result: str
    predicted_result: str
    is_critical_fn: bool
    mismatched_criteria: tuple[CriterionMismatch, ...]


class ErrorPattern(BaseModel):
    """Frequency summary of a recurring criterion-level confusion."""

    model_config = ConfigDict(frozen=True)

    criterion: str
    expected: str
    predicted: str
    count: int


def collect_error_cases(
    results: Sequence[ScreeningResult],
    labels: pd.DataFrame,
) -> list[NoteErrorCase]:
    """Return note-level error cases sorted with critical FN cases first."""
    by_note = {res.decision.note_id: res for res in results}
    cases: list[NoteErrorCase] = []

    for row in labels.to_dict(orient="records"):
        note_id = str(row["nota_id"]).strip()
        res = by_note.get(note_id)
        if res is None:
            continue

        expected_res = str(row["resultado"]).strip()
        pred_res = res.decision.result.value
        if expected_res == pred_res:
            continue

        mismatches: list[CriterionMismatch] = []
        for criterion in CriterionName:
            col = criterion.value
            if col not in row:
                continue
            expected_val = str(row[col]).strip()
            ev = res.decision.criteria[criterion]
            if ev.status.value != expected_val:
                mismatches.append(
                    CriterionMismatch(
                        criterion=col,
                        expected=expected_val,
                        predicted=ev.status.value,
                        quote=ev.quote,
                    )
                )

        is_critical = (
            expected_res == EligibilityResult.CANDIDATO.value
            and pred_res == EligibilityResult.NO_CANDIDATO.value
        )
        cases.append(
            NoteErrorCase(
                note_id=note_id,
                expected_result=expected_res,
                predicted_result=pred_res,
                is_critical_fn=is_critical,
                mismatched_criteria=tuple(mismatches),
            )
        )

    cases.sort(key=lambda item: (not item.is_critical_fn, item.note_id))
    return cases


def summarize_criterion_errors(
    results: Sequence[ScreeningResult],
    labels: pd.DataFrame,
) -> list[ErrorPattern]:
    """Aggregate criterion-level confusions ordered by descending count."""
    by_note = {res.decision.note_id: res for res in results}
    counts: Counter[tuple[str, str, str]] = Counter()

    for row in labels.to_dict(orient="records"):
        note_id = str(row["nota_id"]).strip()
        res = by_note.get(note_id)
        if res is None:
            continue

        for criterion in CriterionName:
            col = criterion.value
            if col not in row:
                continue
            expected_val = str(row[col]).strip()
            pred_val = res.decision.criteria[criterion].status.value
            if pred_val != expected_val:
                counts[(col, expected_val, pred_val)] += 1

    return [
        ErrorPattern(
            criterion=crit,
            expected=exp,
            predicted=pred,
            count=count,
        )
        for (crit, exp, pred), count in counts.most_common()
    ]


def format_error_summary_markdown(
    cases: Sequence[NoteErrorCase],
    patterns: Sequence[ErrorPattern],
    *,
    max_cases: int = 10,
) -> str:
    """Format error cases and top criterion patterns as a Markdown summary."""
    lines = ["## Top Criterion Error Patterns", ""]
    if not patterns:
        lines.append("No criterion errors found.")
    else:
        lines.append("| Criterion | Expected | Predicted | Count |")
        lines.append("| :--- | :--- | :--- | ---: |")
        for pat in patterns[:10]:
            lines.append(
                f"| {pat.criterion} | {pat.expected} "
                f"| {pat.predicted} | {pat.count} |"
            )

    lines.extend(["", f"## Note-Level Error Cases ({len(cases)} total)", ""])
    if not cases:
        lines.append("No note-level classification errors found.")
    else:
        for case in cases[:max_cases]:
            flag = " [CRITICAL FN]" if case.is_critical_fn else ""
            details = ", ".join(
                f"{m.criterion}: {m.expected}->{m.predicted}"
                for m in case.mismatched_criteria
            )
            lines.append(
                f"- **{case.note_id}**{flag}: "
                f"{case.expected_result} -> {case.predicted_result} "
                f"({details})"
            )

    return "\n".join(lines)
