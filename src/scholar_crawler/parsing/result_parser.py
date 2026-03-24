from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import parse_qs, urlparse

from scholar_crawler.models import ScholarResultRecord, make_record_id


RESULT_BLOCK_START_RE = re.compile(r'<div[^>]+class="[^"]*\bgs_r\b[^"]*\bgs_or\b[^"]*\bgs_scl\b[^"]*"[^>]*>', re.DOTALL)
H3_LINK_RE = re.compile(r"<h3[^>]*>.*?<a[^>]+href=\"([^\"]+)\"[^>]*>(.*?)</a>.*?</h3>", re.DOTALL)
TITLE_TEXT_RE = re.compile(r"<h3[^>]*>(.*?)</h3>", re.DOTALL)
META_RE = re.compile(r'<div[^>]+class="[^"]*\bgs_a\b[^"]*"[^>]*>(.*?)</div>', re.DOTALL)
SNIPPET_RE = re.compile(r'<div[^>]+class="[^"]*\bgs_rs\b[^"]*"[^>]*>(.*?)</div>', re.DOTALL)
SCHOLAR_PDF_RE = re.compile(r'<div[^>]+class="[^"]*\bgs_or_ggsm\b[^"]*"[^>]*>.*?<a[^>]+href="([^"]+)"', re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


@dataclass
class ParsedResult:
    title: str
    result_url: str
    scholar_pdf_url: str
    authors_text: str
    source_text: str
    year: str
    snippet: str


def strip_tags(value: str) -> str:
    clean = TAG_RE.sub(" ", value)
    clean = html_lib.unescape(clean)
    return WHITESPACE_RE.sub(" ", clean).strip()


def extract_real_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.netloc.endswith("google.com") and parsed.path == "/url":
        candidate = parse_qs(parsed.query).get("url")
        if candidate:
            return candidate[0]
    return url


def parse_result_blocks(html: str) -> List[str]:
    starts = [match.start() for match in RESULT_BLOCK_START_RE.finditer(html)]
    if not starts:
        return []
    starts.append(len(html))
    blocks = []
    for index in range(len(starts) - 1):
        blocks.append(html[starts[index]:starts[index + 1]])
    return blocks


def parse_result_block(block_html: str) -> Optional[ParsedResult]:
    title_match = H3_LINK_RE.search(block_html)
    if title_match:
        result_url = extract_real_url(html_lib.unescape(title_match.group(1)))
        title = strip_tags(title_match.group(2))
    else:
        result_url = ""
        title_fallback = TITLE_TEXT_RE.search(block_html)
        title = strip_tags(title_fallback.group(1)) if title_fallback else ""
    if not title:
        return None

    meta_text = strip_tags(META_RE.search(block_html).group(1)) if META_RE.search(block_html) else ""
    snippet = strip_tags(SNIPPET_RE.search(block_html).group(1)) if SNIPPET_RE.search(block_html) else ""
    scholar_pdf_match = SCHOLAR_PDF_RE.search(block_html)
    scholar_pdf_url = extract_real_url(html_lib.unescape(scholar_pdf_match.group(1))) if scholar_pdf_match else ""
    year_match = YEAR_RE.search(meta_text)
    year = year_match.group(0) if year_match else ""

    if " - " in meta_text:
        authors_text, source_text = meta_text.split(" - ", 1)
    else:
        authors_text, source_text = meta_text, ""

    return ParsedResult(
        title=title,
        result_url=result_url,
        scholar_pdf_url=scholar_pdf_url,
        authors_text=authors_text,
        source_text=source_text,
        year=year,
        snippet=snippet,
    )


def parse_results_html(html: str, *, query_text: str, job_id: str, starting_rank: int = 1) -> List[ScholarResultRecord]:
    records: List[ScholarResultRecord] = []
    for offset, block in enumerate(parse_result_blocks(html)):
        parsed = parse_result_block(block)
        if not parsed:
            continue
        rank = starting_rank + offset
        record_id = make_record_id(
            parsed.title,
            parsed.authors_text,
            parsed.source_text,
            parsed.year,
            parsed.result_url,
        )
        records.append(
            ScholarResultRecord(
                record_id=record_id,
                job_id=job_id,
                query_text=query_text,
                rank=rank,
                title=parsed.title,
                authors_text=parsed.authors_text,
                source_text=parsed.source_text,
                year=parsed.year,
                result_url=parsed.result_url,
                scholar_pdf_url=parsed.scholar_pdf_url,
                snippet=parsed.snippet,
            )
        )
    return records
