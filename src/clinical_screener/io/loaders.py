"""Data loaders for clinical notes, labels, and reference files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from clinical_screener.schemas.note import RawNote

_REQUIRED_NOTE_COLUMNS = frozenset({"nota_id", "paciente_id", "texto"})


def _clean_optional(value: object) -> str | None:
    """Convert a CSV cell to a stripped string or None if empty."""
    if value is None or pd.isna(value):
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


def load_clinical_notes(path: Path | str) -> list[RawNote]:
    """Load raw clinical notes from CSV into validated RawNote objects."""
    csv_path = Path(path)
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)

    missing = _REQUIRED_NOTE_COLUMNS - set(df.columns)
    if missing:
        cols = ", ".join(sorted(missing))
        raise ValueError(f"Missing required columns in {csv_path}: {cols}")

    notes: list[RawNote] = []
    for row in df.to_dict(orient="records"):
        id_type = row.get("tipo_identificador") or row.get(
            "tipo_identificador_codigo"
        )
        notes.append(
            RawNote(
                note_id=str(row["nota_id"]).strip(),
                patient_id=str(row["paciente_id"]).strip(),
                text=str(row["texto"]),
                id_type_code=_clean_optional(id_type),
                biological_sex_code=_clean_optional(
                    row.get("sexo_biologico_codigo")
                ),
                physician_id=_clean_optional(row.get("medico_id")),
            )
        )
    return notes


def load_labels(path: Path | str) -> pd.DataFrame:
    """Load ground-truth evaluation labels from CSV as clean strings."""
    csv_path = Path(path)
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    if "nota_id" not in df.columns:
        raise ValueError(f"Missing 'nota_id' column in {csv_path}")

    for col in df.columns:
        df[col] = df[col].str.strip()
    return df


def load_acceptance_examples(path: Path | str) -> dict[str, Any]:
    """Load acceptance test examples from a JSON file."""
    json_path = Path(path)
    with json_path.open("r", encoding="utf-8") as handle:
        data: dict[str, Any] = json.load(handle)
    return data


def load_text_document(path: Path | str) -> str:
    """Load a plain-text or Markdown reference document."""
    return Path(path).read_text(encoding="utf-8")


def load_code_table(path: Path | str) -> dict[str, str]:
    """Load a semicolon-delimited N231 code table as a code-to-label map."""
    csv_path = Path(path)
    df = pd.read_csv(
        csv_path,
        sep=";",
        dtype=str,
        encoding="utf-8-sig",
        keep_default_na=False,
    )
    if not {"Código", "Valor"}.issubset(df.columns):
        raise ValueError(
            f"Expected 'Código' and 'Valor' columns in {csv_path}"
        )
    return {
        row["Código"].strip(): row["Valor"].strip()
        for row in df.to_dict(orient="records")
        if row["Código"].strip()
    }
