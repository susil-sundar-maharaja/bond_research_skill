"""Fetcher behaviour with recorded responses, a fake clock and no real sleeping."""

import email.message
import hashlib
import http.client
import io
import os
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.response

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

import bundle  # noqa: E402
from fetch import Fetcher  # noqa: E402
from fetch.transport import UrllibTransport  # noqa: E402

URL = "https://www.acuite.in/page"
ROBOTS = "https://www.acuite.in/robots.txt"
PAGE = b"<html><head><title>Rating</title></head><body>ACUITE BBB | Stable</body></html>"
START = 1_750_000_000.0  # 2025-06-15, safely in the past


class Clock:
    def __init__(self):
        self.now = START
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class Web:
    """Recorded responses by URL. A list is served in order; the last one repeats."""

    def __init__(self, clock, pages):
        self.clock = clock
        self.pages = pages
        self.calls = []
        self.headers = []
        self.times = []

    def __call__(self, url, headers):
        self.calls.append(url)
        self.headers.append(headers)
        self.times.append(self.clock.now - START)
        reply = self.pages.get(url, (404, {}, b""))
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        if isinstance(reply, BaseException):
            raise reply
        return reply


def ok(body=PAGE, headers=None):
    return (200, headers or {}, body)


def redirect(location, status=302):
    return (status, {"location": location}, b"")


class FetchCase(unittest.TestCase):
    shared_cache = False  # True: every make() sees the same cache folder

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache_dir = temp.name
        self.clock = Clock()

    def make(self, pages):
        self.web = Web(self.clock, pages)
        folder = self.cache_dir if self.shared_cache else tempfile.mkdtemp(dir=self.cache_dir)
        return Fetcher(cache_dir=folder, transport=self.web,
                       clock=self.clock, sleep=self.clock.sleep)

    def assertNotChecked(self, result, *words):
        self.assertEqual(result.status, "not_checked")
        self.assertIsNone(result.body)
        for word in words:
            self.assertIn(word, result.reason)


class FetchTest(FetchCase):
    def test_page_is_returned_with_an_honest_user_agent_and_contract_date(self):
        result = self.make({URL: ok()}).get("acuite", URL)
        self.assertEqual((result.status, result.body, result.url), ("ok", PAGE, URL))
        bundle.validate_field("x", {"value": "BBB", "source_url": result.url,
                                    "fetched_at": result.fetched_at, "status": "ok"})
        self.assertEqual(result.fetched_at, "2025-06-15T15:06:42+00:00")  # 2 s after robots.txt
        self.assertEqual(self.web.times, [0, 2])
        agent = self.web.headers[-1]["User-Agent"]
        self.assertTrue(agent.startswith("bond-research-skill/"), agent)
        for disguise in ("Mozilla", "Chrome", "@"):
            self.assertNotIn(disguise, agent)

    def test_agent_only_source_is_never_requested(self):
        fetcher = self.make({})
        for name in ("crisil", "icra", "care", "indiaratings", "nse", "bse",
                     "nsdl", "google_news", "business_standard", "economic_times",
                     "reuters", "moneycontrol"):
            self.assertNotChecked(fetcher.get(name, "https://www.crisil.com/x"), "script")
        self.assertEqual(self.web.calls, [])

    def test_url_outside_the_source_is_never_requested(self):
        fetcher = self.make({})
        for url in ("ftp://www.acuite.in/x", "file:///etc/passwd", "https://evil.example/x",
                    "https://www.acuite.in.evil.example/x", "https://me@www.acuite.in/x",
                    "https://www.acuite.in:8443/x", "http://www.acuite.in:443/x",
                    "https://www.acuite.in:abc/x", "https://www.acuite.in\\@evil.example/x",
                    "not a url"):
            self.assertNotChecked(fetcher.get("acuite", url))
        self.assertEqual(self.web.calls, [])

    def test_unknown_source_name_is_a_programmer_error(self):
        with self.assertRaises(KeyError):
            self.make({}).get("nope", URL)

    def test_http_errors_are_not_checked_with_the_status_and_never_not_found(self):
        for status in (204, 206, 400, 401, 403, 404, 407, 410, 451):
            result = self.make({URL: (status, {}, b"x")}).get("acuite", URL)
            self.assertNotChecked(result, "HTTP {}".format(status))
            self.assertEqual(self.web.calls.count(URL), 1, status)

    def test_an_empty_or_compressed_body_is_not_checked(self):
        for reply in (ok(b""), ok(b"\x1f\x8b", {"content-encoding": "gzip"})):
            self.assertNotChecked(self.make({URL: reply}).get("acuite", URL))

    def test_a_body_over_the_size_cap_is_not_checked(self):
        big = b"%PDF" + b"0" * (20 * 1024 * 1024)
        self.assertNotChecked(self.make({URL: ok(big)}).get("acuite", URL), "large")

    def test_network_and_unexpected_errors_do_not_escape(self):
        for error in (OSError("reset"), TimeoutError(), ValueError("odd")):
            self.assertNotChecked(self.make({URL: error}).get("acuite", URL))


