# Playwright Scraper for JavaScript-Heavy Sites

![CI](https://github.com/japazac3/02-playwright-pro-scraper/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-green)

Three techniques for sites that `requests` + BeautifulSoup can't handle. All run on one hardened browser setup with retries, proxies and automatic debug snapshots.

Demo target: [quotes.toscrape.com](https://quotes.toscrape.com), a practice site.

## Strategies
| Command | Technique | When to use it |
|---|---|---|
| `browser-scraper api` | **Network interception.** Scrolls the infinite feed and captures the JSON the page fetches from its own API. | Best option whenever a site loads data through XHR/fetch. You get clean structured data that survives layout redesigns. |
| `browser-scraper pages --login user:pass` | **Authenticated session.** Logs in once; the cookies are shared by every tab. | Dashboards, member areas, data behind a login |
| `browser-scraper pages --js` | **Parallel rendering.** Opens N tabs at once and waits until content or an "end of results" message appears. | JS-rendered pagination when there's no usable API |

## Engineering details
- **Async Playwright** with configurable concurrency (parallel tabs sharing one context)
- **Resource blocking** (images, fonts, media) for 2–4× faster page loads
- **Proxy support**, with authentication, plus a custom User-Agent, locale and viewport
- **Retries with backoff.** Each attempt uses a fresh tab.
- **Failure snapshots.** A full-page screenshot and the HTML are saved to `debug/` when a step fails for good, so client issues are diagnosed in minutes.
- Smart waits: `locator.or_()` resolves on content **or** the end-of-results message. No fixed sleeps.
- Export to **JSONL, CSV and Excel**, de-duplicated

## Tests that need no internet
`tests/fake_site.py` is a small local clone of the target. It has an infinite scroll backed by a JSON API, a login form with a session cookie, normal pagination and a delayed-JS variant. The test suite drives a **real headless Chromium** against it:

- API capture collects every page
- Pagination stops at the end, in both static and delayed-JS mode
- Login cookies work across parallel tabs
- A failure produces a screenshot and the HTML snapshot

## Quick start
```bash
pip install -e ".[dev]"
playwright install chromium
browser-scraper api
browser-scraper pages --js --concurrency 6
browser-scraper pages --login demo:demo --headful    # watch it work
pytest -v
```
Docker (the browser comes included):
```bash
docker build -t browser-scraper .
docker run --rm -v "$PWD/output:/app/output" browser-scraper api
```
