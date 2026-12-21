import collections
import datetime
import email.utils
import http.client
import os
import re
import time
import urllib.parse

from . import robots
from .blocked import is_blocked
from .cache import Cache
from .sources import ARCHIVABLE_HOSTS, SOURCES
from .transport import MAX_BODY, UrllibTransport

TOKEN = "bond-research-skill"
USER_AGENT = TOKEN + "/0.1 (research aid; respects robots.txt)"
MAX_WAIT = 60  # never sleep longer than this for a site; give up instead
MAX_REDIRECTS = 5
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
# "/login", "/Account/SignIn.aspx", "/userlogin" but not "/designing".
LOGIN_PATH = re.compile(r"(^|[/_.-])(user|member)?(log[-_]?[io]n|sign[-_]?[io]n|sso)"
                        r"(page)?($|[/_.-])", re.I)
# The only Wayback form allowed; the archived host must be literal (no user or encoding),
# with at most the scheme's own default port, which Wayback often writes (http://host:80/).
REPLAY = re.compile(r"/web/[0-9]{4,14}(?:id_)?/(https?)://([^/?#:@%]+)(?::(80|443))?(?=[/?]|$)")
DEFAULT_PORT = {"http": "80", "https": "443"}
ATTEMPTS = 3
RETRY_STATUSES = (429, 500, 502, 503, 504)
NETWORK_ERRORS = (OSError, http.client.HTTPException)
DEFAULT_CACHE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cache")

# status is "ok" or "not_checked", never "not_found": only a parser can say nothing exists.
Result = collections.namedtuple("Result", "status body url fetched_at reason")


class _NotChecked(Exception):
    """The reason a page was not read."""


def _clean(url):
    """Drop the fragment and percent-encode spaces and other unsafe characters."""
    return urllib.parse.quote(url.split("#")[0], safe="!$%&'()*+,/:;=?@[]-._~")