class RobotsTest(FetchCase):
    def verdict(self, rules, path="/page"):
        """Fetch a path under these robots.txt rules; return "ok" or "not_checked"."""
        url = "https://www.acuite.in" + path
        fetcher = self.make({ROBOTS: ok(rules.encode()), url: ok()})
        result = fetcher.get("acuite", url)
        self.assertEqual(url in self.web.calls, result.status == "ok")
        return result.status

    def test_disallowed_page_is_not_fetched(self):
        self.assertEqual(self.verdict("User-agent: *\nDisallow: /page\n"), "not_checked")
        self.assertEqual(self.web.calls, [ROBOTS])

    def test_longest_match_wins_and_allow_wins_a_tie(self):
        rules = "User-agent: *\nDisallow: /a\nAllow: /a/b\nDisallow: /t\nAllow: /t\n"
        self.assertEqual(self.verdict(rules, "/a/x"), "not_checked")
        self.assertEqual(self.verdict(rules, "/a/b/c"), "ok")
        self.assertEqual(self.verdict(rules, "/t"), "ok")

    def test_wildcard_end_anchor_and_query(self):
        rules = "User-agent: *\nDisallow: /*.pdf$\nDisallow: /s?q=\nDisallow: /x*y*z\n"
        for path in ("/a/b.pdf", "/s?q=1", "/x1y2z3"):
            self.assertEqual(self.verdict(rules, path), "not_checked", path)
        for path in ("/a/b.pdf?v=1", "/a/b.pdfx", "/s?p=1", "/x1z2y"):
            self.assertEqual(self.verdict(rules, path), "ok", path)

    def test_percent_encoding_is_normalised(self):
        rules = "User-agent: *\nDisallow: /café\nDisallow: /%7ejoe\nDisallow: /a%2fb\n"
        for path in ("/caf%c3%a9", "/~joe", "/%7Ejoe", "/a%2Fb"):
            self.assertEqual(self.verdict(rules, path), "not_checked", path)
        self.assertEqual(self.verdict(rules, "/a/b"), "ok")

    def test_our_group_replaces_the_star_group_and_repeats_are_merged(self):
        rules = ("﻿User-agent: *\nDisallow: /\n\n"
                 "User-agent: other\nUser-Agent: Bond-Research-Skill # us\n"
                 "Sitemap: https://www.acuite.in/s.xml\nDisallow: /one\n\n"
                 "User-agent: bond-research-skill\nDisallow: /two\nDisallow:\n")
        self.assertEqual(self.verdict(rules, "/page"), "ok")
        self.assertEqual(self.verdict(rules, "/one"), "not_checked")
        self.assertEqual(self.verdict(rules, "/two"), "not_checked")

    def test_star_groups_are_merged_when_none_names_us(self):
        rules = "User-agent: *\nDisallow: /one\nUser-agent: GPTBot\nDisallow: /\nUser-agent: *\nDisallow: /two\n"
        self.assertEqual(self.verdict(rules, "/page"), "ok")
        self.assertEqual(self.verdict(rules, "/one"), "not_checked")
        self.assertEqual(self.verdict(rules, "/two"), "not_checked")

    def test_missing_robots_allows_all(self):
        for status in (404, 410, 400):
            fetcher = self.make({ROBOTS: (status, {}, b""), URL: ok()})
            self.assertEqual(fetcher.get("acuite", URL).status, "ok", status)

    def test_refused_or_unreachable_robots_means_not_checked(self):
        replies = [(s, {}, b"") for s in (401, 403, 429, 500, 503)] + [OSError("down")]
        for reply in replies:
            fetcher = self.make({ROBOTS: reply, URL: ok()})
            self.assertNotChecked(fetcher.get("acuite", URL), "robots.txt")
            self.assertNotIn(URL, self.web.calls, reply)

    def test_robots_is_read_once_per_host_with_our_user_agent(self):
        fetcher = self.make({URL: ok(), URL + "2": ok()})
        fetcher.get("acuite", URL)
        fetcher.get("acuite", URL + "2")
        self.assertEqual(self.web.calls, [ROBOTS, URL, URL + "2"])
        self.assertTrue(self.web.headers[0]["User-Agent"].startswith("bond-research-skill/"))


class RateLimitTest(FetchCase):
    def test_requests_to_one_host_are_spaced_including_robots(self):
        fetcher = self.make({URL: ok(), URL + "2": ok()})
        fetcher.get("acuite", URL)
        fetcher.get("acuite", URL + "2")
        self.assertEqual(self.web.times, [0, 2, 4])

    def test_wayback_is_slower_and_hosts_are_independent(self):
        old = "https://web.archive.org/web/2019id_/https://www.acuite.in/page"
        fetcher = self.make({old: ok(), URL: ok()})
        fetcher.get("wayback", old)
        fetcher.get("acuite", URL)
        self.assertEqual(self.web.times, [0, 5, 5, 7])

    def test_a_larger_crawl_delay_is_honoured(self):
        fetcher = self.make({ROBOTS: ok(b"User-agent: *\nCrawl-delay: 10\n"),
                             URL: ok(), URL + "2": ok()})
        fetcher.get("acuite", URL)
        fetcher.get("acuite", URL + "2")
        self.assertEqual(self.web.times, [0, 10, 20])

    def test_an_absurd_crawl_delay_is_not_waited_out(self):
        fetcher = self.make({ROBOTS: ok(b"User-agent: *\nCrawl-delay: 3600\n"), URL: ok()})
        self.assertNotChecked(fetcher.get("acuite", URL), "Crawl-delay")
        self.assertEqual(self.web.calls, [ROBOTS])
        self.assertLess(sum(self.clock.sleeps), 60)


