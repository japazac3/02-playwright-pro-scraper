"""Browser/context factory, resource blocking, retries and failure snapshots."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import urlparse

from playwright.async_api import BrowserContext, Page, async_playwright

from .config import ScrapeConfig

log = logging.getLogger(__name__)


def _proxy_settings(proxy: str | None) -> dict | None:
    if not proxy:
        return None
    u = urlparse(proxy)
    settings = {"server": f"{u.scheme}://{u.hostname}:{u.port}"}
    if u.username:
        settings |= {"username": u.username, "password": u.password or ""}
    return settings


@asynccontextmanager
async def browser_context(cfg: ScrapeConfig):
    """Launch Chromium and yield a configured context (proxy, UA, locale, blocking)."""
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=cfg.headless, proxy=_proxy_settings(cfg.proxy))
        context = await browser.new_context(user_agent=cfg.user_agent, locale=cfg.locale,
                                            viewport={"width": 1366, "height": 900})
        context.set_default_timeout(cfg.timeout_ms)
        if cfg.block_resources:
            async def _block(route):
                if route.request.resource_type in cfg.block_resources:
                    await route.abort()
                else:
                    await route.continue_()
            await context.route("**/*", _block)
        try:
            yield context
        finally:
            await context.close()
            await browser.close()


async def snapshot(page: Page, cfg: ScrapeConfig, label: str) -> None:
    """Save a screenshot + HTML when something fails: makes debugging client sites fast."""
    cfg.debug_dir.mkdir(parents=True, exist_ok=True)
    stem = cfg.debug_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{label}"
    try:
        await page.screenshot(path=f"{stem}.png", full_page=True)
        (stem.with_suffix(".html")).write_text(await page.content(), encoding="utf-8")
        log.warning("Saved debug snapshot %s.png/.html", stem)
    except Exception:  # page may already be closed
        log.exception("Could not save snapshot")


async def with_retries(context: BrowserContext, cfg: ScrapeConfig, label: str,
                       task: Callable[[Page], Awaitable]):
    """Run `task(page)` in a fresh tab, retrying with backoff and snapshotting failures."""
    for attempt in range(1, cfg.retries + 1):
        page = await context.new_page()
        try:
            return await task(page)
        except Exception as exc:
            log.warning("%s failed (attempt %d/%d): %s", label, attempt, cfg.retries, exc)
            if attempt == cfg.retries:
                await snapshot(page, cfg, label)
                raise
            await asyncio.sleep(2 ** attempt * 0.25)
        finally:
            await page.close()
