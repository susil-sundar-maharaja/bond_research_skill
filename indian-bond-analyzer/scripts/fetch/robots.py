"""RFC 9309 robots.txt matching (urllib.robotparser lacks wildcards and longest match)."""

import re
import string
import urllib.parse

_UNRESERVED = string.ascii_letters + string.digits + "-._~"


def _normalise(text):
    """One spelling per path: non-ASCII encoded, unreserved decoded, hex upper case."""
    text = urllib.parse.quote(text, safe=string.punctuation)

    def fix(match):
        char = chr(int(match.group(1), 16))
        return char if char in _UNRESERVED else match.group(0).upper()

    return re.sub("%([0-9A-Fa-f]{2})", fix, text)


def _matches(pattern, path):
    """Prefix match where * is any run of characters and a final $ pins the end."""
    anchored = pattern.endswith("$")
    parts = (pattern[:-1] if anchored else pattern).split("*")
    if not path.startswith(parts[0]):
        return False
    position = len(parts[0])
    last = parts.pop() if anchored and len(parts) > 1 else None
    for part in parts[1:]:
        found = path.find(part, position)
        if found < 0:
            return False
        position = found + len(part)
    if last is not None:
        return path.endswith(last) and len(path) - len(last) >= position
    return not anchored or position == len(path)


class Rules:
    def __init__(self, rules=(), crawl_delay=0):
        self._rules = rules  # (pattern, allow)
        self.crawl_delay = crawl_delay

    def allows(self, path):
        path = _normalise(path).replace("*", "%2A").replace("$", "%24")
        matched = [(len(p), allow) for p, allow in self._rules if _matches(p, path)]
        return max(matched)[1] if matched else True  # longest wins; True wins a tie


def parse(text, token):
    """Return the Rules that apply to token: its own groups, else the * groups."""
    groups, delays = {}, {}
    agents, in_rules = [], False
    for line in text.lstrip("﻿").splitlines():
        key, colon, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not colon:
            continue
        if key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            name = "*" if value == "*" else re.match("[A-Za-z_-]*", value).group(0).lower()
            agents.append(name)
            groups.setdefault(name, [])
        elif key in ("allow", "disallow"):
            in_rules = True
            if value:
                for name in agents:
                    groups[name].append((_normalise(value), key == "allow"))
        elif key == "crawl-delay":
            if re.fullmatch(r"\d+(\.\d+)?", value):
                for name in agents:
                    delays[name] = max(delays.get(name, 0), float(value))
    name = token if token in groups else "*"
    return Rules(groups.get(name, []), delays.get(name, 0))
