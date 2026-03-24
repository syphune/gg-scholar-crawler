from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from scholar_crawler.models import ScholarResultRecord


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36"
)
PDF_HREF_RE = re.compile(r"""(?:href|src)=["']([^"']+\.pdf(?:\?[^"']*)?)["']""", re.IGNORECASE)
CITATION_PDF_RE = re.compile(
    r"""<meta[^>]+name=["']citation_pdf_url["'][^>]+content=["']([^"']+)["']""",
    re.IGNORECASE,
)


@dataclass
class FetchResult:
    content: Optional[bytes]
    content_type: str
    status_code: int = 200
    final_url: str = ""


@dataclass
class BrowserDownloadResult:
    downloaded: bool
    pdf_url: str = ""
    error_reason: str = ""


def sanitize_filename(name: str, max_len: int = 120) -> str:
    cleaned = re.sub(r'[\\/*?:"<>|]', "", name)
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    return (cleaned[:max_len] or "paper") + ".pdf"


def is_pdf_url(url: str) -> bool:
    return urlparse(url).path.lower().endswith(".pdf")


def extract_pdf_candidates(html: str, base_url: str) -> List[str]:
    candidates: List[str] = []
    meta_match = CITATION_PDF_RE.search(html)
    if meta_match:
        candidates.append(urljoin(base_url, meta_match.group(1)))
    for match in PDF_HREF_RE.findall(html):
        candidates.append(urljoin(base_url, match))

    deduped: List[str] = []
    seen = set()
    for candidate in candidates:
        if candidate not in seen:
            deduped.append(candidate)
            seen.add(candidate)
    return deduped


def fetch_url(url: str, timeout: int = 30, referer: str = "") -> FetchResult:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:  # nosec B310 - best-effort PDF fetch from crawl targets
        content = response.read()
        content_type = response.headers.get("Content-Type", "")
        status_code = getattr(response, "status", 200)
        final_url = getattr(response, "url", url)
    return FetchResult(content=content, content_type=content_type, status_code=status_code, final_url=final_url)


def looks_like_pdf(content: bytes, content_type: str) -> bool:
    return content.startswith(b"%PDF") or "application/pdf" in content_type.lower()


def try_write_pdf(content: bytes, content_type: str, destination: Path, record: ScholarResultRecord, source_url: str) -> bool:
    if content and looks_like_pdf(content, content_type):
        destination.write_bytes(content)
        record.pdf_status = "pdf_downloaded"
        record.pdf_url = source_url
        record.pdf_path = str(destination)
        record.pdf_error_reason = ""
        return True
    return False


def fetch_pdf_for_record(
    record: ScholarResultRecord,
    pdf_dir: Path,
    timeout: int = 30,
    fetcher: Optional[Callable[..., FetchResult]] = None,
    browser_downloader: Optional[Callable[..., BrowserDownloadResult]] = None,
) -> ScholarResultRecord:
    pdf_dir.mkdir(parents=True, exist_ok=True)
    primary_url = record.scholar_pdf_url or record.result_url
    if not primary_url:
        record.pdf_status = "pdf_not_found"
        return record

    active_fetcher = fetcher or fetch_url

    try:
        destination = pdf_dir / sanitize_filename(record.title)
        if browser_downloader is not None:
            direct_attempt = browser_downloader(
                primary_url,
                destination=destination,
                timeout=timeout,
                referer=record.result_url or primary_url,
            )
            if direct_attempt.downloaded:
                record.pdf_status = "pdf_downloaded"
                record.pdf_url = direct_attempt.pdf_url or primary_url
                record.pdf_path = str(destination)
                record.pdf_error_reason = ""
                return record
            if direct_attempt.error_reason:
                record.pdf_error_reason = direct_attempt.error_reason

        if is_pdf_url(primary_url):
            direct_result = active_fetcher(primary_url, timeout=timeout, referer=record.result_url or primary_url)
            if try_write_pdf(direct_result.content or b"", direct_result.content_type, destination, record, direct_result.final_url or primary_url):
                return record
            if direct_result.status_code >= 400:
                record.pdf_error_reason = f"http {direct_result.status_code} for direct pdf url"
            elif direct_result.content:
                record.pdf_error_reason = f"non-pdf content-type: {direct_result.content_type or 'unknown'}"

        landing_result = active_fetcher(primary_url, timeout=timeout, referer=record.result_url or primary_url)
        landing_content = landing_result.content
        landing_type = landing_result.content_type
        if landing_result.status_code >= 400:
            record.pdf_status = "pdf_failed"
            record.pdf_error_reason = f"http {landing_result.status_code} for landing page"
            return record
        if not landing_content:
            record.pdf_status = "pdf_not_found"
            if not record.pdf_error_reason:
                record.pdf_error_reason = "empty landing response"
            return record
        if try_write_pdf(landing_content, landing_type, destination, record, landing_result.final_url or primary_url):
            return record

        html = landing_content.decode("utf-8", errors="ignore")
        base_url = landing_result.final_url or primary_url
        candidates = extract_pdf_candidates(html, base_url)

        seen = set()
        deduped_candidates: List[str] = []
        for candidate in candidates:
            if candidate not in seen:
                deduped_candidates.append(candidate)
                seen.add(candidate)

        for candidate in deduped_candidates:
            if browser_downloader is not None:
                download_attempt = browser_downloader(
                    candidate,
                    destination=destination,
                    timeout=timeout,
                    referer=base_url,
                )
                if download_attempt.downloaded:
                    record.pdf_status = "pdf_downloaded"
                    record.pdf_url = download_attempt.pdf_url or candidate
                    record.pdf_path = str(destination)
                    record.pdf_error_reason = ""
                    return record
                if download_attempt.error_reason:
                    record.pdf_error_reason = download_attempt.error_reason
            try:
                pdf_result = active_fetcher(candidate, timeout=timeout, referer=base_url)
            except Exception as exc:
                record.pdf_error_reason = f"{type(exc).__name__}: {exc}"
                continue
            if try_write_pdf(pdf_result.content or b"", pdf_result.content_type, destination, record, pdf_result.final_url or candidate):
                return record
            if pdf_result.status_code >= 400:
                record.pdf_error_reason = f"http {pdf_result.status_code} for candidate url"

        record.pdf_status = "pdf_not_found"
        if not record.pdf_error_reason:
            record.pdf_error_reason = "no downloadable pdf discovered"
        return record
    except Exception as exc:
        record.pdf_status = "pdf_failed"
        record.pdf_error_reason = f"{type(exc).__name__}: {exc}"
        return record
