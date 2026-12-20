"""An offline Fetcher: serves the saved pages of a case, answers robots.txt with an empty 200 and
everything else 404 (so the source is Not checked). No network, no real sleeping.

The clock starts at the run's own time, so a saved page is dated the day the eval served it
(a fixed past day once dated a March 2026 page "fetched 2025-06-15")."""

import time

import paths  # noqa: F401
from fetch import Fetcher


class _Clock:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _kind(url, body):
    if body[:5] == b"%PDF-" or url.lower().split("?")[0].endswith(".pdf"):
        return "application/pdf"
    return "text/html"


def make_fetcher(pages, cache_dir, start=None):
    """start: Unix time the clock begins at (default: now)."""
    clock = _Clock(time.time() if start is None else start)

    def transport(url, headers):
        if url.endswith("/robots.txt"):
            return 200, {}, b""
        if url in pages:
            return 200, {"content-type": _kind(url, pages[url])}, pages[url]
        return 404, {}, b""

    return Fetcher(cache_dir=cache_dir, transport=transport, clock=clock, sleep=clock.sleep)
