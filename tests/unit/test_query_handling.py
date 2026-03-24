import json
from pathlib import Path

import pytest

from scholar_crawler.cli import parse_args
from scholar_crawler.config import normalize_queries, validate_limit, validate_results_format, validate_skip
from scholar_crawler.models import ScholarResultRecord
from scholar_crawler.storage.artifacts import write_results


def test_normalize_queries_preserves_boolean_and_unicode() -> None:
    query = '("digital learning materials" OR "học liệu số") AND ("education" OR "giáo dục")'
    assert normalize_queries([query]) == [query]


def test_validate_limit_rejects_out_of_range_values() -> None:
    with pytest.raises(ValueError):
        validate_limit(101)


def test_parse_args_supports_repeated_multilingual_queries() -> None:
    config = parse_args([
        "--query",
        '"digital learning materials"',
        "--query",
        '"học liệu số"',
        "--limit",
        "10",
    ])
    assert config.queries == ['"digital learning materials"', '"học liệu số"']
    assert config.limit == 10


def test_validate_results_format_accepts_documented_values() -> None:
    assert validate_results_format("both") == "both"


def test_validate_skip_rejects_negative_values() -> None:
    with pytest.raises(ValueError):
        validate_skip(-1)


def test_write_results_preserves_unicode_in_jsonl_and_csv(tmp_path: Path) -> None:
    record = ScholarResultRecord(
        record_id="abc",
        job_id="job-1",
        query_text='"học liệu số"',
        rank=1,
        title="Học liệu số trong giáo dục",
        authors_text="Nguyễn A",
        source_text="Tạp chí Giáo dục",
        year="2024",
        result_url="https://example.org",
        snippet="Tài liệu song ngữ",
        discovered_at="2026-03-24T00:00:00+00:00",
        pdf_url="https://example.org/paper.pdf",
        pdf_path=str(tmp_path / "paper.pdf"),
        pdf_status="pdf_downloaded",
    )
    written = write_results(tmp_path, [record], "both")
    jsonl_text = Path(written["jsonl"]).read_text(encoding="utf-8")
    csv_text = Path(written["csv"]).read_text(encoding="utf-8-sig")
    assert "Học liệu số trong giáo dục" in jsonl_text
    assert "Nguyễn A" in csv_text
    loaded = json.loads(jsonl_text.strip())
    assert loaded["query_text"] == '"học liệu số"'
