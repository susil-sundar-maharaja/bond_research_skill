"""The real transport: transport(url, headers) -> (status, headers, body).

TLS verification is urllib's default and is never turned off.
"""

import http.client
import time
import urllib.error
import urllib.request

MAX_BODY = 20 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # the Fetcher follows redirects itself, checking every hop


class UrllibTransport:
    def __init__(self, timeout=30, handlers=(), deadline=60, clock=time.monotonic):
        self._timeout = timeout  # per socket operation
        self._deadline = deadline  # for the whole request, against a trickling server
        self._clock = clock
        self._opener = urllib.request.build_opener(_NoRedirect, *handlers)

    def __call__(self, url, headers):
        request = urllib.request.Request(url, headers=headers)
        end = self._clock() + self._deadline
        try:
            response = self._opener.open(request, timeout=self._timeout)
        except urllib.error.HTTPError as error:  # any non-2xx answer
            response = error
        with response:
            return (response.code, {k.lower(): v for k, v in response.headers.items()},
                    self._read(response, end))

    def _read(self, response, end):
        body = bytearray()
        while len(body) <= MAX_BODY:
            # read1 returns after one receive, so the deadline is checked as bytes arrive.
            chunk = response.read1(min(65536, MAX_BODY + 1 - len(body)))
            if self._clock() > end:
                raise TimeoutError("download took too long")
            if not chunk:
                break
            body += chunk
        body = bytes(body)
        # http.client returns a short body silently when read in pieces; length is what
        # Content-Length promised and never arrived.
        missing = getattr(response, "length", None)
        if response.code == 200 and missing and len(body) <= MAX_BODY:
            raise http.client.IncompleteRead(body, missing)
        return body