def _check_url(source, url, for_robots=False):
    """Return the split URL, or refuse it."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        raise _NotChecked("malformed URL")
    if parts.scheme not in ("http", "https"):
        raise _NotChecked("not an http or https URL")
    if "@" in parts.netloc:
        raise _NotChecked("URL carries user info")
    if port not in (None, {"http": 80, "https": 443}[parts.scheme]):
        raise _NotChecked("URL uses a non-default port")
    if parts.hostname not in source.hosts:
        raise _NotChecked("host is not one of this source's hosts")
    segments = re.sub("%2e", ".", parts.path, flags=re.I).split("/")
    if parts.path.startswith("//") or "." in segments or ".." in segments:
        raise _NotChecked("ambiguous path (dot segments or leading //)")
    if parts.hostname.endswith("archive.org"):
        rest = url[url.index(parts.netloc) + len(parts.netloc):]
        replay = REPLAY.match(rest)
        allowed = rest == "/robots.txt" if for_robots else (
            replay and replay.group(2).lower() in ARCHIVABLE_HOSTS
            and replay.group(3) in (None, DEFAULT_PORT[replay.group(1)]))
        if not allowed:
            raise _NotChecked("not a replay of an allowed site "
                              "(agent_only and memory_only sites are refused)")
    return parts


def _retry_after(value, now):
    """Seconds asked for by a Retry-After header (seconds or HTTP date), else 0."""
    if re.fullmatch("[0-9]+", value.strip()):
        return float(value)  # a huge number becomes inf, which still holds the host
    try:
        moment = email.utils.parsedate_to_datetime(value)
        if moment.tzinfo is None:  # "-0000": no zone information, so read it as UTC
            moment = moment.replace(tzinfo=datetime.timezone.utc)
        return max(0, moment.timestamp() - now)
    except (TypeError, ValueError, OverflowError):
        return 0


def _iso(seconds):
    return datetime.datetime.fromtimestamp(int(seconds), datetime.timezone.utc).isoformat()


class Fetcher:
    def __init__(self, cache_dir=DEFAULT_CACHE, transport=None, clock=time.time,
                 sleep=time.sleep):
        self._cache = Cache(cache_dir, clock)
        self._transport = transport or UrllibTransport()
        self._clock = clock
        self._sleep = sleep
        self._last = {}  # host -> time of the last request
        self._delays = {}  # host -> seconds required between requests
        self._hold = {}  # host -> earliest next request (backoff, Retry-After)
        self._read = set()  # the addresses read, as they were asked for (was_read)
        self._robots = {}  # (scheme, host) -> Rules, or the reason it cannot be used

    def get(self, source_name, url):
        source = SOURCES[source_name]  # an unknown name is a programmer error
        asked = url
        try:
            url = _clean(url)
            result = self._fetch(source_name, source, url)
            self._read.add(asked)
            return result
        except _NotChecked as refusal:
            return Result("not_checked", None, url, None, str(refusal))
        except Exception as error:  # nothing a site, network or disk does may stop the run
            return Result("not_checked", None, url, None,
                          "fetch failed: {}".format(type(error).__name__))

    def was_read(self, url):
        """True when get read this address in this run (from the web or the cache)."""
        return url in self._read

    def _fetch(self, source_name, source, url):
        if not source.script:
            raise _NotChecked("source does not allow scripts (agent_only)")
        _check_url(source, url)
        cached = self._cache.load(source_name, url, source.ttl)
        if cached:
            final, fetched_at, body = cached
            return Result("ok", body, final, fetched_at, "")
        status, headers, body, final = self._follow(source, url, obey_robots=True)
        if status != 200:
            raise _NotChecked("HTTP {}".format(status))
        if len(body) > MAX_BODY:
            raise _NotChecked("page too large")
        if not body:
            raise _NotChecked("empty page")
        if headers.get("content-encoding", "identity") != "identity":
            raise _NotChecked("unexpected content encoding")
        if is_blocked(headers, body):
            raise _NotChecked("blocked, CAPTCHA or login page")
        fetched_at = _iso(self._clock())
        self._cache.save(source_name, url, final, fetched_at, body, source.memory_only)
        return Result("ok", body, final, fetched_at, "")

    def _follow(self, source, url, obey_robots):
        """Request url, checking every redirect hop as strictly as the first URL."""
        for _ in range(MAX_REDIRECTS + 1):
            parts = _check_url(source, url, for_robots=not obey_robots)
            if obey_robots:
                self._check_robots(source, parts, url)
            status, headers, body = self._request(source, url)
            if status not in REDIRECT_STATUSES or not headers.get("location"):
                return status, headers, body, url
            previous = url
            url = _clean(urllib.parse.urljoin(url, headers["location"].strip()))
            schemes = [urllib.parse.urlsplit(u).scheme.lower() for u in (previous, url)]
            if schemes == ["https", "http"]:
                raise _NotChecked("redirected from https to http")
            if LOGIN_PATH.search(urllib.parse.urlsplit(url).path):
                raise _NotChecked("redirected to a login page")
        raise _NotChecked("too many redirects")

    def _request(self, source, url):
        """One polite request with retries. Raise a network error after the last try."""
        host = urllib.parse.urlsplit(url).hostname
        for attempt in range(1, ATTEMPTS + 1):
            self._throttle(source, host)
            backoff = source.delay * 2 ** (attempt - 1)
            try:
                status, headers, body = self._transport(url, {"User-Agent": USER_AGENT})
            except NETWORK_ERRORS:
                if attempt == ATTEMPTS:
                    raise
                self._hold[host] = self._clock() + backoff
                continue
            finally:
                self._last[host] = self._clock()
            if status not in RETRY_STATUSES:
                break
            asked = _retry_after(headers.get("retry-after", ""), self._clock())
            self._hold[host] = self._clock() + max(backoff, asked)
            if asked > MAX_WAIT:
                break
        return status, headers, body

    def _throttle(self, source, host):
        now = self._clock()
        delay = max(source.delay, self._delays.get(host, 0))
        ready = max(self._last.get(host, now - delay) + delay, self._hold.get(host, now))
        if ready - now > MAX_WAIT:
            raise _NotChecked("the site asked us to wait too long")
        if ready > now:
            self._sleep(ready - now)

    def _check_robots(self, source, parts, url):
        key = (parts.scheme, parts.hostname)
        if key not in self._robots:
            self._robots[key] = self._read_robots(source, "{}://{}/robots.txt".format(*key))
        rules = self._robots[key]
        if isinstance(rules, str):
            raise _NotChecked(rules)
        if rules.crawl_delay > MAX_WAIT:
            raise _NotChecked("robots.txt Crawl-delay is too long to wait for")
        self._delays[parts.hostname] = max(rules.crawl_delay,
                                           self._delays.get(parts.hostname, 0))
        path = (parts.path or "/") + ("?" + parts.query if "?" in url else "")  # keep a bare "?"
        if not rules.allows(path):
            raise _NotChecked("robots.txt disallows this page")

    def _read_robots(self, source, url):
        try:
            status, headers, body, _ = self._follow(source, url, obey_robots=False)
        except NETWORK_ERRORS:
            return "robots.txt could not be read"
        except _NotChecked as refusal:
            return "robots.txt could not be read: {}".format(refusal)
        if status == 200:
            if is_blocked(headers, body):
                return "robots.txt is behind a block or CAPTCHA page"
            return robots.parse(body.decode("utf-8", "replace"), TOKEN)
        if 400 <= status < 500 and status not in (401, 403, 429):
            return robots.Rules()
        return "robots.txt could not be read: HTTP {}".format(status)
