from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from scholar_crawler.models import PageFetchResult
from scholar_crawler.storage.pdf_downloader import BrowserDownloadResult


GOOGLE_SCHOLAR_HOME = "https://scholar.google.com/"
GOOGLE_SCHOLAR_SEARCH = "https://scholar.google.com/scholar"


def build_query_url(query_text: str, cursor: int) -> str:
    start = max(cursor, 0)
    return f"{GOOGLE_SCHOLAR_SEARCH}?q={quote_plus(query_text)}&hl=en&start={start}"


@dataclass
class ScholarNavigator:
    browser_session: object
    _page: object | None = None

    def _page_number(self, cursor: int) -> int:
        return (max(cursor, 0) // 10) + 1

    def _pagination_link(self, page, cursor: int):
        safe_cursor = max(cursor, 0)
        page_number = self._page_number(safe_cursor)
        return page.locator(
            f'a:has(span.gs_ico.gs_ico_nav_page)[href*="start={safe_cursor}"]:has-text("{page_number}"), '
            f'a:has(span.gs_ico.gs_ico_nav_page)[href*="start={safe_cursor}&"], '
            f'a[href*="/scholar?"][href*="start={safe_cursor}"], '
            f'a[href*="/scholar_url?"][href*="start={safe_cursor}"], '
            f'a[href*="start={safe_cursor}&"]'
        ).first

    def _has_cursor_link(self, page, cursor: int) -> bool:
        try:
            return self._pagination_link(page, cursor).count() > 0
        except Exception:
            return False

    def _move_mouse_and_click(self, page, locator) -> None:
        box = locator.bounding_box()
        if not box:
            locator.click()
            return
        x = box["x"] + (box["width"] / 2)
        y = box["y"] + (box["height"] / 2)
        page.mouse.move(x, y, steps=12)
        page.wait_for_timeout(150)
        page.mouse.down()
        page.wait_for_timeout(60)
        page.mouse.up()
        page.wait_for_timeout(150)

    def _ensure_page(self):
        if self._page is None:
            self._page = self.browser_session.new_page()
        return self._page

    def _collect_pdf_like_urls(self, page) -> list[str]:
        urls: list[str] = []
        current_url = page.url or ""
        if ".pdf" in current_url.lower():
            urls.append(current_url)

        selectors = [
            "iframe[src]",
            "embed[src]",
            "object[data]",
            'a[href*=".pdf"]',
        ]
        for selector in selectors:
            locator = page.locator(selector)
            count = min(locator.count(), 5)
            for index in range(count):
                handle = locator.nth(index)
                try:
                    attr = handle.get_attribute("src") or handle.get_attribute("data") or handle.get_attribute("href") or ""
                except Exception:
                    continue
                if attr and ".pdf" in attr.lower() and attr not in urls:
                    urls.append(attr)
        return urls

    def _dismiss_consent(self, page) -> None:
        selectors = [
            'button:has-text("Accept all")',
            'button:has-text("I agree")',
            'button:has-text("Accept")',
        ]
        for selector in selectors:
            locator = page.locator(selector).first
            try:
                if locator.count() and locator.is_visible():
                    self.browser_session.prepare_observed_click(page, locator, label="scholar consent button")
                    self._move_mouse_and_click(page, locator)
                    page.wait_for_timeout(500)
                    return
            except Exception:
                continue

    def _submit_query_like_user(self, page, query_text: str) -> None:
        page.goto(GOOGLE_SCHOLAR_HOME, wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        self._dismiss_consent(page)
        search_box = page.locator('input[name="q"]').first
        if search_box.count() == 0:
            page.goto(build_query_url(query_text, 0), wait_until="domcontentloaded")
            return
        self.browser_session.prepare_observed_click(page, search_box, label="scholar search box")
        self._move_mouse_and_click(page, search_box)
        page.wait_for_timeout(300)
        search_box.fill(query_text)
        page.wait_for_timeout(200)
        search_box.press("Enter")
        page.wait_for_load_state("domcontentloaded")
        page.wait_for_timeout(1500)

    def _go_to_cursor_like_user(self, page, query_text: str, cursor: int) -> None:
        current_cursor = 0
        target_cursor = max(cursor, 0)
        while current_cursor < target_cursor:
            next_cursor = current_cursor + 10
            next_button = self._pagination_link(page, next_cursor)
            if next_button.count() == 0:
                next_button = page.locator('a[aria-label="Next"], a:has-text("Next")').first
            if next_button.count() == 0:
                page.goto(build_query_url(query_text, next_cursor), wait_until="domcontentloaded")
                page.wait_for_timeout(1200)
                current_cursor = next_cursor
                continue
            self.browser_session.prepare_observed_click(page, next_button, label=f"scholar page {next_cursor // 10 + 1}")
            self._move_mouse_and_click(page, next_button)
            page.wait_for_load_state("domcontentloaded")
            page.wait_for_timeout(1200)
            if f"start={next_cursor}" not in (page.url or ""):
                page.goto(build_query_url(query_text, next_cursor), wait_until="domcontentloaded")
                page.wait_for_timeout(1200)
            current_cursor = next_cursor

    def fetch_page(self, query_text: str, cursor: int) -> PageFetchResult:
        page = self._ensure_page()
        url = build_query_url(query_text, cursor)
        try:
            self._submit_query_like_user(page, query_text)
            if cursor > 0:
                self._go_to_cursor_like_user(page, query_text, cursor)
            html = page.content()
            page_title = page.title()
            next_cursor = cursor + 10
            has_next = self._has_cursor_link(page, next_cursor) or page.locator('a[aria-label="Next"], a:has-text("Next")').count() > 0
            return PageFetchResult(
                query_text=query_text,
                cursor=cursor,
                html=html,
                current_url=page.url or url,
                page_title=page_title,
                has_next_page=has_next,
                next_cursor=next_cursor if has_next else None,
            )
        except Exception as exc:  # pragma: no cover - depends on Playwright runtime
            return PageFetchResult(
                query_text=query_text,
                cursor=cursor,
                html="",
                current_url=url,
                blocked=True,
                block_reason="navigation error: {0}".format(exc),
            )

    def download_pdf_from_current_page(self, url: str, *, destination: Path, timeout: int = 30, referer: str = "") -> BrowserDownloadResult:
        page = self._page
        if page is None:
            return BrowserDownloadResult(downloaded=False, error_reason="no active scholar page")

        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        except ImportError as exc:  # pragma: no cover - runtime dependency
            raise RuntimeError("Playwright runtime is not available.") from exc

        effective_timeout_ms = min(8_000, timeout * 1000)
        page.set_default_timeout(effective_timeout_ms)
        scholar_url_before_click = page.url or ""
        existing_page_ids = {id(item) for item in self.browser_session.pages()}

        candidates = page.locator("a").all()
        target = None
        for anchor in candidates:
            try:
                href = anchor.get_attribute("href") or ""
                if href == url:
                    target = anchor
                    break
            except Exception:
                continue

        if target is None:
            return BrowserDownloadResult(downloaded=False, error_reason="scholar pdf link not found on current page")

        try:
            self.browser_session.prepare_observed_click(page, target, label=f"scholar pdf link: {url}")
            with page.expect_download(timeout=2_500) as download_info:
                self._move_mouse_and_click(page, target)
            download = download_info.value
            download.save_as(str(destination))
            return BrowserDownloadResult(downloaded=True, pdf_url=download.url or url)
        except PlaywrightTimeoutError:
            page.wait_for_timeout(1500)
        except PlaywrightError as exc:
            if "Download is starting" in str(exc):
                download = page.wait_for_event("download", timeout=effective_timeout_ms)
                download.save_as(str(destination))
                return BrowserDownloadResult(downloaded=True, pdf_url=download.url or url)
            page.wait_for_timeout(1200)

        pages_to_check = [page]
        for popup in self.browser_session.pages():
            if id(popup) not in existing_page_ids:
                pages_to_check.append(popup)

        try:
            for candidate_page in pages_to_check:
                if candidate_page is not page:
                    try:
                        candidate_page.wait_for_load_state("domcontentloaded", timeout=2_000)
                        candidate_page.wait_for_timeout(800)
                    except Exception:
                        pass
                for pdf_candidate in self._collect_pdf_like_urls(candidate_page):
                    result = self.browser_session.fetch_url(
                        pdf_candidate,
                        timeout=timeout,
                        referer=candidate_page.url or scholar_url_before_click or referer,
                    )
                    if result.content and "application/pdf" in result.content_type.lower():
                        destination.write_bytes(result.content)
                        return BrowserDownloadResult(downloaded=True, pdf_url=result.final_url or pdf_candidate)
        finally:
            for popup in pages_to_check[1:]:
                try:
                    popup.close()
                except Exception:
                    pass
            try:
                page.bring_to_front()
                if scholar_url_before_click and page.url != scholar_url_before_click:
                    page.goto(scholar_url_before_click, wait_until="domcontentloaded")
            except Exception:
                pass

        return BrowserDownloadResult(downloaded=False, error_reason="no downloadable PDF found across opened pages")
