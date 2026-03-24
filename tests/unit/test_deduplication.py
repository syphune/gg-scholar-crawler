from scholar_crawler.models import make_record_id


def test_make_record_id_is_stable_for_identical_visible_metadata() -> None:
    first = make_record_id("Same Title", "A Nguyen", "Journal", "2024", "https://example.org")
    second = make_record_id("Same Title", "A Nguyen", "Journal", "2024", "https://example.org")
    assert first == second


def test_make_record_id_changes_when_visible_metadata_changes() -> None:
    first = make_record_id("Same Title", "A Nguyen", "Journal", "2024", "https://example.org")
    second = make_record_id("Different Title", "A Nguyen", "Journal", "2024", "https://example.org")
    assert first != second
