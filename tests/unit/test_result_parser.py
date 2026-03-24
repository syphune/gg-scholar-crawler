from scholar_crawler.parsing.result_parser import parse_results_html


FIXTURE_HTML = """
<html><body>
<div class="gs_r gs_or gs_scl">
  <div class="gs_or_ggsm"><a href="https://example.org/paper-1.pdf">[PDF]</a></div>
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/paper-1">Digital learning materials in education</a></h3>
    <div class="gs_a">A Nguyen, B Tran - Journal of Education, 2024</div>
    <div class="gs_rs">Nghiên cứu về học liệu số trong giáo dục.</div>
  </div>
</div>
<div class="gs_r gs_or gs_scl">
  <div class="gs_ri">
    <h3 class="gs_rt"><a href="https://example.org/paper-2">Hoc lieu so va giao duc</a></h3>
    <div class="gs_a">C Le - Tap chi Giao duc, 2023</div>
    <div class="gs_rs">Tai lieu tieng Viet va English.</div>
  </div>
</div>
</body></html>
"""


def test_parse_results_html_extracts_visible_fields() -> None:
    records = parse_results_html(FIXTURE_HTML, query_text='("học liệu số")', job_id="job-1")
    assert len(records) == 2
    assert records[0].title == "Digital learning materials in education"
    assert records[0].authors_text == "A Nguyen, B Tran"
    assert records[0].source_text == "Journal of Education, 2024"
    assert records[0].year == "2024"
    assert records[0].scholar_pdf_url == "https://example.org/paper-1.pdf"
    assert records[0].snippet == "Nghiên cứu về học liệu số trong giáo dục."
    assert records[1].title == "Hoc lieu so va giao duc"


def test_parse_results_html_generates_deterministic_record_ids() -> None:
    first = parse_results_html(FIXTURE_HTML, query_text="education", job_id="job-1")
    second = parse_results_html(FIXTURE_HTML, query_text="education", job_id="job-1")
    assert [item.record_id for item in first] == [item.record_id for item in second]
