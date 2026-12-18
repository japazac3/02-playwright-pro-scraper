"""A tiny local clone of quotes.toscrape.com used by the tests (no internet needed).

Implements: infinite scroll backed by a JSON API, a login form with a session
cookie, classic pagination and a JS-delayed variant.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

QUOTES = [{"text": f"Quote number {i}", "author": {"name": f"Author {i % 3}", "slug": f"a{i % 3}",
           "goodreads_link": f"https://goodreads.example/a{i % 3}"}, "tags": ["life", f"t{i}"]}
          for i in range(1, 7)]
PER_PAGE, PAGES = 2, 3

SCROLL_HTML = """<html><body><div class="quotes"></div><div style="height:3000px"></div>
<script>
let page = 1, loading = false, hasNext = true;
async function load() {
  if (loading || !hasNext) return; loading = true;
  const r = await fetch('/api/quotes?page=' + page); const d = await r.json();
  for (const q of d.quotes) {
    const el = document.createElement('div'); el.className = 'quote';
    el.innerHTML = `<span class="text">${q.text}</span><small class="author">${q.author.name}</small>`;
    document.querySelector('.quotes').appendChild(el);
  }
  hasNext = d.has_next; page += 1; loading = false;
}
window.addEventListener('scroll', () => {
  if (window.innerHeight + window.scrollY >= document.body.offsetHeight - 200) load();
});
load();
</script></body></html>"""


def quote_html(q, logged):
    link = f'<a href="{q["author"]["goodreads_link"]}">(Goodreads page)</a>' if logged else ""
    tags = "".join(f'<a class="tag">{t}</a>' for t in q["tags"])
    return (f'<div class="quote"><span class="text">“{q["text"]}”</span>'
            f'<span>by <small class="author">{q["author"]["name"]}</small>{link}</span>'
            f'<div class="tags">{tags}</div></div>')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep test output clean
        pass

    def _send(self, body: str, ctype="text/html; charset=utf-8", status=200, headers=None):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        logged = "session=ok" in (self.headers.get("Cookie") or "")
        parts = [p for p in url.path.split("/") if p]
        if url.path == "/scroll":
            return self._send(SCROLL_HTML)
        if url.path == "/api/quotes":
            n = int(parse_qs(url.query).get("page", ["1"])[0])
            chunk = QUOTES[(n - 1) * PER_PAGE: n * PER_PAGE]
            return self._send(json.dumps({"page": n, "has_next": n < PAGES, "quotes": chunk}), "application/json")
        if url.path == "/login":
            return self._send('<form method="post"><input name="username"><input name="password" type="password">'
                              '<input type="submit" value="Login"></form>')
        if parts[-2:-1] == ["page"]:
            n = int(parts[-1])
            chunk = QUOTES[(n - 1) * PER_PAGE: n * PER_PAGE]
            nav = '<a href="/logout">Logout</a>' if logged else '<a href="/login">Login</a>'
            body = "".join(quote_html(q, logged) for q in chunk) or "No quotes found!"
            if parts[0] == "js-delayed":  # content injected by JS after a delay
                script = f"setTimeout(() => document.getElementById('c').innerHTML = {json.dumps(body)}, 300)"
                return self._send(f"<html><body>{nav}<div id=c></div><script>{script}</script></body></html>")
            return self._send(f"<html><body>{nav}{body}</body></html>")
        return self._send("not found", status=404)

    def do_POST(self):
        if self.path == "/login":
            length = int(self.headers.get("Content-Length", 0))
            form = parse_qs(self.rfile.read(length).decode())
            if form.get("username"):
                return self._send("", status=302, headers={"Location": "/page/1/", "Set-Cookie": "session=ok; Path=/"})
        return self._send("bad request", status=400)


def start() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
