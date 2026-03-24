from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List
from uuid import uuid4

from scholar_crawler.config import CrawlConfig
from scholar_crawler.crawler.block_policy import apply_backoff, detect_block, make_block_event
from scholar_crawler.models import (
    CrawlEvent,
    CrawlJob,
    CrawlStatus,
    EventSeverity,
    EventType,
    PageFetchResult,
    QueryProgress,
    ResumeState,
    ScholarResultRecord,
)
from scholar_crawler.parsing.result_parser import parse_results_html
from scholar_crawler.storage.artifacts import append_audit_event, ensure_output_dir, write_results
from scholar_crawler.storage.pdf_downloader import fetch_pdf_for_record, fetch_url
from scholar_crawler.storage.state_store import load_resume_state, save_resume_state


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class RunArtifacts:
    job: CrawlJob
    state_path: Path
    audit_path: Path
    results_dir: Path


def prepare_job(config: CrawlConfig) -> RunArtifacts:
    job_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    root_dir = ensure_output_dir(config.output_dir)
    results_dir = ensure_output_dir(root_dir / job_id)
    audit_path = results_dir / "audit.jsonl"
    state_path = results_dir / "state.json"
    job = CrawlJob(
        job_id=job_id,
        queries=list(config.queries),
        requested_limit_per_query=config.limit,
        status=CrawlStatus.PENDING,
        started_at=utc_now(),
        output_dir=str(results_dir),
        results_artifact_path=str(results_dir / "results.jsonl"),
        audit_artifact_path=str(audit_path),
        state_artifact_path=str(state_path),
    )
    return RunArtifacts(job=job, state_path=state_path, audit_path=audit_path, results_dir=results_dir)


def event(job_id: str, query_text: str, event_type: EventType, severity: EventSeverity, message: str, **context) -> CrawlEvent:
    return CrawlEvent(
        event_id=f"{job_id}-{event_type.value}-{uuid4().hex[:8]}",
        job_id=job_id,
        query_text=query_text,
        event_type=event_type,
        severity=severity,
        message=message,
        event_at=utc_now(),
        context=context,
    )


def enrich_records_with_pdfs(
    records: List[ScholarResultRecord],
    *,
    pdf_dir: Path,
    max_workers: int,
    fetcher=None,
    browser_downloader=None,
) -> List[ScholarResultRecord]:
    if not records:
        return []

    worker_count = max(1, min(max_workers, len(records)))
    # Keep Playwright-backed fetching on a single worker because the sync Playwright
    # client is not safe to fan out through threads in this runtime.
    if fetcher is not None or browser_downloader is not None:
        worker_count = 1

    if worker_count == 1:
        return [
            fetch_pdf_for_record(
                record,
                pdf_dir,
                fetcher=fetcher or fetch_url,
                browser_downloader=browser_downloader,
            )
            for record in records
        ]

    updated_by_id: Dict[str, ScholarResultRecord] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {
            executor.submit(fetch_pdf_for_record, record, pdf_dir, 30, fetcher or fetch_url, browser_downloader): record.record_id
            for record in records
        }
        for future in as_completed(futures):
            record_id = futures[future]
            updated_by_id[record_id] = future.result()

    return [updated_by_id.get(record.record_id, record) for record in records]


