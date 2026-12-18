"""CLI script to evaluate and compare screening strategies against labels."""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from clinical_screener.config import Settings
from clinical_screener.evaluation.error_analysis import (
    collect_error_cases,
    format_error_summary_markdown,
    summarize_criterion_errors,
)
from clinical_screener.evaluation.metrics import (
    EvaluationReport,
    compare_reports,
    evaluate_predictions,
)
from clinical_screener.extraction.base import BaseExtractor
from clinical_screener.extraction.keyword_baseline import (
    KeywordBaselineExtractor,
)
from clinical_screener.extraction.llm_extractor import LLMExtractor
from clinical_screener.io.loaders import load_clinical_notes, load_labels
from clinical_screener.io.storage import (
    load_redacted_notes,
    save_redacted_notes,
    save_screening_results_csv,
    save_screening_results_json,
)
from clinical_screener.llm.factory import create_llm_client
from clinical_screener.pipeline import ScreeningPipeline
from clinical_screener.privacy.ner_redactor import NerRedactor
from clinical_screener.privacy.redactor import PiiRedactor
from clinical_screener.schemas.note import RedactedNote

_UNSAFE_CHARS_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def _sanitize_slug(value: str) -> str:
    """Normalize an identifier into a filesystem-safe slug."""
    cleaned = _UNSAFE_CHARS_RE.sub("_", value.strip()).strip("_")
    return cleaned or "run"


