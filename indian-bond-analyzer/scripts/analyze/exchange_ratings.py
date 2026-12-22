"""Exchange-shown Ratings: the Rating NSE or BSE, or NSDL's bond page, shows
for this ISIN.

An agency's press release may be older than the Bond, or not name its ISIN, while these sites
already show the Rating. That is evidence, but second-hand: the page is not the agency's and may
not date the Rating. So it is kept apart from the agencies' own Ratings (analyze/ratings.py),
shown as that site's with its quotes, and never scored, compared or counted for Data coverage.

The facts file gives "exchange_ratings": a list of {agency, rating, source_url, fetched_at, quote,
isin_quote}. quote holds the agency's name (and no other agency's) close to the whole Rating, as the
page shows them; isin_quote holds this ISIN, from the same page. A PDF there is the Issuer's own
filing, and the report says so (is_filing). The bundle keeps each row with status agent_found.
"""

import re
import unicodedata
import urllib.parse

import bundle
from analyze import agencies, facts, part, resolve

KEY = "exchange_ratings"
TITLE = "Rating shown by an exchange or depository"
HOSTS = facts.EXCHANGES + facts.REGISTRIES
ROW_KEYS = ("agency", "rating", "source_url", "fetched_at", "quote", "isin_quote")
MAX_RATING = 60
MAX_GAP = 60  # characters between the agency's name and the Rating in the quote
_LONG = r"(?:AAA|AA|A|BBB|BB|B|C|D)(?![A-Za-z0-9])"
_SYMBOL = re.compile(r"(?<![A-Za-z0-9])" + _LONG)
_SHORT_TERM = re.compile(r"(?<![A-Za-z0-9])A[1-4](?![A-Za-z0-9])")
# How a page names each agency, accents dropped (_plain). CARE and IND are also common words, so
# they count only in capitals, and IND only right before a Rating symbol.
_NAMES = {key: re.compile(r"(?<![\w\-])(?:{})(?![\w\-])".format(words)) for key, words in {
    "acuite": r"(?i:acuite)", "infomerics": r"(?i:infomerics)|IVR", "crisil": r"(?i:crisil)",
    "icra": r"(?i:icra)", "care": r"CARE|(?i:care ratings?|care ?edge)",
    "indiaratings": r"(?i:india ratings?|ind-ra)|IND(?=\s+" + _LONG + ")"}.items()}


def _plain(text):
    """The text with accents dropped, so Acuité is Acuite."""
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def _spans(text, words):
    """Where text holds words whole ("A" is not in "AA" or "A+"). A lone "A" that starts a
    sentence is the article, not a Rating."""
    found = re.finditer(r"(?<![\w+\-]){}(?![\w+\-])".format(re.escape(words)), text)
    return [one.span() for one in found
            if words != "A" or not re.search(r"(?:^|[.!?])\s*$", text[:one.start()])]


def _gap(one, other):
    """The characters between two spans; 0 when they touch or overlap."""
    return max(one[0] - other[1], other[0] - one[1], 0)


def _accepted(url):
    """True for an exchange's page, not its blog, forum and community pages (facts.credible), and
    for a depository's bond page."""
    return facts.registry_name(url) is not None or (
        facts.on_sites(url, facts.EXCHANGES) and facts.credible(url) is not None)


def _fault(row, isin):
    """(key, reason) of the first fault in what the row says, or None."""
    if row["agency"] not in agencies.all_keys():
        return "agency", "must be one of {}".format(", ".join(agencies.all_keys()))
    rating = row["rating"]
    if isinstance(rating, str) and _SHORT_TERM.search(rating):
        return "rating", ("holds a short-term Rating (A1 to A4), which is not the Rating of a "
                          "Bond: give only the long-term Rating")
    if not (isinstance(rating, str) and _SYMBOL.search(rating) and len(rating) <= MAX_RATING):
        return "rating", ("must be the Rating as the page shows it, at most {} characters, for "
                          "example A/Stable".format(MAX_RATING))
    quote = _plain(row["quote"])
    ratings = _spans(quote, _plain(rating.strip()))
    if not ratings:
        return "quote", "must hold the whole rating {!r} as the page shows it".format(rating)
    names = [one.span() for one in _NAMES[row["agency"]].finditer(quote)]
    if not names:
        return "agency", "must be named in the quote, as the page shows it"
    if any(other.search(quote) for key, other in _NAMES.items() if key != row["agency"]):
        return "quote", "must name only this agency: give a shorter piece of the page"
    if min(_gap(name, one) for name in names for one in ratings) > MAX_GAP:
        return "quote", "must hold the agency's name close to the rating (at most {} characters " \
            "between them)".format(MAX_GAP)
    if not _spans(row["isin_quote"].upper(), isin):
        return "isin_quote", "must hold the ISIN {}: words of the same page".format(isin)
    return None


