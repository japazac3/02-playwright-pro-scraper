"""Integration tests: real headless Chromium against the local fake site."""
import asyncio

import pytest
from playwright.async_api import Error as PlaywrightError

from browser_scraper.browser import browser_context
from browser_scraper.config import ScrapeConfig
from browser_scraper.strategies import capture_api_while_scrolling, login, normalize_api_quote, scrape_pages_parallel

from .fake_site import PAGES, PER_PAGE, start


@pytest.fixture(scope="module")
def site():
    server, url = start()
    yield url
    server.shutdown()


def cfg_for(url, tmp_path):
    return ScrapeConfig(base_url=url, concurrency=2, timeout_ms=8_000, debug_dir=tmp_path, retries=2)


def test_normalize_api_quote():
    q = {"text": "“Hi”", "author": {"name": "A", "goodreads_link": "u"}, "tags": ["x"]}
    assert normalize_api_quote(q) == {"text": "Hi", "author": "A", "author_url": "u", "tags": ["x"]}


def test_api_capture_while_scrolling(site, tmp_path):
    async def go():
        cfg = cfg_for(site, tmp_path)
        async with browser_context(cfg) as ctx:
            return await capture_api_while_scrolling(ctx, cfg)
    rows = asyncio.run(go())
    assert len(rows) == PAGES * PER_PAGE
    assert rows[0]["author_url"].startswith("https://goodreads.example")


@pytest.mark.parametrize("template", ["/page/{n}/", "/js-delayed/page/{n}/"])
def test_parallel_pages_stop_at_end(site, tmp_path, template):
    async def go():
        cfg = cfg_for(site, tmp_path)
        async with browser_context(cfg) as ctx:
            return await scrape_pages_parallel(ctx, cfg, template, max_pages=20)
    rows = asyncio.run(go())
    assert len(rows) == PAGES * PER_PAGE
    assert sorted({r["page"] for r in rows}) == list(range(1, PAGES + 1))
    assert rows[0]["text"] == "Quote number 1"   # curly quotes stripped
    assert rows[0]["author_url"] is None          # not logged in


def test_login_session_shared_across_tabs(site, tmp_path):
    async def go():
        cfg = cfg_for(site, tmp_path)
        async with browser_context(cfg) as ctx:
            await login(ctx, cfg, "demo", "demo")
            return await scrape_pages_parallel(ctx, cfg, "/page/{n}/", max_pages=20)
    rows = asyncio.run(go())
    assert all(r["author_url"] for r in rows)    # only visible when logged in


def test_failure_saves_debug_snapshot(site, tmp_path):
    async def go():
        cfg = cfg_for(site, tmp_path)
        async with browser_context(cfg) as ctx:
            await login(ctx, cfg, "", "")         # empty user -> login fails
    with pytest.raises(PlaywrightError):
        asyncio.run(go())
    assert list(tmp_path.glob("*_login.png")) and list(tmp_path.glob("*_login.html"))
