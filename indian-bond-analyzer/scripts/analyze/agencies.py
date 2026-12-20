"""The rating agencies: everything the analysis knows about each one, in one place.

An agency is read one of two ways. A "script" agency (Acuite, Infomerics) is read by script from
a press release page the agent found; the agent only passes the page address, and may cite
only the exact hosts in cite_hosts when it read that the agency has no Rating. An "agent" agency
is read by the agent from public pages found by normal web search (ADR 0001), checked against
the agency's domains.

fetch/sources.py lists the hosts a script may fetch. It must not import this module (fetching
stays apart from analysis), so tests/test_agencies.py checks that the two agree.
"""

import collections
import urllib.parse

_Agency = collections.namedtuple("_Agency", "key display note script domains cite_hosts")

# The order is the order agencies appear in a bundle: script agencies first, then agent ones.
_AGENCIES = (
    _Agency("acuite", "Acuité", "Acuite", True,
            ("acuite.in",), ("connect.acuite.in",)),
    _Agency("infomerics", "Infomerics", "Infomerics", True,
            # infomerics.com PDF links redirect to Infomerics' own storage account.
            ("infomerics.com", "infomericstorage.blob.core.windows.net"),
            ("infomerics.com", "www.infomerics.com")),
    _Agency("crisil", "CRISIL", "CRISIL", False, ("crisilratings.com", "crisil.com"), ()),
    _Agency("icra", "ICRA", "ICRA", False, ("icra.in",), ()),
    _Agency("care", "CARE Ratings", "CARE Ratings", False,
            ("careratings.com", "careedge.in"), ()),
    _Agency("indiaratings", "India Ratings", "India Ratings", False,
            ("indiaratings.co.in",), ()),
)
_BY_KEY = {agency.key: agency for agency in _AGENCIES}


def all_keys():
    """Every agency key: the script agencies, then the agent ones."""
    return tuple(agency.key for agency in _AGENCIES)


def script_keys():
    """The agencies read by script from a press release page."""
    return tuple(agency.key for agency in _AGENCIES if agency.script)


def agent_keys():
    """The agencies read by the agent."""
    return tuple(agency.key for agency in _AGENCIES if not agency.script)


def display_name(key):
    """The name the Reader sees, for example Acuité. An unknown key is shown as it is."""
    agency = _BY_KEY.get(key)
    return agency.display if agency else key


def note_name(key):
    """The name as written in notes for the agent, for example Acuite."""
    return _BY_KEY[key].note


def domains(key):
    """The domains (and their subdomains) a page of the agency may be on."""
    return _BY_KEY[key].domains


def cite_hosts(key):
    """The exact hosts the agent may cite for not_found. Empty for an agent agency."""
    return _BY_KEY[key].cite_hosts


def on_domains(url, allowed):
    """True when url is an http(s) page on one of the allowed domains or their subdomains: the
    one site rule every Agent-found fact is checked by (analyze/facts.py on_sites, which also
    holds the named host sets built on these domains)."""
    parts = urllib.parse.urlsplit(url)
    # "@" and "\\" can make a browser open a different host from the one read here.
    if "@" in parts.netloc or "\\" in url or parts.scheme not in ("http", "https"):
        return False
    host = parts.hostname or ""
    return any(host == domain or host.endswith("." + domain) for domain in allowed)

