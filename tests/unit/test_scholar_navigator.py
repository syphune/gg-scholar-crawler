from scholar_crawler.crawler.scholar_navigator import ScholarNavigator


class FakeLocator:
    def __init__(self, count_value=0):
        self._count_value = count_value

    @property
    def first(self):
        return self

    def count(self):
        return self._count_value


class FakePage:
    def __init__(self, counts):
        self._counts = counts

    def locator(self, selector):
        return FakeLocator(self._counts.get(selector, 0))


def test_has_cursor_link_detects_href_based_pagination():
    selector = (
        'a:has(span.gs_ico.gs_ico_nav_page)[href*="start=20"]:has-text("3"), '
        'a:has(span.gs_ico.gs_ico_nav_page)[href*="start=20&"], '
        'a[href*="/scholar?"][href*="start=20"], '
        'a[href*="/scholar_url?"][href*="start=20"], '
        'a[href*="start=20&"]'
    )
    page = FakePage({selector: 1})
    navigator = ScholarNavigator(browser_session=object())

    assert navigator._has_cursor_link(page, 20) is True


def test_has_cursor_link_returns_false_without_matching_href():
    page = FakePage({})
    navigator = ScholarNavigator(browser_session=object())

    assert navigator._has_cursor_link(page, 20) is False