class RetryTest(FetchCase):
    def page(self, *replies):
        fetcher = self.make({URL: list(replies)})
        result = fetcher.get("acuite", URL)
        times = [t for u, t in zip(self.web.calls, self.web.times) if u == URL]
        return fetcher, result, times

    def test_transient_failures_are_retried_with_backoff(self):
        for failure in (TimeoutError(), OSError("reset"), http.client.IncompleteRead(b""),
                        (429, {}, b""), (500, {}, b""), (502, {}, b""), (503, {}, b""),
                        (504, {}, b"")):
            _, result, times = self.page(failure, failure, ok())
            self.assertEqual(result.status, "ok", failure)
            self.assertEqual([t - times[0] for t in times], [0, 2, 6], failure)

    def test_gives_up_after_three_attempts(self):
        _, result, times = self.page((503, {}, b""))
        self.assertNotChecked(result, "HTTP 503")
        self.assertEqual(len(times), 3)
        _, result, times = self.page(TimeoutError())
        self.assertNotChecked(result, "TimeoutError")
        self.assertEqual(len(times), 3)

    def test_retry_after_seconds_or_date_is_honoured(self):
        for value in ("30", "Sun, 15 Jun 2025 15:07:12 GMT"):  # START + 32 s
            self.clock = Clock()
            _, result, times = self.page((429, {"retry-after": value}, b""), ok())
            self.assertEqual(result.status, "ok")
            self.assertEqual(times[1], 32 if "GMT" in value else times[0] + 30, value)

    def test_a_long_retry_after_gives_up_and_leaves_the_host_alone(self):
        fetcher, result, times = self.page((429, {"retry-after": "3600"}, b""), ok())
        self.assertNotChecked(result)
        self.assertNotChecked(fetcher.get("acuite", URL + "2"), "wait")
        self.assertEqual(self.web.calls, [ROBOTS, URL])
        self.assertLess(sum(self.clock.sleeps), 60)


class RedirectTest(FetchCase):
    def test_redirect_is_followed_and_the_final_url_reported(self):
        fetcher = self.make({URL: redirect("/new", 301),
                             "https://www.acuite.in/new": redirect("https://acuite.in/final", 308),
                             "https://acuite.in/final": ok()})
        result = fetcher.get("acuite", URL)
        self.assertEqual((result.status, result.url), ("ok", "https://acuite.in/final"))
        self.assertIn("https://acuite.in/robots.txt", self.web.calls)

    def test_every_hop_is_checked(self):
        for location in ("https://evil.example/x", "ftp://www.acuite.in/x",
                         "https://me@www.acuite.in/x", "https://www.acuite.in:8443/x",
                         "/private", "/Account/Login.aspx?ReturnUrl=%2f", "/sign-in",
                         "/userlogin", ""):
            fetcher = self.make({ROBOTS: ok(b"User-agent: *\nDisallow: /private\n"),
                                 URL: redirect(location)})
            self.assertNotChecked(fetcher.get("acuite", URL))
            self.assertEqual(self.web.calls, [ROBOTS, URL], location)

    def test_a_word_containing_signin_is_not_a_login_url(self):
        target = "https://www.acuite.in/designing-ratings"
        result = self.make({URL: redirect(target), target: ok()}).get("acuite", URL)
        self.assertEqual(result.status, "ok")

    def test_at_most_five_redirects(self):
        chain = {"https://www.acuite.in/{}".format(i): redirect("/{}".format(i + 1))
                 for i in range(5)}
        chain["https://www.acuite.in/5"] = ok()
        self.assertEqual(self.make(chain).get("acuite", "https://www.acuite.in/0").status, "ok")
        chain["https://www.acuite.in/5"] = redirect("/6")
        chain["https://www.acuite.in/6"] = ok()
        self.assertNotChecked(
            self.make(chain).get("acuite", "https://www.acuite.in/0"), "redirect")

    def test_robots_redirects_follow_the_same_rules(self):
        moved = "https://acuite.in/robots.txt"
        fetcher = self.make({ROBOTS: redirect(moved), URL: ok(),
                             moved: ok(b"User-agent: *\nDisallow: /page\n")})
        self.assertNotChecked(fetcher.get("acuite", URL), "disallows")
        fetcher = self.make({ROBOTS: redirect("https://evil.example/robots.txt"), URL: ok()})
        self.assertNotChecked(fetcher.get("acuite", URL), "robots.txt")
        self.assertEqual(self.web.calls, [ROBOTS])


