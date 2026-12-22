"""Checking the facts file the agent gives (ADR 0001: the agent finds, the scripts check).

The rules every Agent-found fact meets live here, once:
- where it may be read: the named host sets (AGENCIES, EXCHANGES, REGULATORS, DEPOSITORIES,
  REGISTRIES, NEWS_OUTLETS, DOCUMENTS, and CREDIBLE, the one Credible outlet list), matched by
  exact host or subdomain (on_sites, site); each check names the sets it accepts;
- check_field: one field (the bundle contract, the allowed statuses, a not_checked field with
  nothing in it, a source on an accepted site, a value that makes sense, the text screen of
  analyze/screen.py, and a fetched_at no later than the run day); check_source: the same for
  the page of an item that has no value of its own (an offer document, a News item);
- credible: the one Credible outlet rule (CREDIBLE by host or subdomain, never a blog, forum
  or community page), which News and Default history use;
- check_rows: a Group of rows with its _status marker (Default history, Trust signals).
The Rating fact checks (ratings.check_ratings, ratings.check_rating_history) put the shapes of
the facts file's "rating_pages", "ratings" and "rating_history" on top of it, in
analyze/ratings.py. Error messages are told to the agent, so they say where the fault is.
"""

import collections
import urllib.parse

from analyze import agencies, screen

import bundle
import clock


class FactsError(Exception):
    """One or more faults in the facts file; problems holds each one's message."""

    def __init__(self, *problems):
        super().__init__(*problems)
        self.problems = problems

    def __str__(self):
        if len(self.problems) == 1:
            return str(self.problems[0])
        return "\n".join(
            ["{} problems in the facts file. Fix all of them, then run again.".format(
                len(self.problems))]
            + ["{}. {}".format(at, one) for at, one in enumerate(self.problems, 1)])


class Problems:
    """The faults found so far, so the agent hears of all of them at once. broken names what the
    faults are in (a Bond fact or a section's first key): a check that needs it is left out, not
    reported as a second problem. assumed holds what a faulty Bond fact said, only to judge
    other facts by: nothing from it reaches a bundle or a report."""

    def __init__(self):
        self.found, self.broken, self.assumed = [], set(), {}

    def attempt(self, check, *args):
        """check(*args), or None when it raised FactsError (its problems are kept)."""
        try:
            return check(*args)
        except FactsError as error:
            self.found.extend(error.problems)

    def finish(self):
        """Raise every kept fault as one FactsError."""
        if self.found:
            raise FactsError(*self.found)


def each(items, check):
    """[check(item) for item in items], trying every item and raising all their faults."""
    problems = Problems()
    made = [problems.attempt(check, item) for item in items]
    problems.finish()
    return made


_STATUSES = ("agent_found", "not_found", "not_checked")


# --- where an Agent-found fact may be read: the named host sets ------------------------------
# A host set is a tuple of domains. A page is on a set when its host is one of them or a
# subdomain of one (on_sites, the one site rule); each check names the sets it accepts.
AGENCIES = tuple(host for key in agencies.all_keys() for host in agencies.domains(key))
# The Credible outlets other than the rating agencies (GLOSSARY.md), each domain with the names
# a News item may give it as (the first is shown), in News' order of preference.
_OUTLETS = {
    "economictimes.indiatimes.com": ("Economic Times", "The Economic Times"),
    "business-standard.com": ("Business Standard",),
    "livemint.com": ("Mint", "Livemint"),
    "thehindubusinessline.com": ("BusinessLine", "Business Line", "The Hindu BusinessLine"),
    "financialexpress.com": ("Financial Express", "The Financial Express"),
    "reuters.com": ("Reuters",),
    "thehindu.com": ("The Hindu",),
    "moneycontrol.com": ("Moneycontrol",),
}
_EXCHANGES = {"nseindia.com": ("NSE", "National Stock Exchange"),  # nsearchives. is a subdomain
              "bseindia.com": ("BSE", "Bombay Stock Exchange")}