def _build_run_name(
    extractor_name: str,
    run_id: str | None,
    *,
    multiple: bool,
) -> str:
    """Create a unique run directory name for an evaluation run."""
    ext_slug = _sanitize_slug(extractor_name)
    if run_id:
        id_slug = _sanitize_slug(run_id)
        return f"{id_slug}_{ext_slug}" if multiple else id_slug
    stamp = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
    return f"{stamp}_{ext_slug}"


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the evaluation script."""
    parser = argparse.ArgumentParser(
        description="Evaluate EST-01 screening strategies on labeled notes.",
    )
    parser.add_argument(
        "--notes",
        type=Path,
        default=Path("data/01_raw/notas_clinicas.csv"),
        help="Path to raw clinical notes CSV.",
    )
    parser.add_argument(
        "--labels",
        type=Path,
        default=Path("data/01_raw/etiquetas.csv"),
        help="Path to ground-truth labels CSV.",
    )
    parser.add_argument(
        "--redacted-cache",
        type=Path,
        default=Path("data/02_intermediate/redacted_notes.json"),
        help="Path to cached redacted notes JSON.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/03_processed"),
        help="Base directory for evaluation runs and comparison table.",
    )
    parser.add_argument(
        "--strategies",
        nargs="+",
        choices=("baseline", "llm"),
        default=["baseline", "llm"],
        help="One or more extraction strategies to evaluate.",
    )
    parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Optional custom label for the output run folder.",
    )
    parser.add_argument(
        "--refresh-redaction",
        action="store_true",
        help="Re-run PII redaction even if cached JSON exists.",
    )
    return parser.parse_args()


def _build_extractor(strategy: str, settings: Settings) -> BaseExtractor:
    """Instantiate the requested extraction strategy."""
    if strategy == "baseline":
        return KeywordBaselineExtractor()
    client = create_llm_client(settings)
    return LLMExtractor(
        client=client,
        strategy_name=f"llm_{settings.llm_model}",
    )


def _get_redacted_notes(
    notes_path: Path,
    cache_path: Path,
    settings: Settings,
    *,
    refresh: bool,
) -> list[RedactedNote]:
    """Load cached redacted notes or redact raw notes and save the cache."""
    if cache_path.exists() and not refresh:
        return load_redacted_notes(cache_path)

    raw_notes = load_clinical_notes(notes_path)
    redactor = PiiRedactor(
        ner_redactor=NerRedactor(model_name=settings.spacy_model)
    )
    redacted = [redactor.redact(note) for note in raw_notes]
    save_redacted_notes(redacted, cache_path)
    return redacted


def _save_run_metadata(
    run_dir: Path,
    *,
    strategy: str,
    extractor_name: str,
    settings: Settings,
    note_count: int,
) -> None:
    """Write evaluation run metadata as JSON."""
    meta = {
        "timestamp_utc": datetime.now(tz=UTC).isoformat(),
        "mode": "evaluation",
        "strategy": strategy,
        "extractor_name": extractor_name,
        "evaluated_notes": note_count,
        "llm_provider": settings.llm_provider if strategy == "llm" else None,
        "llm_model": settings.llm_model if strategy == "llm" else None,
        "llm_temperature": (
            settings.llm_temperature if strategy == "llm" else None
        ),
    }
    (run_dir / "run_metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _rebuild_comparison_table(runs_root: Path) -> pd.DataFrame:
    """Aggregate all evaluation.json files under runs/ into one table."""
    run_ids: list[str] = []
    reports: list[EvaluationReport] = []

    if runs_root.exists():
        for eval_file in sorted(runs_root.glob("*/evaluation.json")):
            data = json.loads(eval_file.read_text(encoding="utf-8"))
            reports.append(EvaluationReport.model_validate(data))
            run_ids.append(eval_file.parent.name)

    if not reports:
        return pd.DataFrame()

    table = compare_reports(reports)
    table.insert(0, "run_id", run_ids)
    return table


def main() -> None:
    """Evaluate selected strategies, save per-run artifacts, and compare."""
    args = _parse_args()
    settings = Settings()
    runs_root = args.output_dir / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)

    labels = load_labels(args.labels)
    labeled_ids = set(labels["nota_id"].tolist())
    all_redacted = _get_redacted_notes(
        args.notes,
        args.redacted_cache,
        settings,
        refresh=args.refresh_redaction,
    )
    target_notes = [n for n in all_redacted if n.note_id in labeled_ids]
    multiple = len(args.strategies) > 1

    for strategy in args.strategies:
        extractor = _build_extractor(strategy, settings)
        pipeline = ScreeningPipeline(extractor=extractor)

        results = []
        total = len(target_notes)
        for idx, note in enumerate(target_notes, start=1):
            print(
                f"[{strategy}] {idx}/{total}: {note.note_id}",
                flush=True,
            )
            results.append(pipeline.screen_redacted(note))

        in_cost = settings.llm_input_cost_per_1m if strategy == "llm" else 0.0
        out_cost = (
            settings.llm_output_cost_per_1m if strategy == "llm" else 0.0
        )
        report = evaluate_predictions(
            results,
            labels,
            input_cost_per_1m=in_cost,
            output_cost_per_1m=out_cost,
        )

        run_name = _build_run_name(
            extractor.name,
            args.run_id,
            multiple=multiple,
        )
        run_dir = runs_root / run_name
        run_dir.mkdir(parents=True, exist_ok=True)

        save_screening_results_json(results, run_dir / "predictions.json")
        save_screening_results_csv(results, run_dir / "predictions.csv")
        (run_dir / "evaluation.json").write_text(
            json.dumps(
                report.model_dump(mode="json"), ensure_ascii=False, indent=2
            ),
            encoding="utf-8",
        )

        cases = collect_error_cases(results, labels)
        patterns = summarize_criterion_errors(results, labels)
        md_summary = format_error_summary_markdown(cases, patterns)
        (run_dir / "error_analysis.md").write_text(
            md_summary, encoding="utf-8"
        )
        _save_run_metadata(
            run_dir,
            strategy=strategy,
            extractor_name=extractor.name,
            settings=settings,
            note_count=len(target_notes),
        )
        print(f"Saved evaluation run: {run_dir}")

    comparison = _rebuild_comparison_table(runs_root)
    comp_path = args.output_dir / "evaluation_comparison.csv"
    comparison.to_csv(comp_path, index=False, encoding="utf-8")

    print("\n" + comparison.to_string(index=False))
    print(f"\nSaved comparison table: {comp_path}")


if __name__ == "__main__":
    main()