class WaybackTest(FetchCase):
    BASE = "https://web.archive.org"

    def test_archived_copies_of_agent_only_sites_are_never_requested(self):
        fetcher = self.make({})
        for path in ("/web/20190322000000/https://www.crisil.com/a.html",
                     "/web/20190322id_/http://crisil.com:80/a",
                     "/web/2019/www.icra.in/a", "/web/2019/HTTPS://WWW.CareRatings.COM./a",
                     "/web/2019*/bseindia.com", "/web/https://www.nseindia.com/a",
                     "/web/2019/https%3A%2F%2Fwww.moneycontrol.com%2Fa",
                     "/web/2019/https:/archives.nseindia.com/a",
                     "/web/2019/https://me@www.reuters.com/a",
                     "/web/2019/https://web.archive.org/web/2018/https://www.crisil.com/a",
                     "/save/https://www.crisil.com/a"):
            self.assertNotChecked(fetcher.get("wayback", self.BASE + path), "agent_only")
        self.assertEqual(self.web.calls, [])

    def test_archived_copy_of_an_allowed_site_is_fetched(self):
        url = self.BASE + "/web/2019/https://www.acuite.in/page?ref=crisil.com"
        self.assertEqual(self.make({url: ok()}).get("wayback", url).status, "ok")

    def test_a_replay_redirect_into_an_agent_only_site_is_not_followed(self):
        url = self.BASE + "/web/2019/https://www.acuite.in/page"
        target = self.BASE + "/web/2019/https://www.crisil.com/page"
        fetcher = self.make({url: redirect(target), target: ok()})
        self.assertNotChecked(fetcher.get("wayback", url), "agent_only")
        self.assertNotIn(target, self.web.calls)


def html(title="Ratings", body="", pad=0):
    text = "<!DOCTYPE html><html><head><title>{}</title></head><body>{}{}</body></html>"
    return text.format(title, body, "<p>rating rationale</p>" * pad).encode()


PASSWORD = '<form><input name="u"><input type="password" name="p"></form>'
CAPTCHA = '<div class="g-recaptcha" data-sitekey="x"></div>'


class BlockedPageTest(FetchCase):
    def test_block_challenge_and_login_pages_are_not_checked(self):
        pages = {
            "cloudflare title": html("Just a moment..."),
            "denied": html("Access Denied"),
            "attention": html("Attention Required! | Cloudflare"),
            "captcha title": html("Captcha Verification"),
            "login": html("Member Login", PASSWORD),
            "sign in": html("Sign in - Portal", PASSWORD, pad=3000),
            "incapsula": html("", '<iframe src="/_Incapsula_Resource?x=1">Request unsuccessful. '
                              'Incapsula incident ID: 1</iframe>'),
            "cf challenge": html("x", "<script>window._cf_chl_opt={}</script>"),
            "captcha widget": html("Verify", CAPTCHA),
        }
        for name, page in pages.items():
            fetcher = self.make({URL: ok(page)})
            self.assertNotChecked(fetcher.get("acuite", URL), "block")
            self.assertEqual(self.web.calls.count(URL), 1, name)  # never retried or bypassed

    def test_challenge_header_is_not_checked(self):
        reply = ok(html(), {"cf-mitigated": "challenge"})
        self.assertNotChecked(self.make({URL: reply}).get("acuite", URL), "block")

    def test_a_normal_page_with_login_or_captcha_features_is_ok(self):
        pages = [
            html("Ratings", '<a href="/login">Login</a>'),
            html("Ratings", PASSWORD, pad=2000),
            html("Contact us", CAPTCHA, pad=2000),
            html("Ratings", '<script src="/_Incapsula_Resource?SWJ=1"></script>', pad=5000),
            html("Login to our webinar"),
            b"%PDF-1.7 <title>Access Denied</title>",
        ]
        for page in pages:
            result = self.make({URL: ok(page)}).get("acuite", URL)
            self.assertEqual(result.status, "ok", page[:80])

    def test_a_block_page_served_as_robots_txt_disallows(self):
        fetcher = self.make({ROBOTS: ok(html("Just a moment...")), URL: ok()})
        self.assertNotChecked(fetcher.get("acuite", URL), "robots.txt")
        self.assertEqual(self.web.calls, [ROBOTS])


