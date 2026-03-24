from pathlib import Path
import time

from scholar_crawler.models import ScholarResultRecord
from scholar_crawler.storage.pdf_downloader import BrowserDownloadResult, FetchResult, extract_pdf_candidates, fetch_pdf_for_record
from scholar_crawler.run import enrich_records_with_pdfs


def test_extract_pdf_candidates_prefers_meta_and_links() -> None:
    html = """
    <html><head>
      <meta name="citation_pdf_url" content="/paper.pdf" />
    </head>
    <body>
      <a href="files/appendix.pdf">PDF</a>
    </body></html>
    """
    candidates = extract_pdf_candidates(html, "https://example.org/article")
    assert candidates == [
        "https://example.org/paper.pdf",
        "https://example.org/files/appendix.pdf",
    ]


def test_fetch_pdf_for_record_marks_not_found_when_no_url(tmp_path: Path) -> None:
    record = ScholarResultRecord(
        record_id="r1",
        job_id="job",
        query_text="education",
        rank=1,
        title="No URL",
    )
    updated = fetch_pdf_for_record(record, tmp_path)
    assert updated.pdf_status == "pdf_not_found"


def test_fetch_pdf_for_record_downloads_direct_pdf(monkeypatch, tmp_path: Path) -> None:
    record = ScholarResultRecord(
        record_id="r1",
        job_id="job",
        query_text="education",
        rank=1,
        title="Direct PDF",
        result_url="https://example.org/paper.pdf",
    )

    def fake_fetch(url: str, timeout: int = 30, referer: str = ""):
        return FetchResult(content=b"%PDF-1.4\nbody", content_type="application/pdf", final_url=url)

    monkeypatch.setattr("scholar_crawler.storage.pdf_downloader.fetch_url", fake_fetch)
    updated = fetch_pdf_for_record(record, tmp_path)
    assert updated.pdf_status == "pdf_downloaded"
    assert updated.pdf_path
    assert Path(updated.pdf_path).exists()
    assert updated.pdf_error_reason == ""
def test_enrich_records_with_pdfs_limits_parallelism_to_two(monkeypatch, tmp_path: Path) -> None:
    records = [
        ScholarResultRecord(
            record_id=f"r{index}",
            job_id="job",
            query_text="education",
            rank=index,
            title=f"Paper {index}",
            result_url=f"https://example.org/{index}",
        )
        for index in range(1, 5)
    ]
    active = 0
    peak = 0

    def fake_fetch(record: ScholarResultRecord, pdf_dir: Path, timeout: int = 30, fetcher=None, browser_downloader=None):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        time.sleep(0.05)
        record.pdf_status = "pdf_not_found"
        active -= 1
        return record

    monkeypatch.setattr("scholar_crawler.run.fetch_pdf_for_record", fake_fetch)
    updated = enrich_records_with_pdfs(records, pdf_dir=tmp_path, max_workers=2)

    assert [record.record_id for record in updated] == [record.record_id for record in records]
    assert peak == 2
    assert all(record.pdf_status == "pdf_not_found" for record in updated)


def test_fetch_pdf_for_record_marks_direct_404_as_not_found(monkeypatch, tmp_path: Path) -> None:
    record = ScholarResultRecord(
        record_id="r3",
        job_id="job",
        query_text="education",
        rank=1,
        title="Missing PDF",
        result_url="https://example.org/missing.pdf",
    )

    def fake_fetch(url: str, timeout: int = 30, referer: str = ""):
        return FetchResult(content=b"", content_type="text/html", status_code=404, final_url=url)

    updated = fetch_pdf_for_record(record, tmp_path, fetcher=fake_fetch)
    assert updated.pdf_status == "pdf_failed"
    assert updated.pdf_error_reason == "http 404 for landing page"


def test_fetch_pdf_for_record_uses_browser_downloader_first(tmp_path: Path) -> None:
    record = ScholarResultRecord(
        record_id="r4",
        job_id="job",
        query_text="education",
        rank=1,
        title="Browser Download",
        result_url="https://example.org/article",
    )

    def fake_browser_downloader(url: str, *, destination: Path, timeout: int = 30, referer: str = ""):
        destination.write_bytes(b"%PDF-1.4\nbody")
        return BrowserDownloadResult(downloaded=True, pdf_url=url + "/download")

    updated = fetch_pdf_for_record(record, tmp_path, browser_downloader=fake_browser_downloader)
    assert updated.pdf_status == "pdf_downloaded"
    assert updated.pdf_url == "https://example.org/article/download"
    assert Path(updated.pdf_path).exists()


def test_fetch_pdf_for_record_prefers_scholar_pdf_url(tmp_path: Path) -> None:
    record = ScholarResultRecord(
        record_id="r5",
        job_id="job",
        query_text="education",
        rank=1,
        title="Scholar PDF",
        result_url="https://example.org/article",
        scholar_pdf_url="https://example.org/from-scholar.pdf",
    )
    seen = []

    def fake_browser_downloader(url: str, *, destination: Path, timeout: int = 30, referer: str = ""):
        seen.append(url)
        destination.write_bytes(b"%PDF-1.4\nbody")
        return BrowserDownloadResult(downloaded=True, pdf_url=url)

    updated = fetch_pdf_for_record(record, tmp_path, browser_downloader=fake_browser_downloader)
    assert seen == ["https://example.org/from-scholar.pdf"]
    assert updated.pdf_status == "pdf_downloaded"
    assert updated.pdf_url == "https://example.org/from-scholar.pdf"
