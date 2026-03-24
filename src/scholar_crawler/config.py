from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List


DEFAULT_LIMIT = 100
DEFAULT_RESULTS_FORMAT = "both"
DEFAULT_BACKOFF_SECONDS = 8
DEFAULT_TIMEOUT_MS = 30_000
DEFAULT_PDF_WORKERS = 2


@dataclass
class CrawlConfig:
    queries: List[str]
    limit: int = DEFAULT_LIMIT
    skip: int = 0
    output_dir: Path = Path("runs")
    resume: bool = False
    headful: bool = True
    manual_observe: bool = False
    results_format: str = DEFAULT_RESULTS_FORMAT
    log_level: str = "INFO"
    base_delay_seconds: float = 2.0
    backoff_seconds: float = DEFAULT_BACKOFF_SECONDS
    timeout_ms: int = DEFAULT_TIMEOUT_MS
    pdf_workers: int = DEFAULT_PDF_WORKERS


def normalize_queries(values: Iterable[str]) -> List[str]:
    queries = [value for value in (item.strip() for item in values) if value]
    if not queries:
        raise ValueError("At least one non-empty query is required.")
    return queries


def validate_limit(value: int) -> int:
    if not 1 <= value <= 100:
        raise ValueError("Limit must be between 1 and 100.")
    return value


def validate_skip(value: int) -> int:
    if value < 0:
        raise ValueError("Skip must be 0 or greater.")
    return value


def validate_results_format(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in {"jsonl", "csv", "both"}:
        raise ValueError("Format must be one of: jsonl, csv, both.")
    return normalized