class CacheTest(FetchCase):
    shared_cache = True

    def files(self):
        return sorted(os.path.join(root, name)
                      for root, _, names in os.walk(self.cache_dir) for name in names)

    def test_a_repeat_inside_the_ttl_comes_from_disk_with_the_original_date(self):
        first = self.make({URL: ok()}).get("acuite", URL)
        self.clock.now += 24 * 3600 - 60
        again = self.make({}).get("acuite", URL)  # a new run, same cache folder
        self.assertEqual(again, first)
        self.assertEqual(self.web.calls, [])
        [path] = self.files()
        self.assertEqual(os.path.dirname(path), os.path.join(self.cache_dir, "acuite"))
        self.assertEqual(os.path.basename(path), hashlib.sha256(URL.encode()).hexdigest() + ".json")

    def test_the_final_url_is_cached_too(self):
        pages = {URL: redirect("/new"), "https://www.acuite.in/new": ok()}
        self.make(pages).get("acuite", URL)
        self.assertEqual(self.make({}).get("acuite", URL).url, "https://www.acuite.in/new")

    def test_expired_future_dated_or_corrupt_entries_refetch(self):
        self.make({URL: ok()}).get("acuite", URL)
        for jump in (24 * 3600 + 60, -3600):
            self.clock.now += jump
            self.assertEqual(self.make({URL: ok()}).get("acuite", URL).status, "ok")
            self.assertIn(URL, self.web.calls, jump)
        for junk in ("not json", "[]", '{"url": 1}'):
            with open(self.files()[0], "w") as handle:
                handle.write(junk)
            self.assertEqual(self.make({URL: ok()}).get("acuite", URL).body, PAGE)
            self.assertIn(URL, self.web.calls, junk)

    def test_wayback_entries_last_thirty_days(self):
        url = "https://web.archive.org/web/2019/https://www.acuite.in/page"
        self.make({url: ok()}).get("wayback", url)
        self.clock.now += 29 * 24 * 3600
        self.make({}).get("wayback", url)
        self.assertEqual(self.web.calls, [])

    def test_a_failed_refetch_gives_no_stale_data(self):
        self.make({URL: ok()}).get("acuite", URL)
        self.clock.now += 25 * 3600
        self.assertNotChecked(self.make({URL: (403, {}, b"")}).get("acuite", URL))

    def test_only_ok_pages_are_cached(self):
        fetcher = self.make({URL: [(404, {}, b""), ok()]})
        fetcher.get("acuite", URL)
        self.assertEqual(self.files(), [])
        self.assertEqual(fetcher.get("acuite", URL).status, "ok")

    def test_memory_only_source_never_touches_disk(self):
        url = "https://www.cdslindia.com/x.html"
        fetcher = self.make({url: ok()})
        fetcher.get("cdsl", url)
        self.assertEqual(fetcher.get("cdsl", url).body, PAGE)
        self.assertEqual(self.web.calls.count(url), 1)
        self.assertEqual(self.files(), [])

    def test_disk_errors_do_not_break_a_fetch(self):
        blocker = os.path.join(self.cache_dir, "file")
        open(blocker, "w").close()
        self.cache_dir = blocker  # a file where the cache folder should be
        self.assertEqual(self.make({URL: ok()}).get("acuite", URL).status, "ok")


class FakeHTTPS(urllib.request.HTTPSHandler):
    """Answers in place of the socket layer; the rest of urllib runs for real."""

    def __init__(self, code, headers, body=b""):
        super().__init__()
        self.reply = (code, headers, body)
        self.requests = []

    def https_open(self, request):
        self.requests.append((request.full_url, dict(request.header_items()), request.timeout))
        code, headers, body = self.reply
        message = email.message.Message()
        for name, value in headers.items():
            message[name] = value
        response = urllib.response.addinfourl(io.BytesIO(body), message, request.full_url, code)
        response.msg = "x"
        return response


class WireHTTPS(urllib.request.HTTPSHandler):
    """A real http.client response parsed from recorded bytes instead of a socket."""

    def __init__(self, wire):
        super().__init__()
        self.wire = wire

    def https_open(self, request):
        sock = type("Sock", (), {"makefile": lambda _, mode: io.BytesIO(self.wire)})()
        response = http.client.HTTPResponse(sock)
        response.begin()
        response.url, response.msg = request.full_url, response.reason
        return response


HEAD = b"HTTP/1.1 200 OK\r\n"
LENGTH = HEAD + b"Content-Length: %d\r\n\r\n"
CHUNKED = HEAD + b"Transfer-Encoding: chunked\r\n\r\n"


def over_wire(wire, **options):
    return UrllibTransport(handlers=[WireHTTPS(wire)], **options)(URL, {})


class UrllibTransportTest(unittest.TestCase):
    def test_returns_status_lowercase_headers_and_body(self):
        fake = FakeHTTPS(200, {"Content-Type": "text/html"}, b"hello")
        reply = UrllibTransport(timeout=7, handlers=[fake])(URL, {"User-Agent": "me/1"})
        self.assertEqual(reply, (200, {"content-type": "text/html"}, b"hello"))
        [(url, headers, timeout)] = fake.requests
        self.assertEqual((url, headers["User-agent"], timeout), (URL, "me/1", 7))

    def test_redirects_are_returned_not_followed(self):
        fake = FakeHTTPS(302, {"Location": "https://evil.example/"})
        status, headers, _ = UrllibTransport(handlers=[fake])(URL, {})
        self.assertEqual((status, headers["location"]), (302, "https://evil.example/"))
        self.assertEqual(len(fake.requests), 1)

    def test_http_errors_become_replies(self):
        fake = FakeHTTPS(429, {"Retry-After": "9"}, b"slow")
        self.assertEqual(UrllibTransport(handlers=[fake])(URL, {}),
                         (429, {"retry-after": "9"}, b"slow"))

    def test_reads_no_more_than_one_byte_over_the_cap(self):
        fake = FakeHTTPS(200, {}, b"0" * (21 * 1024 * 1024))
        _, _, body = UrllibTransport(handlers=[fake])(URL, {})
        self.assertEqual(len(body), 20 * 1024 * 1024 + 1)

    def test_it_is_the_default_transport(self):
        with tempfile.TemporaryDirectory() as folder:
            result = Fetcher(cache_dir=folder, sleep=lambda seconds: None).get("acuite", URL)
        # The test run blocks sockets, so the real transport can only fail politely.
        self.assertEqual(result.status, "not_checked")
        self.assertEqual(result.reason, "fetch failed: RuntimeError")  # the guard's error