def check(given, isin, run_day):
    """The rows of the facts file's exchange_ratings, checked. Raise facts.FactsError."""
    rows = (given or {}).get(KEY, [])
    if not isinstance(rows, list):
        raise facts.FactsError("The facts file {} must be a list of rows.".format(KEY))
    seen = set()

    def check_row(at_row):
        at, row = at_row
        where = "The facts file {}[{}]".format(KEY, at)
        if not isinstance(row, dict):
            raise facts.FactsError("{} must be an object.".format(where))
        for name in sorted(set(row) ^ set(ROW_KEYS)):
            raise facts.FactsError("{}: {} {}. Give exactly {}.".format(
                where, name, "is not allowed" if name in row else "is missing",
                ", ".join(ROW_KEYS)))
        rule = {"agent_found": facts.site(where, HOSTS, accepts=_accepted)}
        for name in ("quote", "isin_quote"):
            facts.check_source(name, "{}.{}".format(where, name), "agent_found",
                               row["source_url"], row["fetched_at"], rule, run_day,
                               quote=row[name], values=(row["rating"],))
        fault = _fault(row, isin)
        if fault:
            raise facts.FactsError("{}: {} {}.".format(where, *fault))
        key = (row["agency"], row["source_url"])
        if key in seen:
            raise facts.FactsError("{}: the same agency and page are given twice.".format(where))
        seen.add(key)
        return dict(row, status="agent_found")

    return facts.each(enumerate(rows), check_row)


def _the_ask(isin):
    return (
        "No agency Rating is stated. Open the NSE or BSE page of {isin} itself, and its Credit Rating "
        "Details on NSDL India Bond Info (search by ISIN): they often show the "
        'credit rating and the agency. If it does, pass it under "{key}": a list of {{agency '
        "({agencies}), rating (as shown, for example A/Stable), source_url (on nseindia.com, "
        "bseindia.com or indiabondinfo.nsdl.com), fetched_at, quote (the words that hold this agency's name, no other "
        "agency's, and the whole rating), isin_quote (words of the same page that hold the ISIN)}}. It is shown as that "
        "site's, not scored; still look for the agency's own page.").format(
            isin=isin, key=KEY, agencies=", ".join(agencies.all_keys()))


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    rows = check(context.found, context.isin, context.run_day)
    rated = any((one.get("rating") or {}).get("status") in bundle.HAS_VALUE
                for one in context.sections["ratings"].values())
    ask = not rows and not rated and not resolve.is_government(context.fields)
    return {KEY: rows}, [_the_ask(context.isin)] if ask else [], []


def site_name(url):
    """NSE, BSE or NSDL, for the page the row was read on."""
    return facts.registry_name(url) or facts.credible(url)[1][0]


def is_filing(url):
    """True for a PDF on the exchange's site: a paper the Issuer filed, not the exchange's page."""
    return facts.registry_name(url) is None and urllib.parse.urlsplit(url).path.lower().endswith(".pdf")


def parts(rows):
    """The rows as one backing part: their pages are sources used, never a gap or a fact."""
    sources = tuple((row["source_url"], row["fetched_at"]) for row in rows)
    return [part.Part(KEY, TITLE, "stated", part.unique(sources), "backing")] if rows else []


def validate(rows, isin):
    """Check the bundle's "exchange_ratings". Raise bundle.ContractError."""
    if not isinstance(rows, list):
        raise bundle.ContractError("Bundle: {} must be a list".format(KEY))
    for at, row in enumerate(rows):
        where = "Bundle: {}[{}]".format(KEY, at)
        if not (isinstance(row, dict) and set(row) == set(ROW_KEYS) | {"status"}
                and row["status"] == "agent_found"):
            raise bundle.ContractError("{} must have exactly {} and status agent_found".format(
                where, ", ".join(ROW_KEYS)))
        for name in ("quote", "isin_quote"):
            bundle.validate_source("{} {}".format(where, name), "agent_found", row["source_url"],
                                   row["fetched_at"], row[name])
        if not _accepted(row["source_url"]):
            raise bundle.ContractError("{}.source_url must be a page of {}".format(
                where, ", ".join(HOSTS)))
        fault = _fault(row, isin)
        if fault:
            raise bundle.ContractError("{}: {} {}".format(where, *fault))
