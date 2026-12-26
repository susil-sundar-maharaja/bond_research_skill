"""The search record: what the agent looked for, topic by topic, and how each search ended.

A gap in the report has one of three reasons, and only this record tells them apart: no search is
recorded, the source could not be read, or the search was made and gave no usable fact (reason).
missing names the topics that have a gap and no search at all; run.py makes no report from a
facts file while there is one.

The facts file gives "searches": a list of {topic, looked_at (the search words, or the address of
the page opened), searched_at (YYYY-MM-DD), result}. A press release address in rating_pages is
the script's own read, so it is added here by the step. The record is the agent's word: it is shown
to the Reader in full, so it can be checked.
"""

import re
import urllib.parse

import bundle
import clock
from analyze import agencies, facts, resolve, screen

KEY = "searches"
ITEM_KEYS = ("topic", "looked_at", "searched_at", "result")
SAW = "saw"  # the exact words the page or the search showed: without it no website counts as tried
# How a search ended, with the words the report shows.
RESULTS = {"read": "a page was read", "nothing_found": "nothing found",
           "unavailable": "the source could not be read"}
MAX_LOOKED_AT = 300
MIN_SAW = 3
# What the record of the script's own reads says; the agent may not write it.
SCRIPT_SAW = {"read": "The script opened this page itself.",
              "unavailable": "The script could not read this page."}
_FILLER = re.compile(r"(?:example|synthetic|placeholder|sample)\s*:|(?:todo|tbd|lorem|n/a|na)(?:\W+(?:todo|tbd|lorem|n/a|na))*\W*$"
                     r"|lorem ipsum", re.I)
_NO_RESULT = re.compile(r"(?<![\w.,])(?:no|0|zero) (?:\w+ )?(?:results?|match(?:es)?|records?)\b|did not match"
                        r"|nothing found", re.I)

# topic: (the Reader name, the key of its section's parts, the names of its parts or None for all)
TOPICS = {"bond_facts": ("Bond facts", "fields", None)}
TOPICS.update({key: (agencies.display_name(key), "ratings", (key,))
               for key in agencies.all_keys()})
TOPICS.update({
    "stated_warnings": ("Warnings stated by the agencies", "stated_warnings", None),
    "default_history": ("Default history", "defaults", ("history",)),
    "payment_status": ("Payment-status disclosures", "defaults", ("payment_status",)),
    "issuer_filings": ("Exchange and regulator filings", "issuer_filings", None),
    "group_entities": ("Group companies", "group_entities", None),
    # One search of all six agencies for each group company's Ratings (ticket 22,
    # analyze/group_lists.py); a gate of its own, never a gap of a part.
    "group_ratings": ("Ratings of group companies", "group_entities", ("group_ratings",)),
    # Other Bonds of the Issuer and their payments (ticket 22 Part B, analyze/earlier_bonds.py).
    "earlier_bonds": ("Earlier Bonds", "earlier_bonds", None),
    "financials": ("Financials", "financials", None),
    "issue_purpose": ("Stated purpose", "issue_purpose", None),
    "news": ("News", "news", None)})
GOVERNMENT_TOPICS = ("bond_facts", "news")

# These are found in the Issuer's filings: they are looked for on the exchanges and nowhere else.
FILING_TOPICS = ("payment_status", "issuer_filings", "issue_purpose")

_ON_SITE = re.compile(r"(?<!\S)site:(\S+)", re.IGNORECASE)
_LOOKED_UP = re.compile(r"\son\s+(\S+)\s*$", re.IGNORECASE)

NO_SEARCH = "Not checked (no search recorded)"
UNPROVED = "Not checked (a search is noted, but not what it showed)"
UNAVAILABLE = "Not checked (source unavailable)"
NOT_SETTLED = "Not checked (searched, no usable fact found)"


def label(topic):
    return TOPICS[topic][0]


def reason(items, topic):
    """Why a gap of this topic is a gap: one of the four sentences above."""
    items = [one for one in items if one["topic"] == topic]
    if not items:
        return NO_SEARCH
    results = {one["result"] for one in items if one.get(SAW)}
    if not results:
        return UNPROVED
    return UNAVAILABLE if results == {"unavailable"} else NOT_SETTLED


def is_page(looked_at):
    return re.match(r"https?://\S+$", looked_at.strip(), re.IGNORECASE) is not None


