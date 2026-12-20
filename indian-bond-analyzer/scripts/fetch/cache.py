"""Cache of ok pages: one JSON file per URL, or memory only where storing is banned."""

import base64
import datetime
import hashlib
import json
import os
import tempfile


class Cache:
    def __init__(self, directory, clock):
        self._directory = directory
        self._clock = clock
        self._memory = {}

    def _path(self, source_name, url):
        name = hashlib.sha256(url.encode()).hexdigest() + ".json"
        return os.path.join(self._directory, source_name, name)

    def load(self, source_name, url, ttl):
        """Return (final_url, fetched_at, body), or None if missing, stale or damaged."""
        try:
            entry = self._memory.get((source_name, url))
            if entry is None:
                with open(self._path(source_name, url), encoding="utf-8") as handle:
                    entry = json.load(handle)
            fetched = datetime.datetime.fromisoformat(entry["fetched_at"])
            age = self._clock() - fetched.timestamp()
            if entry["url"] != url or fetched.utcoffset() is None or not 0 <= age <= ttl:
                return None
            return (entry["final_url"], entry["fetched_at"],
                    base64.b64decode(entry["body"], validate=True))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def save(self, source_name, url, final_url, fetched_at, body, memory_only):
        entry = {"url": url, "final_url": final_url, "fetched_at": fetched_at,
                 "body": base64.b64encode(body).decode("ascii")}
        if memory_only:
            self._memory[(source_name, url)] = entry
            return
        path = self._path(source_name, url)
        temp = None
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handle, temp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(entry, out)
            os.replace(temp, path)
        except OSError:  # the cache is a convenience; the fetch still succeeded
            if temp and os.path.exists(temp):
                os.remove(temp)
