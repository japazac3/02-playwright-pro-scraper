"""CLI:
    browser-scraper api                          # intercept JSON API behind infinite scroll
    browser-scraper pages --js                   # JS-rendered pagination, parallel tabs
    browser-scraper pages --login user:pass      # authenticated scraping
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import time
from pathlib import Path

import pandas as pd

from .browser import browser_context
from .config import ScrapeConfig
from .strategies import capture_api_while_scrolling, login, scrape_pages_parallel

log = logging.getLogger("browser_scraper")


def export(rows: list[dict], out: Path, name: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows).drop_duplicates(subset=["text"])
    with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
        for rec in df.to_dict(orient="records"):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    flat = df.assign(tags=df["tags"].map(", ".join))
    flat.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")
    flat.to_excel(out / f"{name}.xlsx", index=False)
    log.info("Saved %d unique records to %s/%s.{jsonl,csv,xlsx}", len(df), out, name)


async def run(args) -> list[dict]:
    cfg = ScrapeConfig(base_url=args.base_url, headless=not args.headful,
                       concurrency=args.concurrency, proxy=args.proxy)
    async with browser_context(cfg) as ctx:
        if args.mode == "api":
            return await capture_api_while_scrolling(ctx, cfg)
        if args.login:
            user, _, pwd = args.login.partition(":")
            await login(ctx, cfg, user, pwd)
        tpl = "/js-delayed/page/{n}/" if args.js else "/page/{n}/"
        return await scrape_pages_parallel(ctx, cfg, tpl, args.max_pages)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Playwright scraper for JavaScript-heavy sites")
    ap.add_argument("mode", choices=["api", "pages"])
    ap.add_argument("--js", action="store_true", help="use the delayed-JS variant")
    ap.add_argument("--login", help="user:password")
    ap.add_argument("--max-pages", type=int, default=100)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--proxy")
    ap.add_argument("--base-url", default="https://quotes.toscrape.com")
    ap.add_argument("--out", type=Path, default=Path("output"))
    ap.add_argument("--headful", action="store_true", help="show the browser")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")

    t0 = time.perf_counter()
    rows = asyncio.run(run(args))
    export(rows, args.out, f"quotes_{args.mode}")
    log.info("Finished in %.1fs", time.perf_counter() - t0)


if __name__ == "__main__":
    main()