def split(looked_at):
    """(websites of a web search held to them, websites visited, the words looked for): the
    "site:<website> words" and "words on <website>" of a record, each website as an address."""
    def address(named):
        return named if re.match(r"https?://", named, re.IGNORECASE) else "https://" + named
    return ([address(one) for one in _ON_SITE.findall(looked_at)],
            [address(one) for one in _LOOKED_UP.findall(looked_at)],
            _LOOKED_UP.sub(" ", _ON_SITE.sub(" ", looked_at)))


def settled(items, topic):
    """True when the topic was really looked for: a search with the words that came back (saw).
    One that could not be read needs a second, different look. A filing topic needs a page read
    on an exchange, or a look on both exchanges."""
    proved = [one for one in items if one["topic"] == topic and one.get(SAW)]
    if topic in FILING_TOPICS:
        seen = set()
        for one in proved:
            text = one["looked_at"].strip()
            web, visited, _ = split(text)
            for host in facts.EXCHANGES:
                if any(facts.on_sites(url, (host,))
                       for url in ([text] if is_page(text) else web + visited)):
                    if one["result"] == "read":
                        return True
                    seen.add(host)
        return len(seen) == len(facts.EXCHANGES)
    return any(one["result"] != "unavailable" for one in proved) or len(
        {one["looked_at"].strip().lower() for one in proved}) > 1


def missing(items, parts, government):
    """The topics with a gap and no search recorded that settles it (settled), in TOPICS order. parts is sections.parts.
    The agencies' warnings are read from a current Rating, so without one they are no gap."""
    searched = {topic for topic in TOPICS if settled(items, topic)}
    rated = any(one.role == "fact" and one.state == "stated" for one in parts["ratings"])
    found = []
    for topic, (_, key, names) in TOPICS.items():
        if topic in searched or (government and topic not in GOVERNMENT_TOPICS) or (
                topic == "stated_warnings" and not rated):
            continue
        # With no known Issuer type there is no ratio set yet: the Financials are still a gap.
        gaps = ("unread", "not_applicable") if topic == "financials" else ("unread",)
        if any(one.role == "fact" and one.state in gaps and (names is None or one.name in names)
               for one in parts[key]):
            found.append(topic)
    return found


def _fault(one):
    """(key, reason) of the first fault of an item, or None; dates are only checked for form."""
    if not isinstance(one, dict):
        return "item", "must be an object"
    for name in sorted((set(one) - {SAW}) ^ set(ITEM_KEYS)):
        return name, "is not allowed" if name in one else "is missing"
    if not (isinstance(one["topic"], str) and one["topic"] in TOPICS):
        return "topic", "must be one of {}".format(", ".join(TOPICS))
    if not (isinstance(one["result"], str) and one["result"] in RESULTS):
        return "result", "must be one of {}".format(", ".join(RESULTS))
    text = one["looked_at"]
    if not (isinstance(text, str) and text.strip() and len(text) <= MAX_LOOKED_AT):
        return "looked_at", "must be the search words or the page address, at most {} " \
            "characters".format(MAX_LOOKED_AT)
    if text.lower().startswith(("http://", "https://")) and not bundle.valid_url(text):
        return "looked_at", "is not a valid web address"
    if screen.advice_matches(text):
        return "looked_at", "holds advice wording, which the report does not repeat"
    if SAW in one:
        saw = one[SAW]
        if not (isinstance(saw, str) and MIN_SAW <= len(saw.strip()) and len(saw) <= MAX_LOOKED_AT
                and saw.strip() != text.strip()):
            return SAW, "must be the exact words the page or the search showed ({} to {} " \
                "characters), not the search words".format(MIN_SAW, MAX_LOOKED_AT)
        letters = {one for one in saw.lower() if one.isalnum()}
        if _FILLER.match(saw.strip()) or len(letters) < 2:
            return SAW, "is filler, not words a website showed"
        if one["result"] != "nothing_found" and _NO_RESULT.search(saw):
            return SAW, "says nothing was found, but the result is {}: give nothing_found, or " \
                "quote the words that show the result".format(one["result"])
        if screen.advice_matches(saw):
            return SAW, "holds advice wording, which the report does not repeat: quote other words"
    if not clock.is_date(one["searched_at"]):
        return "searched_at", "must be a date, YYYY-MM-DD"
    return None


