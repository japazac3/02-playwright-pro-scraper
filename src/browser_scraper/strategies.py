"""Three scraping strategies for JavaScript-heavy sites.

1. capture_api_while_scrolling  - intercept the site's own JSON API calls
   (cleanest data, most robust to layout changes)
2. login                         - authenticate once, reuse the session in every tab
3. scrape_pages_parallel        - render many paginated pages concurrently
"""
from __future__ import annotations

import asyncio
import logging
import re

from playwright.async_api import BrowserContext, Page, Response

from .browser import with_retries
from .config import ScrapeConfig

log = logging.getLogger(__name__)

EXTRACT_JS = """cards => cards.map(c => ({
    text: c.querySelector('.text')?.innerText.trim().replace(/^[“"]|[”"]$/g, ''),
    author: c.querySelector('.author')?.innerText.trim(),
    author_url: c.querySelector('a[href*="goodreads"]')?.href || null,
    tags: [...c.querySelectorAll('.tag')].map(t => t.innerText.trim())
}))"""


def normalize_api_quote(q: dict) -> dict:
    author = q.get("author") or {}
    return {"text": (q.get("text") or "").strip("“”\" "), "author": author.get("name"),
            "author_url": author.get("goodreads_link"), "tags": q.get("tags", [])}


async def capture_api_while_scrolling(context: BrowserContext, cfg: ScrapeConfig,
                                      path: str = "/scroll", api_pattern: str = r"/api/quotes") -> list[dict]:
    """Scroll an infinite-scroll page and collect the JSON the page itself requests."""
    captured: dict[int, list[dict]] = {}
    done = asyncio.Event()

    async def on_response(resp: Response):
        if re.search(api_pattern, resp.url) and resp.ok:
            data = await resp.json()
            captured[data.get("page", len(captured) + 1)] = data.get("quotes", [])
            log.info("Captured API page %s (%d items)", data.get("page"), len(data.get("quotes", [])))
            if not data.get("has_next", True):
                done.set()

    async def task(page: Page):
        page.on("response", on_response)
        await page.goto(cfg.base_url + path)
        stalls = 0
        while not done.is_set() and stalls < 3:
            before = len(captured)
            await page.mouse.wheel(0, 30_000)
            try:
                await asyncio.wait_for(done.wait(), timeout=1.5)
            except asyncio.TimeoutError:  # noqa: UP041 (py3.10 compat)
                pass
            stalls = stalls + 1 if len(captured) == before else 0
        return captured

    await with_retries(context, cfg, "api_scroll", task)
    return [normalize_api_quote(q) for page_no in sorted(captured) for q in captured[page_no]]


async def login(context: BrowserContext, cfg: ScrapeConfig, username: str, password: str) -> None:
    """Log in once. Cookies live in the context, so every new tab is authenticated."""
    async def task(page: Page):
        await page.goto(cfg.base_url + "/login")
        await page.fill("input[name=username]", username)
        await page.fill("input[name=password]", password)
        await page.click("input[type=submit]")
        await page.wait_for_selector("a[href='/logout']")
        log.info("Logged in as %s", username)
    await with_retries(context, cfg, "login", task)


async def _scrape_one(context: BrowserContext, cfg: ScrapeConfig, url: str) -> list[dict]:
    async def task(page: Page):
        await page.goto(url)
        # Wait for whichever appears first: content, or the "end of results" message
        quotes = page.locator("div.quote")
        await quotes.or_(page.get_by_text("No quotes found")).first.wait_for()
        if not await quotes.count():
            return []
        return await page.eval_on_selector_all("div.quote", EXTRACT_JS)
    return await with_retries(context, cfg, url.rstrip("/").split("/")[-1] or "page", task)


async def scrape_pages_parallel(context: BrowserContext, cfg: ScrapeConfig,
                                path_template: str = "/page/{n}/", max_pages: int = 100) -> list[dict]:
    """Render pages in concurrent batches until an empty page marks the end."""
    sem = asyncio.Semaphore(cfg.concurrency)
    results: dict[int, list[dict]] = {}

    async def run(n: int):
        async with sem:
            results[n] = await _scrape_one(context, cfg, cfg.base_url + path_template.format(n=n))

    n = 1
    while n <= max_pages:
        batch = range(n, min(n + cfg.concurrency, max_pages + 1))
        await asyncio.gather(*(run(i) for i in batch))
        log.info("Pages %d-%d done", batch.start, batch.stop - 1)
        if any(not results[i] for i in batch):
            break
        n = batch.stop
    rows = []
    for page_no in sorted(results):
        rows += [{**q, "page": page_no} for q in results[page_no]]
    return rows
