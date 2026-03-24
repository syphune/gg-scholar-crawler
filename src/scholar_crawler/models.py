from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from hashlib import sha1
from typing import Any, Dict, List, Optional


class StrEnum(str, Enum):
    pass


class CrawlStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    INTERRUPTED = "interrupted"
    FAILED = "failed"
    EXHAUSTED = "exhausted"


class EventSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class EventType(StrEnum):
    JOB_STARTED = "job_started"
    PAGE_LOADED = "page_loaded"
    RESULT_SAVED = "result_saved"
    DUPLICATE_SKIPPED = "duplicate_skipped"
    PAUSE_APPLIED = "pause_applied"
    RETRY_APPLIED = "retry_applied"
    BLOCK_DETECTED = "block_detected"
    RESUMED = "resumed"
    PDF_SAVED = "pdf_saved"
    PDF_NOT_FOUND = "pdf_not_found"
    PDF_FAILED = "pdf_failed"
    JOB_COMPLETED = "job_completed"
    JOB_FAILED = "job_failed"


def make_record_id(
    title: str,
    authors_text: str,
    source_text: str,
    year: str | None,
    result_url: str | None,
) -> str:
    parts = [
        title.strip().casefold(),
        authors_text.strip().casefold(),
        source_text.strip().casefold(),
        (year or "").strip(),
        (result_url or "").strip(),
    ]
    return sha1("||".join(parts).encode("utf-8")).hexdigest()


@dataclass
class ScholarResultRecord:
    record_id: str
    job_id: str
    query_text: str
    rank: int
    title: str
    authors_text: str = ""
    source_text: str = ""
    year: str = ""
    result_url: str = ""
    scholar_pdf_url: str = ""
    snippet: str = ""
    discovered_at: str = ""
    duplicate_of: str = ""
    pdf_url: str = ""
    pdf_path: str = ""
    pdf_status: str = "pending"
    pdf_error_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QueryProgress:
    query_text: str
    target_limit: int
    skip_remaining: int = 0
    collected_count: int = 0
    next_page_cursor: int = 0
    last_visible_rank: int = 0
    status: CrawlStatus = CrawlStatus.PENDING

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QueryProgress":
        return cls(
            query_text=data["query_text"],
            target_limit=int(data["target_limit"]),
            skip_remaining=int(data.get("skip_remaining", 0)),
            collected_count=int(data.get("collected_count", 0)),
            next_page_cursor=int(data.get("next_page_cursor", 0)),
            last_visible_rank=int(data.get("last_visible_rank", 0)),
            status=CrawlStatus(data.get("status", CrawlStatus.PENDING.value)),
        )


@dataclass
class CrawlEvent:
    event_id: str
    job_id: str
    query_text: str
    event_type: EventType
    severity: EventSeverity
    message: str
    event_at: str
    context: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["event_type"] = self.event_type.value
        data["severity"] = self.severity.value
        return data


@dataclass
class ResumeState:
    job_id: str
    queries: List[QueryProgress]
    saved_records: List[str]
    last_updated_at: str
    recoverable_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "queries": [query.to_dict() for query in self.queries],
            "saved_records": list(self.saved_records),
            "last_updated_at": self.last_updated_at,
            "recoverable_reason": self.recoverable_reason,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ResumeState":
        return cls(
            job_id=data["job_id"],
            queries=[QueryProgress.from_dict(item) for item in data.get("queries", [])],
            saved_records=list(data.get("saved_records", [])),
            last_updated_at=data.get("last_updated_at", ""),
            recoverable_reason=data.get("recoverable_reason", ""),
        )


@dataclass
class CrawlJob:
    job_id: str
    queries: List[str]
    requested_limit_per_query: int
    status: CrawlStatus
    started_at: str
    ended_at: str = ""
    output_dir: str = ""
    results_artifact_path: str = ""
    audit_artifact_path: str = ""
    state_artifact_path: str = ""

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


@dataclass
class PageFetchResult:
    query_text: str
    cursor: int
    html: str
    current_url: str = ""
    page_title: str = ""
    blocked: bool = False
    block_reason: str = ""
    has_next_page: bool = False
    next_cursor: Optional[int] = None