class WaybackGuardTest(FetchCase):
    BASE = "https://web.archive.org"

    def test_only_a_literal_replay_of_an_allowed_script_source_is_requested(self):
        paths = [
            "/web//https://www.crisil.com/a", "/web/2019//https://www.crisil.com/a",
            "/web/2019/%2Fhttps://www.crisil.com/a", "/web/2019/%20https://www.crisil.com/a",
            "/web/2019/http:%09//www.crisil.com/a", "/web/2019/https://www%252Ecrisil.com/a",
            "/web/2019/https://www%2Eacuite.in/a", "/save/_embed/https://www.acuite.in/a",
            "/save?url=https://www.crisil.com/a", "/cdx/search/cdx?url=crisil.com",
            "/web/2019/https://www.livemint.com/a", "/web/2019/www.acuite.in/a",
            "/web/2019/https://www.acuite.in:8080/a", "/web/2019/https://me@www.acuite.in/a",
            "/web/2019/https://www.acuite.in:/a", "/web/2019/https://www.acuite.in:443x/a",
            "/web/2019*/https://www.acuite.in/a", "/web/201/https://www.acuite.in/a",
            "/web/2019cs_/https://www.acuite.in/a", "/web/2019/https://www.acuite.in.evil.com/a",
            "/web/2019/https://web.archive.org/web/2019/https://www.crisil.com/a",
        ]
        fetcher = self.make({})
        for path in paths:
            self.assertNotChecked(fetcher.get("wayback", self.BASE + path), "agent_only")
        self.assertEqual(self.web.calls, [], self.web.calls)

    def test_allowed_replay_forms_are_fetched(self):
        for path in ("/web/2019/https://www.sebi.gov.in", "/web/20190322000000id_/http://WWW.Acuite.in/a",
                     "/web/2019/https://infomerics.com?x=1"):
            url = self.BASE + path
            self.assertEqual(self.make({url: ok()}).get("wayback", url).status, "ok", path)

    def test_redirect_hops_are_held_to_the_same_form(self):
        url = self.BASE + "/web/2019/https://www.acuite.in/page"
        for location in ("/web//https://www.crisil.com/a", "/save/https://www.acuite.in/a"):
            fetcher = self.make({url: redirect(location)})
            self.assertNotChecked(fetcher.get("wayback", url), "agent_only")
            self.assertEqual(len(self.web.calls), 2, self.web.calls)


class WaybackMemoryOnlyTest(FetchCase):
    shared_cache = True

    def test_cdsl_through_wayback_is_refused_and_nothing_is_stored(self):
        url = "https://web.archive.org/web/2019/https://www.cdslindia.com/x.html"
        self.assertNotChecked(self.make({url: ok()}).get("wayback", url))
        self.assertEqual(self.web.calls, [])
        self.assertEqual(os.listdir(self.cache_dir), [])


class TruncatedBodyTest(FetchCase):
    def test_a_body_shorter_than_content_length_is_an_incomplete_read(self):
        for wire in (LENGTH % 100 + b"<html>half",
                     CHUNKED + b"a\r\nhalf"):
            with self.assertRaises(http.client.IncompleteRead, msg=wire):
                over_wire(wire)

    def test_a_truncated_error_reply_keeps_its_status_and_headers(self):
        wire = b"HTTP/1.1 429 Slow\r\nRetry-After: 3600\r\nContent-Length: 9\r\n\r\nab"
        status, headers, _ = over_wire(wire)
        self.assertEqual((status, headers["retry-after"]), (429, "3600"))

    def test_whole_bodies_are_read(self):
        for wire in (LENGTH % 5 + b"hello", CHUNKED + b"5\r\nhello\r\n0\r\n\r\n",
                     HEAD + b"\r\nhello"):
            self.assertEqual(over_wire(wire)[2], b"hello", wire)

    def test_a_truncated_page_is_retried_and_never_cached(self):
        def transport(url, headers):
            calls.append(url)
            if url == ROBOTS:
                return (404, {}, b"")
            return over_wire(LENGTH % 100 + b"<html>half")

        calls = []
        fetcher = Fetcher(cache_dir=self.cache_dir, transport=transport,
                          clock=self.clock, sleep=self.clock.sleep)
        self.assertNotChecked(fetcher.get("acuite", URL), "IncompleteRead")
        self.assertEqual(calls.count(URL), 3)
        self.assertEqual(os.listdir(self.cache_dir), [])


