from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ScrapeConfig:
    base_url: str = "https://quotes.toscrape.com"
    headless: bool = True
    concurrency: int = 4                 # parallel browser tabs
    timeout_ms: int = 30_000
    proxy: str | None = None             # http://user:pass@host:port
    block_resources: tuple[str, ...] = ("image", "font", "media")
    user_agent: str = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
    locale: str = "en-US"
    debug_dir: Path = field(default_factory=lambda: Path("debug"))
    retries: int = 3
