"""A fake web for tests: a Fetcher over recorded replies, a fake clock, no real sleeping."""

import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(TESTS, os.pardir, "scripts")))

from fetch import Fetcher  # noqa: E402

START = 1_750_000_000.0  # 2025-06-15, safely in the past
ROBOTS_URL = "https://connect.acuite.in/robots.txt"


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Web:
    """A fake transport: recorded replies by URL; an exception is raised, not returned."""

    def __init__(self, pages):
        self.pages = dict(pages)
        self.pages.setdefault(ROBOTS_URL, (200, {}, b""))  # the real one is an empty 200
        self.calls = []

    def __call__(self, url, headers):
        self.calls.append(url)
        reply = self.pages.get(url, (404, {}, b""))
        if isinstance(reply, BaseException):
            raise reply
        return reply


def make_fetcher(pages, cache_dir):
    """Return (fetcher, web). web.calls lists every URL requested."""
    clock = Clock()
    web = Web(pages)
    return Fetcher(cache_dir=cache_dir, transport=web, clock=clock, sleep=clock.sleep), web


def page(body):
    return (200, {"content-type": "text/html"}, body)