_REGULATORS = {"sebi.gov.in": ("SEBI",), "rbi.org.in": ("RBI", "Reserve Bank of India")}
NEWS_OUTLETS = tuple(_OUTLETS)      # the named news outlets on the project's list
EXCHANGES = tuple(_EXCHANGES)       # NSE, BSE
REGULATORS = tuple(_REGULATORS)     # SEBI, RBI
SEBI = REGULATORS[:1]
# CDSL is no source: its bond search is behind a CAPTCHA (user decision, 2026-12-21).
DEPOSITORIES = ("nsdl.com", "nsdl.co.in")
# NSDL's bond site: a recorded default, the Rating shown for the ISIN and the object of the issue
# may be read there.
_REGISTRIES = {"indiabondinfo.nsdl.com": "NSDL"}
REGISTRIES = tuple(_REGISTRIES)
# Where a figure or an offer document may be read: the agencies, the exchanges and SEBI.
DOCUMENTS = AGENCIES + EXCHANGES + SEBI
# The one Credible outlet list (GLOSSARY.md), as (domain, names), in News' order of preference.
CREDIBLE = (tuple(_OUTLETS.items()) + tuple(_EXCHANGES.items()) + tuple(_REGULATORS.items())
            + tuple((domain, (agencies.display_name(key), agencies.note_name(key)))
                    for key in agencies.all_keys() for domain in agencies.domains(key)))

# How a refusal names the accepted sites: {where}, {hosts} (joined), {first} (the first host) and
# {url} are filled in.
SAYS = "{where}: source_url must be a page of one of {hosts}, got {url!r}."


# NSE sends visitors of nseindia.com on to nseindia.in (seen 2026-12-21): the same website.
_ALSO = {"nseindia.com": "nseindia.in"}


def registry_name(url):
    """NSDL for a page of its bond site, else None."""
    return next((name for host, name in _REGISTRIES.items() if on_sites(url, (host,))), None)


def on_sites(url, hosts, exact=False):
    """True when url is an http(s) page on one of hosts or, unless exact, a subdomain of one."""
    hosts = tuple(hosts) + tuple(_ALSO[host] for host in hosts if host in _ALSO)
    return agencies.on_domains(url, hosts) and (
        not exact or urllib.parse.urlsplit(url).hostname in hosts)


# A host label that marks a page nobody edits like news, even under a credible domain.
_NOT_NEWS_LABELS = ("blog", "blogs", "forum", "forums", "community", "discuss", "discussion",
                    "groups", "social", "answers")
# A page path that is a forum, message board or blog, even on a credible host.
# Checked on the first two segments of the path, as it opens (see _path_segments).
_NOT_NEWS_PATHS = ("mcforum", "messageboard", "blog", "community", "forum", "discuss")
_MAX_DECODES = 5


def _path_segments(path):
    """The segments of a path as a server opens it: percent-decoded until stable, ;parameters
    cut, empty and . segments gone, .. resolved, lower case."""
    for _ in range(_MAX_DECODES):
        decoded = urllib.parse.unquote(path)
        if decoded == path:
            break
        path = decoded
    segments = []
    for segment in path.split("/"):
        segment = segment.split(";")[0].lower()
        if segment == "..":
            if segments:
                segments.pop()
        elif segment not in ("", "."):
            segments.append(segment)
    return segments


def credible(url):
    """The one Credible outlet rule: (position in CREDIBLE, names) of the credible host the page
    is on, else None. The host is matched exactly or as a subdomain; a blog, forum or community
    page of it (by a host label or the first two path segments, as the server opens them) is
    never credible. The position is News' order of preference."""
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # an invalid port raises ValueError
    except ValueError:
        return None
    if any(segment.startswith(_NOT_NEWS_PATHS) for segment in _path_segments(parts.path)[:2]):
        return None
    for at, (domain, names) in enumerate(CREDIBLE):
        if on_sites(url, (domain,)):
            if any(label in _NOT_NEWS_LABELS for label in parts.hostname.split(".")):
                return None
            return at, names
    return None


