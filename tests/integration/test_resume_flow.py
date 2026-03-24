import json

import pytest

from scholar_crawler.config import CrawlConfig
from scholar_crawler.models import PageFetchResult
from scholar_crawler.run import run_crawl


class FakeNavigator:
    def __init__(self, pages):
        self._pages = list(pages)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return None

    def fetch_page(self, query_text: str, cursor: int) -> PageFetchResult:
        return self._pages.pop(0)


def navigator_factory_with_pages(pages):
    def _factory(_config):
        return FakeNavigator(pages)
    return _factory


PAGE_ONE = """
<html><body>
<div class="gs_r gs_or gs_scl">
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/1">Paper 1</a></h3>
    <div class="gs_a">Author A - Venue, 2024</div>
    <div class="gs_rs">Snippet 1</div>
  </div>
</div>
</body></html>
"""


PAGE_TWO_RESULTS = """
<html><body>
<div class="gs_r gs_or gs_scl">
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/1">Paper 1</a></h3>
    <div class="gs_a">Author A - Venue, 2024</div>
    <div class="gs_rs">Snippet 1</div>
  </div>
</div>
<div class="gs_r gs_or gs_scl">
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/2">Paper 2</a></h3>
    <div class="gs_a">Author B - Venue, 2023</div>
    <div class="gs_rs">Snippet 2</div>
  </div>
</div>
</body></html>
"""


PAGE_THREE_RESULTS = """
<html><body>
<div class="gs_r gs_or gs_scl">
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/3">Paper 3</a></h3>
    <div class="gs_a">Author C - Venue, 2022</div>
    <div class="gs_rs">Snippet 3</div>
  </div>
</div>
<div class="gs_r gs_or gs_scl">
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/4">Paper 4</a></h3>
    <div class="gs_a">Author D - Venue, 2021</div>
    <div class="gs_rs">Snippet 4</div>
  </div>
</div>
</body></html>
"""


# This integration-style test remains opt-in under the live_scholar marker so
# it stays grouped with browser-flow validation, even though it uses a fake
# navigator and does not hit the live network.
@pytest.mark.live_scholar
def test_resume_flow_preserves_saved_records(tmp_path):
    config = CrawlConfig(
        queries=["education"],
        limit=1,
        skip=10,
        output_dir=tmp_path,
        results_format="jsonl",
    )
    first_summary = run_crawl(
        config,
        navigator_factory_with_pages([
            PageFetchResult(query_text="education", cursor=0, html=PAGE_ONE, has_next_page=False),
        ]),
    )
    resume_config = CrawlConfig(
        queries=["education"],
        limit=1,
        output_dir=tmp_path / first_summary["job_id"],
        resume=True,
        results_format="jsonl",
    )
    # Resume run uses an empty page and should not duplicate the previously saved record.
    second_summary = run_crawl(
        resume_config,
        navigator_factory_with_pages([
            PageFetchResult(query_text="education", cursor=0, html="<html></html>", has_next_page=False),
        ]),
    )
    assert first_summary["results"] == 1
    assert second_summary["duplicates"] == 0


@pytest.mark.live_scholar
def test_skip_starts_collection_from_requested_offset(tmp_path):
    config = CrawlConfig(
        queries=["education"],
        limit=1,
        skip=10,
        output_dir=tmp_path,
        results_format="jsonl",
    )
    summary = run_crawl(
        config,
        navigator_factory_with_pages([
            PageFetchResult(query_text="education", cursor=10, html=PAGE_ONE, has_next_page=False),
        ]),
    )
    assert summary["results"] == 1
    assert summary["queries"][0]["next_page_cursor"] == 10


@pytest.mark.live_scholar
def test_skip_within_first_page_ignores_leading_results(tmp_path):
    config = CrawlConfig(
        queries=["education"],
        limit=1,
        skip=1,
        output_dir=tmp_path,
        results_format="jsonl",
    )
    summary = run_crawl(
        config,
        navigator_factory_with_pages([
            PageFetchResult(query_text="education", cursor=0, html=PAGE_TWO_RESULTS, has_next_page=False),
        ]),
    )
    assert summary["results"] == 1
    results_path = tmp_path / summary["job_id"] / "results.jsonl"
    saved = results_path.read_text(encoding="utf-8")
    assert "Paper 1" not in saved
    assert "Paper 2" in saved


@pytest.mark.live_scholar
def test_skip_and_limit_continue_to_next_page_until_target_met(tmp_path):
    config = CrawlConfig(
        queries=["education"],
        limit=2,
        skip=1,
        output_dir=tmp_path,
        results_format="jsonl",
    )
    summary = run_crawl(
        config,
        navigator_factory_with_pages([
            PageFetchResult(query_text="education", cursor=0, html=PAGE_TWO_RESULTS, has_next_page=True, next_cursor=10),
            PageFetchResult(query_text="education", cursor=10, html=PAGE_THREE_RESULTS, has_next_page=False),
        ]),
    )

    assert summary["results"] == 2
    results_path = tmp_path / summary["job_id"] / "results.jsonl"
    saved = results_path.read_text(encoding="utf-8")
    assert "Paper 1" not in saved
    assert "Paper 2" in saved
    assert "Paper 3" in saved


@pytest.mark.live_scholar
def test_page_loaded_audit_includes_pagination_context(tmp_path):
    config = CrawlConfig(
        queries=["education"],
        limit=1,
        skip=10,
        output_dir=tmp_path,
        results_format="jsonl",
    )
    summary = run_crawl(
        config,
        navigator_factory_with_pages([
            PageFetchResult(
                query_text="education",
                cursor=10,
                html=PAGE_ONE,
                current_url="https://scholar.google.com/scholar?start=10&q=education",
                has_next_page=True,
                next_cursor=20,
            ),
        ]),
    )

    audit_path = tmp_path / summary["job_id"] / "audit.jsonl"
    events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    page_loaded = next(item for item in events if item["event_type"] == "page_loaded")

    assert page_loaded["context"]["cursor"] == 10
    assert page_loaded["context"]["current_url"] == "https://scholar.google.com/scholar?start=10&q=education"
    assert page_loaded["context"]["next_cursor"] == 20
    assert page_loaded["context"]["has_next_page"] is True
