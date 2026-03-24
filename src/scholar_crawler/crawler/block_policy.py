from __future__ import annotations

import time
from dataclasses import dataclass

from scholar_crawler.models import CrawlEvent, EventSeverity, EventType, PageFetchResult


BLOCK_TOKENS = (
    "unusual traffic",
    "not a robot",
    "verify you are human",
    "detected unusual traffic",
    "/sorry/",
    "recaptcha",
)


@dataclass
class BlockDecision:
    blocked: bool
    reason: str = ""
    pause_seconds: float = 0.0


def detect_block(fetch_result: PageFetchResult) -> BlockDecision:
    if fetch_result.blocked:
        return BlockDecision(True, fetch_result.block_reason or "navigator flagged block")

    haystack = " ".join(
        value.casefold()
        for value in [fetch_result.page_title, fetch_result.current_url, fetch_result.html[:4000]]
        if value
    )
    for token in BLOCK_TOKENS:
        if token in haystack:
            return BlockDecision(True, f"matched block token: {token}")
    if not fetch_result.html.strip():
        return BlockDecision(True, "empty response body")
    return BlockDecision(False)


def apply_backoff(seconds: float) -> None:
    if seconds > 0:
        time.sleep(seconds)


def make_block_event(job_id: str, query_text: str, reason: str, event_at: str) -> CrawlEvent:
    return CrawlEvent(
        event_id=f"{job_id}-block-{int(time.time() * 1000)}",
        job_id=job_id,
        query_text=query_text,
        event_type=EventType.BLOCK_DETECTED,
        severity=EventSeverity.WARNING,
        message="Likely blocking or challenge detected",
        event_at=event_at,
        context={"reason": reason},
    )