def on_news_outlet(url):
    """True when url is a credible page (credible) of one of NEWS_OUTLETS."""
    found = credible(url)
    return found is not None and CREDIBLE[found[0]][0] in NEWS_OUTLETS


def site(where, hosts, says=SAYS, exact=False, accepts=None):
    """A rule for check_field's sources: (accepts, message) for pages on hosts (on_sites), or
    for the pages the accepts predicate takes when one is given (hosts then only name the sites
    in the message)."""
    if accepts is None:
        def accepts(url):
            return on_sites(url, hosts, exact)

    def message(url):
        return says.format(where=where, hosts=", ".join(hosts), first=hosts[0], url=url)

    return accepts, message


# --- checking what the agent gives --------------------------------------------------------------

def _not_after_run_day(where, fetched_at, run_day):
    """Refuse a fetch date after the run day (clock.last_fetch_day: for an evidence day, the day
    it was checked on): the page was read on or before it."""
    if fetched_at is not None and str(fetched_at)[:10] > clock.last_fetch_day(run_day):
        raise FactsError("{}.fetched_at {} is after today. Give the date you fetched the "
                         "page.".format(where, fetched_at))


def _check_page(where, status, source_url, fetched_at, sources, run_day, refuse=None,
                value=None, texts=()):
    """The checks after the contract, for a field or an item: the status, a not_checked one
    with no source, the page on an accepted site, then for agent_found the value and the text
    screen, and last the fetch date."""
    if refuse is not None:
        message = refuse(status)
        if message:
            raise FactsError(message)
    if status not in _STATUSES:
        raise FactsError("{}: status must be one of {}, got {!r}.".format(
            where, ", ".join(_STATUSES), status))
    if status == "not_checked" and (source_url is not None or fetched_at is not None):
        raise FactsError("{}: a not_checked field has no source_url or fetched_at; "
                         "both must be null.".format(where))
    if status in sources:
        accepts, message = sources[status]
        if not accepts(source_url):
            raise FactsError(message(source_url))
    if status == "agent_found":
        if value is not None:
            message = value()
            if message:
                raise FactsError(message)
        for label, text in texts:
            message = screen.screen_message(where, label, text)
            if message:
                raise FactsError(message)
    _not_after_run_day(where, fetched_at, run_day)


def check_field(name, field, where, sources, run_day, contract_where=None, refuse=None,
                value=None):
    """Check one field the agent gave. Raise FactsError naming where the fault is.

    where: the place in the facts file, at the start of each message (the contract message
      starts with contract_where instead, when that is given).
    sources: {status: (accepts, message)} for the statuses that need a source page, usually
      site(where, hosts): accepts(url) says whether the page is on an accepted site, and
      message(url) is the refusal.
    run_day: the run day; a fetched_at after it (clock.last_day) is refused.
    refuse: optional, called with the status after the contract check; it returns a message to
      refuse that status, or None.
    value: optional, called with the value of an agent_found field; it returns a message to
      refuse the value, or None.
    """
    try:
        bundle.validate_field(name, field)
    except bundle.ContractError as error:
        raise FactsError("{} is not valid. {}".format(contract_where or where, error))
    content = field["value"]
    texts = [("value", item) for item in (content if isinstance(content, list) else [content])]
    _check_page(where, field["status"], field["source_url"], field["fetched_at"], sources,
                run_day, refuse, None if value is None else lambda: value(content),
                texts + [("quote", field.get("quote"))])


def check_source(name, where, status, source_url, fetched_at, sources, run_day,
                 quote=bundle.NO_QUOTE, values=()):
    """Check the page an item was read on, from the item's own keys (it has no value of its
    own): the contract of a field named name for the source and the quote (when the item has
    one), then as check_field. values are the item's texts screened as a value. Raise
    FactsError."""
    try:
        bundle.validate_source(name, status, source_url, fetched_at, quote)
    except bundle.ContractError as error:
        raise FactsError("{} is not valid. {}".format(where, error))
    texts = [("value", text) for text in values]
    if quote is not bundle.NO_QUOTE:
        texts.append(("quote", quote))
    _check_page(where, status, source_url, fetched_at, sources, run_day, texts=texts)


