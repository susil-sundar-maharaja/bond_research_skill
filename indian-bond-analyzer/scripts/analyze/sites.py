"""The websites every run must try, and how each one went.

The search record (analyze/searches.py) is kept by topic, so one general web search could close a
topic with a website never opened. This list closes that hole: run.py makes no report from a facts
file while a website on it is untried, and the report shows the Reader how each one went.

A website was tried when a fact is cited from it (on NSE and BSE, only a page whose address holds
the ISIN: the Issuer's filings there do not show the Rating the exchange gives this Bond), or when
the search record holds one of these:
- "<ISIN> on <website>": the Bond looked up in the website's own search;
- "site:<website> <ISIN or Issuer name>": a web search held to that website;
- a page of it that was read, with the Issuer's name or the ISIN in its address, or recorded under
  that agency's own topic (on NSDL, NSE and BSE only a page whose address holds the ISIN: the
  Issuer has other Bonds there; a front page never counts);
- its address or one of the searches above, with the result "unavailable": it did not open.
Unless a page was read or the website's own search found nothing, both ways are needed: a web search
held to it and a visit in the browser (NSDL has only its own search). Some search tools ignore
"site:", so a web search that finds nothing is not enough alone.
Every record needs "saw", the exact words the website or the search showed: a try with no proof of
what came back is no try. A page read must have shown the Issuer's name or the ISIN. One record is
a try of one website only.
CDSL is not on the list and is no source: its bond search is behind a CAPTCHA.
"""

import collections
import re
import urllib.parse

from analyze import agencies, facts, screen, searches

# by_isin: only a lookup of the ISIN itself counts. no_web_search: search engines cannot see its
# Bond pages, so only its own search counts. government: tried for a Government bond as well.
Site = collections.namedtuple("Site", "key name hosts by_isin no_web_search government")


def _outlet(key, host):
    return Site(key, dict(facts.CREDIBLE)[host][0], (host,), False, False, True)


SITES = (
    Site("nsdl", "NSDL India Bond Info", facts.REGISTRIES, True, True, True),
    Site("nse", "NSE", facts.EXCHANGES[:1], True, False, False),
    Site("bse", "BSE", facts.EXCHANGES[1:], True, False, False),
) + tuple(Site(key, agencies.display_name(key), agencies.domains(key), False, False, False)
          for key in agencies.all_keys()) + (
    _outlet("moneycontrol", "moneycontrol.com"),
    _outlet("business_standard", "business-standard.com"),
    _outlet("economic_times", "economictimes.indiatimes.com"),
)

# How a website went, best first, with the words the report shows.
HOW = {"cited": "A page was read and is cited in this report", "read": "A page was read",
       "nothing_found": "Searched, nothing found", "unavailable": "Could not be opened, by web search or in a browser",
       "partly": "A page was read, but the Bond was not looked up there by its ISIN",
       "one_way": "Tried one way only (web search or a visit), not the other",
       "untried": "Not tried"}
LEFT = ("partly", "one_way", "untried")  # still to try
_ORDER = tuple(HOW)

_ENDINGS = ("limited", "ltd", "private", "pvt")


def record(site, isin, issuer, own=None):
    """The search words to use and to record for a site: a record that counts. own picks the way:
    True its own search in a browser, False a web search held to it, None the usual one first."""
    own = site.by_isin if own is None else own
    words = " ".join((issuer or "").split())
    usable = _names_issuer(words, issuer) and len(words) < 200 and not screen.advice_matches(
        words) and not re.search(r"site:|\son\s+\S+$", words, re.I)
    words = isin if site.by_isin or not usable else words
    return ("{1} on {0}" if own else "site:{} {}").format(site.hosts[0], words)


def _on(site, named):
    return facts.on_sites(named, site.hosts)


def _names_issuer(text, issuer):
    """True when text holds the Issuer's name, however it is spaced ("BN Agritech"); the legal
    ending may be left out, unless only one word would be left ("REC Limited")."""
    whole = re.findall(r"[^\W_]+", (issuer or "").lower())
    start = [one for one in whole if one not in _ENDINGS]
    if not start:
        return False
    if len(start) == 1:
        start = whole
    return re.search(r"(?<![^\W_]){}(?![^\W_])".format(
        r"[\W_]*".join(map(re.escape, "".join(start)))), text.lower()) is not None


