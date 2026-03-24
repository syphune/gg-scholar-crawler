from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from scholar_crawler.config import (
    CrawlConfig,
    normalize_queries,
    validate_limit,
    validate_results_format,
    validate_skip,
)
from scholar_crawler.crawler.browser_session import BrowserSession
from scholar_crawler.crawler.scholar_navigator import ScholarNavigator
from scholar_crawler.run import run_crawl


class NavigatorRuntime:
    def __init__(self, config: CrawlConfig) -> None:
        self._config = config
        self._session = None  # type: Optional[BrowserSession]

    def __enter__(self) -> ScholarNavigator:
        self._session = BrowserSession(
            headful=self._config.headful,
            timeout_ms=self._config.timeout_ms,
            manual_observe=self._config.manual_observe,
        )
        self._session.__enter__()
        return ScholarNavigator(browser_session=self._session)

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._session:
            self._session.__exit__(exc_type, exc, tb)
            self._session = None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Crawl Google Scholar result-page metadata by keyword.")
    parser.add_argument("--query", action="append", required=True, help="Exact Google Scholar query. Repeat for multiple queries.")
    parser.add_argument("--limit", type=int, required=True, help="Maximum number of results to collect per query (1-100).")
    parser.add_argument("--skip", type=int, default=0, help="Number of results to skip before collection starts for each query.")
    parser.add_argument("--output-dir", default="runs", help="Directory to store run artifacts.")
    parser.add_argument("--resume", action="store_true", help="Resume from saved state in the output directory.")
    browser_mode = parser.add_mutually_exclusive_group()
    browser_mode.add_argument(
        "--headful",
        dest="headful",
        action="store_true",
        help="Run with a visible browser window. This is the default behavior.",
    )
    browser_mode.add_argument(
        "--headless",
        dest="headful",
        action="store_false",
        help="Run without showing the browser window.",
    )
    parser.set_defaults(headful=True)
    parser.add_argument(
        "--manual-observe",
        action="store_true",
        help="Pause before sensitive browser clicks so you can observe and confirm them in the terminal.",
    )
    parser.add_argument("--format", default="both", help="Result artifact format: jsonl, csv, or both.")
    parser.add_argument("--log-level", default="INFO", help="Audit log verbosity label.")
    return parser


def parse_args(argv: Optional[List[str]] = None) -> CrawlConfig:
    args = build_parser().parse_args(argv)
    return CrawlConfig(
        queries=normalize_queries(args.query),
        limit=validate_limit(args.limit),
        skip=validate_skip(args.skip),
        output_dir=Path(args.output_dir),
        resume=args.resume,
        headful=args.headful,
        manual_observe=args.manual_observe,
        results_format=validate_results_format(args.format),
        log_level=args.log_level.upper(),
    )


def main(argv: Optional[List[str]] = None) -> int:
    try:
        config = parse_args(argv)
        summary = run_crawl(config, NavigatorRuntime)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Job ID: {summary['job_id']}")
    print(f"Final status: {summary['status']}")
    print(f"Unique records saved: {summary['results']}")
    print(f"Duplicates skipped: {summary['duplicates']}")
    print(f"PDF downloaded: {summary['pdf_downloaded']}")
    print(f"PDF not found: {summary['pdf_not_found']}")
    print(f"PDF failed: {summary['pdf_failed']}")
    print(f"Output directory: {summary['output_dir']}")
    print(f"Audit artifact: {summary['audit_path']}")
    print(f"Resume state: {summary['state_path']}")
    return 0 if summary["status"] in {"completed", "partial"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