def _only_agent_found(where):
    def refuse(status):
        if status != "agent_found":
            return "{}: status must be agent_found, got {!r}.".format(where, status)
    return refuse


def _only_none_found(where):
    def refuse(status):
        if status not in ("not_found", "not_checked"):
            return "{}: status must be not_found or not_checked, got {!r}.".format(where, status)
    return refuse


# The shape of a group of rows the agent gives with its _status marker (check_rows):
# rows_key, marker_key: the facts file keys of the rows and of the marker;
# names: the fields every row gives; order: the order they are checked in (names when None);
# hosts: the sites a row field or a not_found marker may be on, as named in a refusal (says);
# accepts: optional, the rule for those sites (on_sites(url, hosts) when None);
# row_hosts: optional, row_hosts(row, name) gives the hosts of one row field instead.
Group = collections.namedtuple(
    "Group", "rows_key marker_key names hosts says order accepts row_hosts",
    defaults=(SAYS, None, None, None))


def on_group_sites(url, group):
    """True when url is on the sites of group (its accepts rule, else its hosts)."""
    return group.accepts(url) if group.accepts is not None else on_sites(url, group.hosts)


def check_rows(where, raw, group, run_day, value):
    """Check a Group of rows the agent gives with its marker (defaults.events and
    defaults.history_status, trust_signals.unaccepted and unaccepted_status, ...). Return
    (rows, marker or None).

    Each row of raw[group.rows_key] gives exactly the fields group.names, each agent_found on
    the group's sites. The marker raw[group.marker_key] says none was found (not_found, on the
    group's sites) or the source could not be read (not_checked); it contradicts any rows.
    value(name, where) is the value callback of check_field for a row field. where is the place
    of raw, for example "The facts file defaults".
    """
    rows_key, marker_key, names = group.rows_key, group.marker_key, group.names
    rows = raw.get(rows_key, [])
    if not isinstance(rows, list):
        raise FactsError('{}.{} must be a list of rows (give "{}" instead of an empty '
                         'list).'.format(where, rows_key, marker_key))
    def check_row(at_row):
        at, row = at_row
        place = "{}.{}[{}]".format(where, rows_key, at)
        if not isinstance(row, dict):
            raise FactsError("{} must be an object: field name to field.".format(place))
        for name in row:
            if name not in names:
                raise FactsError("{}.{} is not a field the agent may give. Allowed: {}."
                                 .format(place, name, ", ".join(names)))
        lacking = [name for name in names if name not in row]
        if lacking:
            raise FactsError("{} must give {}; missing: {}.".format(
                place, ", ".join(names), ", ".join(lacking)))
        for name in group.order or names:
            here = "{}.{}".format(place, name)
            if group.row_hosts is not None:
                rule = site(here, group.row_hosts(row, name), group.says)
            else:
                rule = site(here, group.hosts, group.says, accepts=group.accepts)
            check_field(name, row[name], here, {"agent_found": rule}, run_day,
                        refuse=_only_agent_found(here), value=value(name, here))
    def check_marker():
        here = "{}.{}".format(where, marker_key)
        if rows:
            raise FactsError("{} contradicts {}: you listed rows there, so something was "
                             "found. Remove {}.".format(here, rows_key, marker_key))
        check_field(marker_key, marker, here,
                    {"not_found": site(here, group.hosts, group.says, accepts=group.accepts)},
                    run_day, refuse=_only_none_found(here))

    problems = Problems()
    problems.attempt(each, enumerate(rows), check_row)
    marker = raw.get(marker_key)
    if marker is not None:
        problems.attempt(check_marker)
    problems.finish()
    return rows, marker
