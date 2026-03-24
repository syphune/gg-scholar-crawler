from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, Iterable, List

from scholar_crawler.models import CrawlEvent, ScholarResultRecord


RESULT_FIELDS = [
    "record_id",
    "job_id",
    "query_text",
    "rank",
    "title",
    "authors_text",
    "source_text",
    "year",
    "result_url",
    "scholar_pdf_url",
    "snippet",
    "discovered_at",
    "duplicate_of",
    "pdf_url",
    "pdf_path",
    "pdf_status",
    "pdf_error_reason",
]


def ensure_output_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def append_jsonl(path: Path, rows: Iterable[dict]) -> None:
    ensure_output_dir(path.parent)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def append_csv(path: Path, rows: Iterable[dict], fieldnames: List[str]) -> None:
    ensure_output_dir(path.parent)
    file_exists = path.exists()
    with path.open("a", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_results(
    output_dir: Path,
    records: Iterable[ScholarResultRecord],
    results_format: str,
) -> Dict[str, str]:
    output_dir = ensure_output_dir(output_dir)
    record_dicts = [record.to_dict() for record in records]
    written: Dict[str, str] = {}

    if results_format in {"jsonl", "both"} and record_dicts:
        jsonl_path = output_dir / "results.jsonl"
        append_jsonl(jsonl_path, record_dicts)
        written["jsonl"] = str(jsonl_path)

    if results_format in {"csv", "both"} and record_dicts:
        csv_path = output_dir / "results.csv"
        append_csv(csv_path, record_dicts, RESULT_FIELDS)
        written["csv"] = str(csv_path)

    if results_format in {"jsonl", "both"} and not record_dicts:
        jsonl_path = output_dir / "results.jsonl"
        if not jsonl_path.exists():
            jsonl_path.touch()
        written["jsonl"] = str(jsonl_path)

    if results_format in {"csv", "both"} and not record_dicts:
        csv_path = output_dir / "results.csv"
        if not csv_path.exists():
            with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS)
                writer.writeheader()
        written["csv"] = str(csv_path)

    return written


def append_audit_event(path: Path, event: CrawlEvent) -> None:
    append_jsonl(path, [event.to_dict()])