class AmbiguousPathTest(FetchCase):
    BAD = ("/a/../b", "/a/./b", "/a/%2e%2E/b", "/a/.%2e", "/%2e/b", "//a", "//www.crisil.com/a")

    def test_dot_segments_and_double_slash_paths_are_never_requested(self):
        fetcher = self.make({})
        for path in self.BAD:
            self.assertNotChecked(fetcher.get("acuite", "https://www.acuite.in" + path), "path")
        old = "https://web.archive.org/web/2019/https://www.acuite.in/a/%2e%2e/b"
        self.assertNotChecked(fetcher.get("wayback", old), "path")
        self.assertEqual(self.web.calls, [])

    def test_the_same_applies_to_redirect_hops(self):
        for path in self.BAD:
            fetcher = self.make({URL: redirect("https://www.acuite.in" + path)})
            self.assertNotChecked(fetcher.get("acuite", URL), "path")
            self.assertEqual(self.web.calls, [ROBOTS, URL], path)

    def test_dots_inside_a_name_or_query_are_fine(self):
        url = "https://www.acuite.in/.well-known/a..b.pdf?x=/../"
        self.assertEqual(self.make({url: ok()}).get("acuite", url).status, "ok")


class MoreBlockPagesTest(FetchCase):
    def test_other_block_and_login_pages_are_not_checked(self):
        login = '<form><input type="text" name="mobile"><button>Send OTP</button></form>'
        pages = {
            "iis": html("403 - Forbidden: Access is denied."),
            "perimeterx": html("Access to this page has been denied"),
            "imperva": html("Pardon Our Interruption"),
            "whitespace": b"\r\n \t" * 600 + html("Access Denied"),
            "utf16 le": html("Access Denied").decode().encode("utf-16"),
            "utf16 be": b"\xfe\xff" + html("Access Denied").decode().encode("utf-16-be"),
            "otp login": html("Investor Login", login),
            "tel sign in": html("Sign In", '<input type="tel" id="x">'),
            "otp field": html("Login", '<input id="txtOTP">'),
        }
        for name, page in pages.items():
            result = self.make({URL: ok(page)}).get("acuite", URL)
            self.assertEqual(result.status, "not_checked", name)


class FalseBlockTest(FetchCase):
    def verdict(self, page):
        return self.make({URL: ok(page)}).get("acuite", URL).status

    def test_invisible_recaptcha_on_a_page_with_content_is_not_a_block(self):
        script = '<script src="https://www.google.com/recaptcha/api.js?render=6Lc"></script>'
        self.assertEqual(self.verdict(html("Ratings", script, pad=20)), "ok")
        self.assertEqual(self.verdict(html("Please wait", script)), "not_checked")
        explicit = script.replace("6Lc", "explicit")
        self.assertEqual(self.verdict(html("Ratings", explicit, pad=20)), "not_checked")

    def test_a_generic_block_title_needs_to_be_whole_or_on_a_small_page(self):
        article = "Security check of lenders tightened"
        self.assertEqual(self.verdict(html(article, pad=2000)), "ok")
        self.assertEqual(self.verdict(html("Access denied to credit, says study", pad=2000)), "ok")
        self.assertEqual(self.verdict(html("Security Check", pad=2000)), "not_checked")
        self.assertEqual(self.verdict(html("Just a moment...", pad=2000)), "not_checked")
        self.assertEqual(self.verdict(html(article)), "not_checked")


class Trickle(io.BytesIO):
    """A server sending one byte every 25 seconds."""

    def __init__(self, clock, size):
        super().__init__(b"x" * size)
        self.clock = clock

    def read1(self, size=-1):
        chunk = super().read1(1)
        self.clock.now += 25 if chunk else 0
        return chunk

    def read(self, size=-1):
        self.clock.now += 25 * len(self.getbuffer())
        return super().read(size)


class DeadlineTest(unittest.TestCase):
    def download(self, size):
        clock = Clock()
        fake = FakeHTTPS(200, {})
        fake.https_open = lambda request: self.response(request, Trickle(clock, size))
        return UrllibTransport(handlers=[fake], deadline=60, clock=clock)(URL, {})

    def response(self, request, body):
        response = urllib.response.addinfourl(body, email.message.Message(),
                                              request.full_url, 200)
        response.msg = "x"
        return response

    def test_a_download_past_the_overall_deadline_fails(self):
        with self.assertRaises(TimeoutError):
            self.download(1000)

    def test_a_slow_download_inside_the_deadline_is_whole(self):
        self.assertEqual(self.download(2)[2], b"xx")


class CrawlDelayGroupTest(FetchCase):
    def test_a_crawl_delay_line_does_not_end_a_user_agent_group(self):
        rules = b"User-agent: bond-research-skill\nCrawl-delay: 3\nUser-agent: other\nDisallow: /page\n"
        fetcher = self.make({ROBOTS: ok(rules), URL: ok()})
        self.assertNotChecked(fetcher.get("acuite", URL), "disallows")


class EmptyQueryTest(FetchCase):
    def test_a_trailing_empty_query_is_matched_against_robots(self):
        url = URL + "?"
        fetcher = self.make({ROBOTS: ok(b"User-agent: *\nDisallow: /page?\n"), url: ok()})
        self.assertNotChecked(fetcher.get("acuite", url), "disallows")