# How many websites may give the very same words, by result.
_SAME = {"read": 1, "nothing_found": 2, "unavailable": 4}


def _pasted(items):
    """(position, website) of the first record whose words were given for too many websites, or
    None."""
    seen = {}
    for at, one in enumerate(items):
        web, visited, _ = split(one["looked_at"])
        named = [one["looked_at"]] if is_page(one["looked_at"]) else web + visited
        if not one.get(SAW) or len(named) != 1:
            continue
        host = (urllib.parse.urlsplit(named[0]).hostname or "").lower()
        parts = host.split(".")
        host = ".".join(parts[-3 if parts[-2:-1] in (["co"], ["gov"], ["org"], ["net"]) else -2:])
        hosts = seen.setdefault((one["result"], " ".join(one[SAW].lower().split())), set())
        hosts.add(host)
        if len(hosts) > _SAME[one["result"]]:
            return at, host
    return None


def check(given, run_day):
    """The facts file's searches, checked. Raise facts.FactsError."""
    items = (given or {}).get(KEY, [])
    if not isinstance(items, list):
        raise facts.FactsError("The facts file {} must be a list of searches.".format(KEY))
    def check_item(at_one):
        at, one = at_one
        fault = _fault(one)
        if fault is None and one["searched_at"] > clock.last_fetch_day(run_day):
            fault = "searched_at", "is after today"
        if fault is None and one.get(SAW) in SCRIPT_SAW.values():
            fault = SAW, "is what the script says of its own reads: quote the website"
        if fault:
            raise facts.FactsError("The facts file {}[{}]: {} {}.".format(KEY, at, *fault))

    facts.each(enumerate(items), check_item)
    pasted = _pasted(items)
    if pasted:
        raise facts.FactsError(
            "The facts file {}[{}]: saw gives the same words as for another website. Look at {} "
            "again and quote what it showed itself, with the search words or the page title shown "
            "beside it.".format(KEY, *pasted))
    return items


def _script_reads(given, fetcher, run_day):
    """The script's own reads of the press releases in rating_pages, as items. A page that was
    read is "read" also when no Rating of this Bond came out of it."""
    day = (clock.checked_on(run_day) or run_day).isoformat()
    made = []
    for agency, urls in ((given or {}).get("rating_pages") or {}).items():
        for url in [urls] if isinstance(urls, str) else urls:
            if bundle.valid_url(url) and len(url) <= MAX_LOOKED_AT:
                result = "read" if fetcher.was_read(url) else "unavailable"
                made.append({"topic": agency, "looked_at": url, "searched_at": day,
                             "result": result, SAW: SCRIPT_SAW[result]})
    return made


def the_ask(topics):
    """What the agent still has to do, naming each topic."""
    filings = [label(topic) for topic in FILING_TOPICS]
    return (
        'No search with its proof is recorded for: {topics}. Look for each one at least once, then give the '
        'facts found, or record the search in the facts file under "{key}": a list of {{topic, '
        "looked_at (the exact search words or the page address), searched_at (YYYY-MM-DD), result "
        "({results}), saw (the exact words that came back)}}. A look that failed needs a second, "
        "different one. {filings}There is "
        "no time limit: do not skip a look to save time. Record only searches you really made. A report is not made from a facts "
        "file that leaves one out.").format(topics=", ".join(topics), key=KEY,
                                            results=", ".join(RESULTS),
                                            filings=(
            "{} are looked for on both exchanges: record \"<Issuer name> on nseindia.com\" and "
            "\"<Issuer name> on bseindia.com\", or the filing read there. ".format(", ".join(filings))
            if set(filings) & set(topics) else ""))


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    items = check(context.found, context.run_day) + _script_reads(
        context.found, context.fetcher, context.run_day)
    topics = missing(items, context.parts(), resolve.is_government(context.fields))
    return {KEY: items}, [the_ask(topics)] if topics else [], []


def validate(items):
    """Check the bundle's "searches". Raise bundle.ContractError."""
    if not isinstance(items, list):
        raise bundle.ContractError("Bundle: {} must be a list".format(KEY))
    for at, one in enumerate(items):
        fault = _fault(one)
        if fault:
            raise bundle.ContractError("Bundle: {}[{}]: {} {}".format(KEY, at, *fault))