def run_crawl(config: CrawlConfig, navigator_factory) -> Dict:
    artifacts = prepare_job(config)
    job = artifacts.job
    state = load_resume_state(artifacts.state_path) if config.resume else None
    if state:
        progress_entries = state.queries
        saved_record_ids = set(state.saved_records)
    else:
        progress_entries = [
            QueryProgress(
                query_text=query,
                target_limit=config.limit,
                skip_remaining=config.skip % 10,
                next_page_cursor=(config.skip // 10) * 10,
                last_visible_rank=(config.skip // 10) * 10,
            )
            for query in config.queries
        ]
        saved_record_ids = set()

    append_audit_event(
        artifacts.audit_path,
        event(job.job_id, "", EventType.JOB_STARTED, EventSeverity.INFO, "Crawl job started", queries=config.queries),
    )
    if state:
        append_audit_event(
            artifacts.audit_path,
            event(job.job_id, "", EventType.RESUMED, EventSeverity.INFO, "Resumed crawl from saved state"),
        )

    all_new_records = []  # type: List[ScholarResultRecord]
    summary = {"job_id": job.job_id, "results": 0, "duplicates": 0, "status": CrawlStatus.COMPLETED.value}
    summary["pdf_downloaded"] = 0
    summary["pdf_not_found"] = 0
    summary["pdf_failed"] = 0

    with navigator_factory(config) as navigator:
        browser_fetcher = getattr(getattr(navigator, "browser_session", None), "fetch_url", None)
        browser_downloader = getattr(navigator, "download_pdf_from_current_page", None) or getattr(getattr(navigator, "browser_session", None), "download_pdf", None)
        for progress in progress_entries:
            if progress.collected_count >= progress.target_limit:
                progress.status = CrawlStatus.COMPLETED
                continue

            progress.status = CrawlStatus.RUNNING
            cursor = progress.next_page_cursor
            while progress.collected_count < progress.target_limit:
                fetch_result: PageFetchResult = navigator.fetch_page(progress.query_text, cursor)
                decision = detect_block(fetch_result)
                if decision.blocked:
                    progress.status = CrawlStatus.BLOCKED
                    summary["status"] = CrawlStatus.BLOCKED.value
                    block_event = make_block_event(job.job_id, progress.query_text, decision.reason, utc_now())
                    append_audit_event(artifacts.audit_path, block_event)
                    append_audit_event(
                        artifacts.audit_path,
                        event(
                            job.job_id,
                            progress.query_text,
                            EventType.PAUSE_APPLIED,
                            EventSeverity.WARNING,
                            "Applying controlled backoff before recoverable stop",
                            pause_seconds=config.backoff_seconds,
                        ),
                    )
                    apply_backoff(config.backoff_seconds)
                    save_resume_state(
                        artifacts.state_path,
                        ResumeState(
                            job_id=job.job_id,
                            queries=progress_entries,
                            saved_records=sorted(saved_record_ids),
                            last_updated_at=utc_now(),
                            recoverable_reason=decision.reason,
                        ),
                    )
                    return finalize_run(
                        job=job,
                        results_dir=artifacts.results_dir,
                        audit_path=artifacts.audit_path,
                        state_path=artifacts.state_path,
                        progress_entries=progress_entries,
                        new_records=all_new_records,
                        summary=summary,
                        results_format=config.results_format,
                    )

                append_audit_event(
                    artifacts.audit_path,
                    event(
                        job.job_id,
                        progress.query_text,
                        EventType.PAGE_LOADED,
                        EventSeverity.INFO,
                        "Fetched result page",
                        cursor=cursor,
                        current_url=fetch_result.current_url,
                        next_cursor=fetch_result.next_cursor,
                        has_next_page=fetch_result.has_next_page,
                    ),
                )
                parsed = parse_results_html(
                    fetch_result.html,
                    query_text=progress.query_text,
                    job_id=job.job_id,
                    starting_rank=progress.last_visible_rank + 1,
                )
                if not parsed:
                    progress.status = CrawlStatus.EXHAUSTED
                    break

                if progress.skip_remaining > 0:
                    skipped_here = min(progress.skip_remaining, len(parsed))
                    if skipped_here > 0:
                        progress.last_visible_rank = parsed[skipped_here - 1].rank
                        progress.skip_remaining -= skipped_here
                        parsed = parsed[skipped_here:]
                    if not parsed:
                        progress.next_page_cursor = fetch_result.next_cursor or cursor
                        save_resume_state(
                            artifacts.state_path,
                            ResumeState(
                                job_id=job.job_id,
                                queries=progress_entries,
                                saved_records=sorted(saved_record_ids),
                                last_updated_at=utc_now(),
                            ),
                        )
                        if not fetch_result.has_next_page or fetch_result.next_cursor is None:
                            progress.status = CrawlStatus.EXHAUSTED
                            break
                        cursor = fetch_result.next_cursor
                        time.sleep(config.base_delay_seconds)
                        continue

                new_records = []  # type: List[ScholarResultRecord]
                for record in parsed:
                    if record.record_id in saved_record_ids:
                        summary["duplicates"] += 1
                        append_audit_event(
                            artifacts.audit_path,
                            event(
                                job.job_id,
                                progress.query_text,
                                EventType.DUPLICATE_SKIPPED,
                                EventSeverity.INFO,
                                "Skipped duplicate record",
                                record_id=record.record_id,
                            ),
                        )
                        continue
                    record.discovered_at = utc_now()
                    saved_record_ids.add(record.record_id)
                    new_records.append(record)
                    progress.collected_count += 1
                    progress.last_visible_rank = record.rank
                    if progress.collected_count >= progress.target_limit:
                        break

                new_records = enrich_records_with_pdfs(
                    new_records,
                    pdf_dir=artifacts.results_dir / "pdfs",
                    max_workers=config.pdf_workers,
                    fetcher=browser_fetcher,
                    browser_downloader=browser_downloader,
                )

                for record in new_records:
                    if record.pdf_status == "pdf_downloaded":
                        summary["pdf_downloaded"] += 1
                        append_audit_event(
                            artifacts.audit_path,
                            event(
                                job.job_id,
                                progress.query_text,
                                EventType.PDF_SAVED,
                                EventSeverity.INFO,
                                "Downloaded PDF for result",
                                record_id=record.record_id,
                                pdf_path=record.pdf_path,
                                pdf_url=record.pdf_url,
                            ),
                        )
                    elif record.pdf_status == "pdf_not_found":
                        summary["pdf_not_found"] += 1
                        append_audit_event(
                            artifacts.audit_path,
                            event(
                                job.job_id,
                                progress.query_text,
                                EventType.PDF_NOT_FOUND,
                                EventSeverity.INFO,
                                "No downloadable PDF found for result",
                                record_id=record.record_id,
                                reason=record.pdf_error_reason,
                            ),
                        )
                    else:
                        summary["pdf_failed"] += 1
                        append_audit_event(
                            artifacts.audit_path,
                            event(
                                job.job_id,
                                progress.query_text,
                                EventType.PDF_FAILED,
                                EventSeverity.WARNING,
                                "PDF download attempt failed for result",
                                record_id=record.record_id,
                                reason=record.pdf_error_reason,
                            ),
                        )
                    append_audit_event(
                        artifacts.audit_path,
                        event(
                            job.job_id,
                            progress.query_text,
                            EventType.RESULT_SAVED,
                            EventSeverity.INFO,
                            "Saved result record",
                            record_id=record.record_id,
                        ),
                    )

                all_new_records.extend(new_records)
                summary["results"] += len(new_records)
                write_results(artifacts.results_dir, new_records, config.results_format)

                progress.next_page_cursor = fetch_result.next_cursor or cursor
                save_resume_state(
                    artifacts.state_path,
                    ResumeState(
                        job_id=job.job_id,
                        queries=progress_entries,
                        saved_records=sorted(saved_record_ids),
                        last_updated_at=utc_now(),
                    ),
                )

                if progress.collected_count >= progress.target_limit:
                    progress.status = CrawlStatus.COMPLETED
                    break
                if not fetch_result.has_next_page or fetch_result.next_cursor is None:
                    progress.status = CrawlStatus.EXHAUSTED
                    break

                cursor = fetch_result.next_cursor
                time.sleep(config.base_delay_seconds)

            if progress.status == CrawlStatus.RUNNING:
                progress.status = CrawlStatus.COMPLETED if progress.collected_count >= progress.target_limit else CrawlStatus.PARTIAL

    return finalize_run(
        job=job,
        results_dir=artifacts.results_dir,
        audit_path=artifacts.audit_path,
        state_path=artifacts.state_path,
        progress_entries=progress_entries,
        new_records=all_new_records,
        summary=summary,
        results_format=config.results_format,
    )


def finalize_run(
    *,
    job: CrawlJob,
    results_dir: Path,
    audit_path: Path,
    state_path: Path,
    progress_entries: List[QueryProgress],
    new_records: List[ScholarResultRecord],
    summary: Dict,
    results_format: str,
) -> Dict:
    if not any(progress.status == CrawlStatus.BLOCKED for progress in progress_entries):
        write_results(results_dir, [], results_format)

    statuses = {progress.status for progress in progress_entries}
    if CrawlStatus.BLOCKED in statuses:
        job.status = CrawlStatus.BLOCKED
    elif statuses.issubset({CrawlStatus.COMPLETED}):
        job.status = CrawlStatus.COMPLETED
    elif CrawlStatus.EXHAUSTED in statuses or CrawlStatus.PARTIAL in statuses:
        job.status = CrawlStatus.PARTIAL
    else:
        job.status = CrawlStatus.FAILED

    job.ended_at = utc_now()
    summary["status"] = job.status.value
    summary["output_dir"] = str(results_dir)
    summary["audit_path"] = str(audit_path)
    summary["state_path"] = str(state_path)
    summary["queries"] = [progress.to_dict() for progress in progress_entries]

    append_audit_event(
        audit_path,
        event(job.job_id, "", EventType.JOB_COMPLETED, EventSeverity.INFO, "Crawl job finished", status=job.status.value),
    )
    return summary