class WaybackExpiryTest(FetchCase):
    shared_cache = True

    def test_wayback_entries_expire_after_thirty_days(self):
        url = "https://web.archive.org/web/2019/https://www.acuite.in/page"
        self.make({url: ok()}).get("wayback", url)
        self.clock.now += 31 * 24 * 3600
        self.make({url: ok()}).get("wayback", url)
        self.assertIn(url, self.web.calls)


class RetryAfterEdgeTest(FetchCase):
    def test_a_huge_retry_after_holds_the_host(self):
        fetcher = self.make({URL: [(429, {"retry-after": "9" * 5000}, b""), ok()]})
        self.assertNotChecked(fetcher.get("acuite", URL))
        self.assertNotChecked(fetcher.get("acuite", URL), "wait")
        self.assertEqual(self.web.calls, [ROBOTS, URL])

    def test_a_date_with_unknown_zone_is_read_as_utc(self):
        before = os.environ.get("TZ")
        self.addCleanup(time.tzset)
        self.addCleanup(lambda: os.environ.pop("TZ") if before is None
                        else os.environ.update(TZ=before))
        os.environ["TZ"] = "Asia/Kolkata"
        time.tzset()
        reply = (429, {"retry-after": "Sun, 15 Jun 2025 15:07:12 -0000"}, b"")  # START + 32 s
        result = self.make({URL: [reply, ok()]}).get("acuite", URL)
        self.assertEqual(result.status, "ok")
        self.assertEqual(self.web.times[-1], 32)


class InfomericsStorageTest(FetchCase):
    """infomerics.com PDF links redirect to Infomerics' own storage host."""

    PDF_URL = "https://infomerics.com/admin/uploads/x.pdf"
    STORED = "https://infomericstorage.blob.core.windows.net/uploads/x.pdf"

    def test_the_redirect_to_infomerics_storage_is_followed(self):
        fetcher = self.make({self.PDF_URL: redirect(self.STORED, 307), self.STORED: ok(b"%PDF-1")})
        result = fetcher.get("infomerics", self.PDF_URL)
        self.assertEqual((result.status, result.url, result.body), ("ok", self.STORED, b"%PDF-1"))

    def test_another_blob_storage_account_is_not_followed(self):
        other = "https://other.blob.core.windows.net/uploads/x.pdf"
        fetcher = self.make({self.PDF_URL: redirect(other, 307), other: ok()})
        self.assertNotChecked(fetcher.get("infomerics", self.PDF_URL), "host")
        self.assertNotIn(other, self.web.calls)

    def test_an_archived_copy_of_the_storage_host_is_not_read(self):
        url = "https://web.archive.org/web/2019/" + self.STORED
        fetcher = self.make({url: ok()})
        self.assertNotChecked(fetcher.get("wayback", url))
        self.assertEqual(self.web.calls, [])


if __name__ == "__main__":
    unittest.main()


class WaybackDefaultPortTest(FetchCase):
    BASE = "https://web.archive.org"

    def test_an_archived_url_with_the_default_port_is_fetched(self):
        for path in ("/web/20190101000000/http://www.acuite.in:80/x",
                     "/web/20190101000000/https://www.sebi.gov.in:443/x",
                     "/web/2019/http://infomerics.com:80"):
            url = self.BASE + path
            self.assertEqual(self.make({url: ok()}).get("wayback", url).status, "ok", path)

    def test_the_port_must_match_the_scheme(self):
        fetcher = self.make({})
        for path in ("/web/2019/https://www.acuite.in:80/x", "/web/2019/http://www.acuite.in:443/x",
                     "/web/2019/http://www.crisil.com:80/x"):
            self.assertNotChecked(fetcher.get("wayback", self.BASE + path), "agent_only")
        self.assertEqual(self.web.calls, [])


class BlockTitleWithSiteNameTest(FetchCase):
    def verdict(self, page):
        return self.make({URL: ok(page)}).get("acuite", URL).status

    def test_a_large_block_page_with_a_site_name_in_the_title_is_not_checked(self):
        for title in ("Access Denied | Acuite", "Access denied - SiteName",
                      "Request Rejected \u2013 Portal", "Just a moment... | Example"):
            self.assertEqual(self.verdict(html(title, pad=2000)), "not_checked", title)

    def test_an_article_title_with_a_site_name_is_ok(self):
        for title in ("Access denied to credit, says study | Acuite",
                      "Security check of lenders tightened - SiteName"):
            self.assertEqual(self.verdict(html(title, pad=2000)), "ok", title)


class DowngradeTest(FetchCase):
    def test_an_https_page_redirecting_to_http_is_not_followed(self):
        for location in ("http://www.acuite.in/page2", "HTTP://www.acuite.in/page2",
                         "Http://acuite.in/page2"):
            fetcher = self.make({URL: redirect(location)})
            self.assertNotChecked(fetcher.get("acuite", URL), "https to http")
            self.assertEqual(self.web.calls, [ROBOTS, URL], location)

    def test_http_to_https_is_followed(self):
        start, target = "http://www.acuite.in/page", "https://www.acuite.in/page"
        fetcher = self.make({start: redirect(target, 301), target: ok()})
        self.assertEqual(fetcher.get("acuite", start).status, "ok")
