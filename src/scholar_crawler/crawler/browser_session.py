from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from scholar_crawler.storage.pdf_downloader import BrowserDownloadResult, FetchResult, USER_AGENT


@dataclass
class BrowserRuntime:
    playwright: object
    browser: object
    context: object


class BrowserSession(AbstractContextManager):
    def __init__(self, *, headful: bool = False, timeout_ms: int = 30_000, manual_observe: bool = False) -> None:
        self.headful = headful
        self.timeout_ms = timeout_ms
        self.manual_observe = manual_observe
        self._runtime = None  # type: BrowserRuntime | None

    def __enter__(self) -> "BrowserSession":
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - depends on optional runtime
            raise RuntimeError(
                "Playwright is required at runtime. Install dependencies and run "
                "`python -m playwright install chromium`."
            ) from exc

        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=not self.headful)
        context = browser.new_context(
            user_agent=USER_AGENT,
            accept_downloads=True,
            locale="en-US",
        )
        self._runtime = BrowserRuntime(playwright=playwright, browser=browser, context=context)
        return self

    def new_page(self):
        if not self._runtime:
            raise RuntimeError("BrowserSession is not active.")
        page = self._runtime.context.new_page()
        page.set_default_timeout(self.timeout_ms)
        return page

    def pages(self):
        if not self._runtime:
            raise RuntimeError("BrowserSession is not active.")
        return list(self._runtime.context.pages)

    def move_mouse_and_click(self, page, locator) -> None:
        box = locator.bounding_box()
        if not box:
            locator.click()
            return
        x = box["x"] + (box["width"] / 2)
        y = box["y"] + (box["height"] / 2)
        page.mouse.move(x, y, steps=14)
        page.wait_for_timeout(180)
        page.mouse.down()
        page.wait_for_timeout(70)
        page.mouse.up()
        page.wait_for_timeout(180)

    def prepare_observed_click(self, page, locator, *, label: str = "") -> None:
        if not self.manual_observe:
            return
        locator.scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        handle = locator.element_handle()
        if handle is not None:
            handle.evaluate(
                """(el, label) => {
                    el.style.outline = '3px solid #ff4d4f';
                    el.style.backgroundColor = 'rgba(255, 77, 79, 0.15)';
                    el.setAttribute('data-codex-observe', label || 'target');
                }""",
                label,
            )
        prompt = f"[manual-observe] About to click {label or 'target'}. Press Enter to continue..."
        input(prompt)

    def fetch_url(self, url: str, timeout: int = 30, referer: str = "") -> FetchResult:
        if not self._runtime:
            raise RuntimeError("BrowserSession is not active.")
        page = self.new_page()
        try:
            if referer:
                page.set_extra_http_headers({"Referer": referer})
            page.set_default_timeout(min(self.timeout_ms, timeout * 1000))
            response = page.goto(url, wait_until="domcontentloaded")
            if response is None:
                raise RuntimeError("navigation returned no response")

            content_type = response.headers.get("content-type", "")
            final_url = page.url
            body = response.body()
            return FetchResult(
                content=body,
                content_type=content_type,
                status_code=response.status,
                final_url=final_url,
            )
        finally:
            page.close()

    def download_pdf(self, url: str, *, destination: Path, timeout: int = 30, referer: str = "") -> BrowserDownloadResult:
        if not self._runtime:
            raise RuntimeError("BrowserSession is not active.")
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        except ImportError as exc:  # pragma: no cover - runtime dependency
            raise RuntimeError("Playwright runtime is not available.") from exc

        page = self.new_page()
        effective_timeout_ms = min(self.timeout_ms, timeout * 1000, 8_000)
        try:
            if referer:
                page.set_extra_http_headers({"Referer": referer})
            page.set_default_timeout(effective_timeout_ms)
            try:
                with page.expect_download(timeout=2_500) as download_info:
                    page.goto(url, wait_until="domcontentloaded")
                download = download_info.value
                download.save_as(str(destination))
                return BrowserDownloadResult(downloaded=True, pdf_url=download.url or page.url)
            except PlaywrightTimeoutError:
                page.goto(url, wait_until="domcontentloaded")
                page.wait_for_timeout(800)
            except PlaywrightError as exc:
                if "Download is starting" in str(exc):
                    download = page.wait_for_event("download", timeout=effective_timeout_ms)
                    download.save_as(str(destination))
                    return BrowserDownloadResult(downloaded=True, pdf_url=download.url or page.url)
                return BrowserDownloadResult(downloaded=False, error_reason=f"Error: {exc}")

            selectors = [
                'a[href*=".pdf"]',
                'a:has-text("Download PDF")',
                'a:has-text("PDF")',
                'button:has-text("Download PDF")',
                'button:has-text("PDF")',
            ]
            for selector in selectors:
                locator = page.locator(selector).first
                try:
                    if locator.count() == 0 or not locator.is_visible():
                        continue
                    self.prepare_observed_click(page, locator, label=f"publisher pdf control: {selector}")
                    with page.expect_download(timeout=2_500) as download_info:
                        self.move_mouse_and_click(page, locator)
                    download = download_info.value
                    download.save_as(str(destination))
                    return BrowserDownloadResult(downloaded=True, pdf_url=download.url or page.url)
                except PlaywrightTimeoutError:
                    continue
                except PlaywrightError as exc:
                    if "Download is starting" in str(exc):
                        download = page.wait_for_event("download", timeout=effective_timeout_ms)
                        download.save_as(str(destination))
                        return BrowserDownloadResult(downloaded=True, pdf_url=download.url or page.url)
                    continue

            return BrowserDownloadResult(downloaded=False, error_reason="browser flow found no downloadable PDF")
        except Exception as exc:
            return BrowserDownloadResult(downloaded=False, error_reason=f"{type(exc).__name__}: {exc}")
        finally:
            page.close()

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._runtime:
            self._runtime.context.close()
            self._runtime.browser.close()
            self._runtime.playwright.stop()
            self._runtime = None
