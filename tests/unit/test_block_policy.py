from scholar_crawler.crawler.block_policy import detect_block
from scholar_crawler.models import PageFetchResult


def test_detect_block_from_challenge_content() -> None:
    result = PageFetchResult(
        query_text="education",
        cursor=0,
        html="<html><title>Sorry...</title>detected unusual traffic</html>",
        current_url="https://scholar.google.com/sorry/index",
        page_title="Sorry...",
    )
    decision = detect_block(result)
    assert decision.blocked is True


def test_detect_block_false_for_normal_content() -> None:
    result = PageFetchResult(
        query_text="education",
        cursor=0,
        html="<html><title>Scholar</title><div class='gs_r'>ok</div></html>",
        current_url="https://scholar.google.com/scholar?q=education",
        page_title="Scholar",
    )
    decision = detect_block(result)
    assert decision.blocked is False


def test_detect_block_when_navigator_flags_navigation_error() -> None:
    result = PageFetchResult(
        query_text="education",
        cursor=0,
        html="",
        current_url="https://scholar.google.com/scholar?q=education",
        blocked=True,
        block_reason="navigation error: net::ERR_NAME_NOT_RESOLVED",
    )
    decision = detect_block(result)
    assert decision.blocked is True
    assert "navigation error" in decision.reason
