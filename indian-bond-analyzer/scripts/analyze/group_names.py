"""Which company a quote names, and whose page an address is (ADR 0007): the one reading the
group companies (analyze/group.py) and the group lists (analyze/group_lists.py) share.

- A company's name as a quote must hold it (core): plain words (quoted.plain_words) without a
  leading "the", its legal ending (Limited, Ltd, Pvt ...) or "and" ("&" and "and" are the same).
- forms: every name form of each company: its core name, the Issuer's short names, and each
  abbreviation a quote states in brackets right after a core name ("IL&FS Financial Services
  Ltd. (IFIN)", "Limited (YPIPL; 'Crisil A/Positive')"). An abbreviation two companies would
  share is dropped, never guessed.
- published, kind, row_form: a list row's name without a bracketed aside at its end, and the
  form it is matched by (an LLP and a company of the same core name are two companies).
- names_company: a text names a company by one of its forms, as whole words, the longest form
  first, so a shorter name inside a longer one does not count. Two companies sharing a word
  ("Acme") are never the same company by that alone.
- page_key, own_pages, is_own: a page address as compared, and whether it is a page of one of
  the Issuer's own Ratings.
"""

import re
import urllib.parse

import bundle
from analyze import news, quoted


def plain(quote):
    """A quote as names are looked for in it: plain words (quoted.plain_words), "and"
    dropped (so "&" and "and" are the same), or None when it is not plain one-line text."""
    words = quoted.plain_words(quote) if isinstance(quote, str) else None
    return None if words is None else " ".join(w for w in words.split() if w != "and")


def core(name):
    """A company name as a quote must hold it: plain words without a leading "the", the legal
    ending (Limited, Ltd ...) and "and"; None when nothing is left."""
    words = plain(name)
    parts = words.split() if words else []
    if parts and parts[0] == "the":
        parts = parts[1:]
    while parts and parts[-1] in news.LEGAL_SUFFIXES:
        parts = parts[:-1]
    return " ".join(parts) or None


def form(name):
    """The core name as a tuple of words, or None."""
    found = core(name)
    return tuple(found.split()) if found else None


def tokens(text):
    words = plain(text)
    return words.split() if words else []


# A bracketed aside at the end of a list row's name: "(Issuer)", "(YPL)", "(formerly ...)".
_ASIDE = re.compile(r"(\s*\([^()]*\))+\s*$")


def published(name):
    """A list row's company name as shown and matched: without a bracketed aside at its end."""
    if not isinstance(name, str):
        return name
    return _ASIDE.sub("", name).strip() or name.strip()


def kind(name):
    """"llp" or "company" by the legal ending of a name, None when it has none."""
    words = tokens(published(name))
    if not words or words[-1] not in news.LEGAL_SUFFIXES:
        return None
    return "llp" if words[-1] == "llp" else "company"


def clash(one, other):
    """True when two legal endings show two kinds of firm (an LLP and a company)."""
    return None not in (one, other) and one != other


def row_form(name):
    """The form a list row (or an item) is matched by: the core of its published name, with
    "llp" kept for an LLP, so an LLP and a company of the same core name are two."""
    found = form(published(name))
    return found + ("llp",) if found and kind(name) == "llp" else found


# An abbreviation a quote states in brackets right after a company's name: "IL&FS Financial
# Services Ltd. (IFIN)", "Limited (IL&FS, rated ...)", "Limited (YPIPL; 'Crisil ...')". Only
# text up to a comma, a ";" or the bracket's end is read.
_ABBREVIATION = re.compile(r"\(\s*([^(),;]{2,30}?)\s*[,;)]")


def brackets(quote):
    """(the words before, the abbreviation) for each bracket in a quote."""
    for found in _ABBREVIATION.finditer(quote if isinstance(quote, str) else ""):
        before = tokens(quote[:found.start()])
        while before and before[-1] in news.LEGAL_SUFFIXES:
            before.pop()
        short = form(found.group(1))
        if short and len("".join(short)) >= 2 and not all(w in news.NOT_A_NAME for w in short):
            yield tuple(before), short


def forms(cores, also, quotes):
    """The name forms by company: cores is {key: core form}; also {key: more forms} (the
    Issuer's short names); quotes the texts whose bracketed abbreviations count. Shared ones
    are still in: see unshared."""
    found = {key: {name} for key, name in cores.items()}
    for key, more in also.items():
        found[key].update(more)
    for quote in quotes:
        for before, short in brackets(quote):
            for key, name in cores.items():
                base = name[:-1] if name[-1:] == ("llp",) else name  # brackets drop the ending
                if base and before[-len(base):] == base and short != name:
                    found[key].add(short)
    return found


def unshared(found, cores):
    """The forms with every abbreviation two companies would share dropped from each company
    whose core it is not (never guessed)."""
    owners = {}
    for key, names in found.items():
        for one in names:
            owners.setdefault(one, set()).add(key)
    for one, keys in owners.items():
        if len(keys) > 1:
            for key in keys:
                if cores[key] != one:
                    found[key].discard(one)
    return found


def spans(words, names):
    """([(start, end, company)] of the names in words, the longest form first, never
    overlapping (so a shorter name inside a longer one does not count), which words they
    take)."""
    flat = sorted(((one, key) for key, found in names.items() for one in found),
                  key=lambda pair: -len(pair[0]))
    taken, found = [False] * len(words), []
    for one, key in flat:
        size = len(one)
        for at in range(len(words) - size + 1):
            if tuple(words[at:at + size]) == one and not any(taken[at:at + size]):
                taken[at:at + size] = [True] * size
                found.append((at, at + size, key))
    return sorted(found, key=lambda span: span[0]), taken


def names_company(text, key, names):
    """True when the text names the company (key) by one of its forms."""
    return any(span[2] == key for span in spans(tokens(text), names)[0])


# --- pages ------------------------------------------------------------------------------------

_TRACKING = re.compile(r"utm_.*|fbclid|gclid|mc_cid|mc_eid", re.I)


def page_key(url):
    """A page address as compared (review of change 4): no scheme, the host in lower case
    without www., no trailing slash, no fragment, the query as a set without tracking
    parameters."""
    parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
    name = (parts.hostname or "").lower()
    name = name[4:] if name.startswith("www.") else name
    query = frozenset(pair for pair in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
                      if not _TRACKING.fullmatch(pair[0]))
    return name, parts.path.rstrip("/"), query


def own_pages(ratings):
    """The page keys of every page an Issuer's own Rating field was read on, and of its stated
    rationale_url."""
    pages = set()
    for fields in (ratings or {}).values():
        for field in (fields or {}).values() if isinstance(fields, dict) else ():
            if isinstance(field, dict) and field.get("status") in bundle.NEEDS_SOURCE:
                pages.add(page_key(field.get("source_url")))
                if isinstance(field.get("value"), str) and bundle.valid_url(field["value"]):
                    pages.add(page_key(field["value"]))
    return pages


def is_own(url, own):
    """True when url is a page of the Issuer's own Rating: the same host and path, with every
    query parameter of that page (more added, such as "?x=1", do not make it another page)."""
    name, path, query = page_key(url)
    return any(name == n and path == p and q <= query for n, p, q in own)
