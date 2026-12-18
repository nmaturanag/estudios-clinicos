"""CLI script to run the clinical screening pipeline on raw notes."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from clinical_screener.config import Settings
from clinical_screener.extraction.base import BaseExtractor
from clinical_screener.extraction.keyword_baseline import (
    KeywordBaselineExtractor,
)
from clinical_screener.extraction.llm_extractor import LLMExtractor
from clinical_screener.io.loaders import load_clinical_notes
from clinical_screener.io.storage import (
    load_redacted_notes,
    save_alerts,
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


def _build_run_name(extractor_name: str, run_id: str | None) -> str:
    """Create a unique run directory name from an optional run_id."""
    if run_id:
        return _sanitize_slug(run_id)
    stamp = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
    return f"{stamp}_{_sanitize_slug(extractor_name)}"


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the screening script."""
    parser = argparse.ArgumentParser(
        description="Run EST-01 clinical screening pipeline.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/01_raw/notas_clinicas.csv"),
        help="Path to raw clinical notes CSV.",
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
        help="Base directory for screening runs.",
    )
    parser.add_argument(
        "--strategy",
        choices=("baseline", "llm"),
        default="llm",
        help="Extraction strategy to execute.",
    )
    parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Optional custom label for the output run folder.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max number of notes to process.",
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
    input_path: Path,
    cache_path: Path,
    settings: Settings,
    *,
    refresh: bool,
) -> list[RedactedNote]:
    """Load cached redacted notes or redact raw notes and save the cache."""
    if cache_path.exists() and not refresh:
        return load_redacted_notes(cache_path)

    raw_notes = load_clinical_notes(input_path)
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
    """Write run configuration metadata as JSON."""
    meta = {
        "timestamp_utc": datetime.now(tz=UTC).isoformat(),
        "mode": "screening",
        "strategy": strategy,
        "extractor_name": extractor_name,
        "notes_processed": note_count,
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


def main() -> None:
    """Run screening and persist JSON, CSV, alerts, and run metadata."""
    args = _parse_args()
    settings = Settings()

    redacted_notes = _get_redacted_notes(
        args.input,
        args.redacted_cache,
        settings,
        refresh=args.refresh_redaction,
    )
    if args.limit is not None:
        redacted_notes = redacted_notes[: args.limit]

    extractor = _build_extractor(args.strategy, settings)
    pipeline = ScreeningPipeline(extractor=extractor)

    results = []
    total = len(redacted_notes)
    for idx, note in enumerate(redacted_notes, start=1):
        print(
            f"[{args.strategy}] {idx}/{total}: {note.note_id}",
            flush=True,
        )
        results.append(pipeline.screen_redacted(note))

    run_name = _build_run_name(extractor.name, args.run_id)
    run_dir = args.output_dir / "runs" / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    json_path = save_screening_results_json(results, run_dir / "screening.json")
    csv_path = save_screening_results_csv(results, run_dir / "screening.csv")
    alerts = [res.alert for res in results if res.alert is not None]
    alerts_path = save_alerts(alerts, run_dir / "alerts.json")
    _save_run_metadata(
        run_dir,
        strategy=args.strategy,
        extractor_name=extractor.name,
        settings=settings,
        note_count=len(results),
    )

    counts = Counter(res.decision.result.value for res in results)
    print(f"Run folder: {run_dir}")
    print(f"Strategy: {extractor.name} | Notes processed: {len(results)}")
    print(f"Results distribution: {dict(counts)}")
    print(f"Alerts generated: {len(alerts)}")
    print(f"Saved JSON: {json_path}")
    print(f"Saved CSV: {csv_path}")
    print(f"Saved alerts: {alerts_path}")


if __name__ == "__main__":
    main()