def _holds_isin(text, isin):
    return re.search(r"(?<![^\W_]){}(?![^\W_])".format(re.escape(isin)), text, re.I) is not None


def _tried(site, one, isin, issuer):
    """(result, whether it was a visit and not a web search) of a recorded search when it was a
    try of this site with its proof, else None."""
    saw = one.get("saw")
    if one["topic"] == "group_ratings":  # a group company's Ratings (group_lists.TOPIC)
        return None
    if not saw or (one["result"] == "read" and saw != searches.SCRIPT_SAW["read"] and not (
            _holds_isin(saw, isin) or _names_issuer(saw, issuer))):
        return None
    looked_at, result = one["looked_at"].strip(), one["result"]
    if searches.is_page(looked_at):
        if not facts.on_sites(looked_at, site.hosts):
            return None
        if result == "unavailable" or _holds_isin(looked_at, isin):
            return result, True
        address = urllib.parse.urlsplit(looked_at)
        about = address.path.strip("/") and (one["topic"] == site.key or _names_issuer(
            address.path + "?" + address.query, issuer))
        return (result, True) if result == "read" and about and not site.by_isin else None
    web, own, words = searches.split(looked_at)
    if len(web + own) != 1 or not _on(site, (web + own)[0]) or (web and site.no_web_search):
        return None
    about = _holds_isin(words, isin) or (not site.by_isin and _names_issuer(words, issuer))
    return (result, bool(own)) if about else None


def status(items, cited, isin, issuer, government):
    """[(site, how)] for each website this Bond needs, in list order; how is a key of HOW. items
    is the search record, cited the addresses the facts were read on, issuer the Issuer name or
    None."""
    found = []
    for site in SITES:
        if government and not site.government:
            continue
        tries = {_tried(site, one, isin, issuer) for one in items} - {None}
        hows = {result for result, _ in tries}
        if tries and not (site.no_web_search or "read" in hows or ("nothing_found", True) in tries
                          or len({own for _, own in tries}) == 2):
            hows = {"one_way"}
        pages = [url for url in cited if facts.on_sites(url, site.hosts)]
        if pages:
            # NSDL has one address for every Bond, so a fact cited from it is a lookup.
            looked_up = not site.by_isin or site.no_web_search or hows & {"read"} or any(
                _holds_isin(url, isin) for url in pages)
            hows.add("cited" if looked_up else "partly")
        found.append((site, next((how for how in _ORDER if how in hows), "untried")))
    return found


def named(found, *hows):
    """The names of the websites that went one of these ways."""
    return [site.name for site, how in found if how in hows]


def the_ask(found, isin, issuer, items=()):
    """What the agent still has to do, naming each untried website and the record that counts, or
    None."""
    left = []
    for site, how in found:
        if how in LEFT:
            failed = {one[1] for one in (_tried(site, item, isin, issuer) for item in items)
                      if one and one[0] != "read"}
            own = not failed.pop() if failed else None  # ask for the way that was not tried
            left.append('{} ("{}")'.format(site.name, record(site, isin, issuer, own)))
    if not left:
        return None
    return (
        "These websites were not tried, or not searched for this Bond: {}. Try every one, then use what it holds, or record the "
        'search in the facts file under "searches" with looked_at exactly as shown in brackets, '
        "its result, and in \"saw\" the exact words that came back: the first result, the website's "
        "own \"no results\" line, or the error (for a page you read, words with the Issuer's full name or the ISIN; if a line has only a short name, quote "
        "another line, such as the page's title). One record per website. \"on\" means the website's own search, in your browser; \"site:\" means a "
        "web search held to that website. If a web search finds nothing, or one way does "
        "not open, record that and try the other way too. A general web search does not count for any website. Record only "
        "what you really did.").format("; ".join(left))
