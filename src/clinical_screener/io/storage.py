"""Persistence helpers for intermediate notes, results, and alerts."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from clinical_screener.pipeline import ScreeningResult
from clinical_screener.schemas.alert import PhysicianAlert
from clinical_screener.schemas.evaluation import CriterionName
from clinical_screener.schemas.note import RedactedNote


def _ensure_parent(path: Path | str) -> Path:
    """Ensure parent directories exist and return a Path instance."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def save_redacted_notes(
    notes: Sequence[RedactedNote],
    path: Path | str,
) -> Path:
    """Serialize RedactedNote objects to a UTF-8 JSON file."""
    target = _ensure_parent(path)
    payload = [note.model_dump(mode="json") for note in notes]
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_redacted_notes(path: Path | str) -> list[RedactedNote]:
    """Load RedactedNote objects from a previously saved JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [RedactedNote.model_validate(item) for item in data]


def save_screening_results_json(
    results: Sequence[ScreeningResult],
    path: Path | str,
) -> Path:
    """Serialize full ScreeningResult objects to a UTF-8 JSON file."""
    target = _ensure_parent(path)
    payload = [res.model_dump(mode="json") for res in results]
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def save_screening_results_csv(
    results: Sequence[ScreeningResult],
    path: Path | str,
) -> Path:
    """Export ScreeningResult summaries and quotes to a flat CSV table."""
    target = _ensure_parent(path)
    rows: list[dict[str, Any]] = []

    for res in results:
        decision = res.decision
        ext = res.verified_extraction
        row: dict[str, Any] = {
            "nota_id": decision.note_id,
            "paciente_id": decision.patient_id,
            "extractor": res.extractor_name,
            "resultado": decision.result.value,
            "cie10": decision.icd10_code or "",
        }
        for criterion in CriterionName:
            ev = decision.criteria[criterion]
            row[f"{criterion.value}_estado"] = ev.status.value
            row[f"{criterion.value}_cita"] = ev.quote or ""
            row[f"{criterion.value}_verificada"] = ev.quote_verified

        row["criterios_faltantes"] = ",".join(
            c.value for c in decision.missing_criteria
        )
        row["aviso_generado"] = res.alert is not None
        row["aviso_palabras"] = res.alert.word_count if res.alert else 0
        row["aviso_mensaje"] = res.alert.message if res.alert else ""
        row["prompt_tokens"] = ext.prompt_tokens
        row["completion_tokens"] = ext.completion_tokens
        rows.append(row)

    pd.DataFrame(rows).to_csv(target, index=False, encoding="utf-8")
    return target


def save_alerts(
    alerts: Sequence[PhysicianAlert],
    path: Path | str,
) -> Path:
    """Persist generated physician alerts and their action status to JSON."""
    target = _ensure_parent(path)
    payload = [alert.model_dump(mode="json") for alert in alerts]
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_alerts(path: Path | str) -> list[PhysicianAlert]:
    """Load persisted PhysicianAlert records from JSON."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [PhysicianAlert.model_validate(item) for item in data]
