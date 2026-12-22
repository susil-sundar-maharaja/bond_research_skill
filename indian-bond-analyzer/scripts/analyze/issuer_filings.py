"""Issuer filings: what the Issuer filed on NSE or BSE, and orders of SEBI or RBI about it, in
the last 12 months, quoted as filed (ADR 0004): for example "Intimation of Breach of Covenant ...
under Regulation 51", or board approval of "proposed revisions to the terms" of its debentures.

The agent quotes them (ADR 0001) in the facts file under "issuer_filings", a list of {category,
quote, date, source_url, fetched_at}. An empty list means it searched and found none: it then
gives the page it checked under "issuer_filings_checked" ({status: not_found, source_url,
fetched_at}, the way News gives not_found). No key means Not checked. This module checks every
item and owns the bundle's "issuer_filings" contract (validate). It never infers a filing or
judges one: it only keeps a quote that meets these rules, else refuses it with a message for the
agent.
- source_url: a page of HOSTS (nseindia.com, bseindia.com, sebi.gov.in, rbi.org.in), by exact
  host or subdomain (facts.on_sites). Any other page is refused.
- date: the filing date, YYYY-MM-DD, never after today (clock.last_day, as News) and within the
  12 months before the run day (from clock.a_year_before, as News). An older filing is refused.
- category: one of CATEGORIES. The quote must hold a word of every group of its REQUIRED words
  (case-insensitive, each at the start of a word, so "rbi" inside "turbine" does not count): a
  floor, never proof that the filing is about the Issuer's debt.
- quote: the filing's exact subject line or one sentence of it, read with the guards of the
  warnings the agencies state (stated_warnings.plain_words, statement_fault): plain one-line
  text, at most 300 characters, no hypothetical or rating-sensitivity word, no negation; the text
  screen (analyze/screen.py) refuses advice. A quote about a payment delay or default (DELAY
  words) is refused: it belongs in the Default history or the Payment-status disclosures, so it
  is not counted twice.
- At most MAX_GIVEN items; the same words on the same day are one filing (a duplicate is
  refused, even under another category).
The Risk factor (analyze/risk.py) gives points per distinct category; the report shows each item
as filed, never judged.
"""

import datetime
import re

import bundle
import clock
from analyze import facts, part, resolve, screen, stated_warnings
from analyze.facts import FactsError

CATEGORIES = ("covenant_breach", "debt_terms_change", "auditor_event", "insolvency",
              "regulatory_action")
# The Reader name of each category, and a plain definition of its main word (never a judgement).
CATEGORY_NAMES = {"covenant_breach": "Covenant breach",
                  "debt_terms_change": "Change to debt terms",
                  "auditor_event": "Auditor event",
                  "insolvency": "Insolvency proceeding",
                  "regulatory_action": "Regulator action"}
CATEGORY_MEANINGS = {
    "covenant_breach": "a covenant is a condition agreed with lenders",
    "debt_terms_change": "the terms of a debt are its agreed dates and conditions of repayment",
    "auditor_event": "the auditor is the firm that checks the Issuer's accounts",
    "insolvency": "insolvency proceedings are a legal process under the Insolvency and "
                  "Bankruptcy Code",
    "regulatory_action": "an action of RBI or SEBI, such as a penalty, an order or a direction",
}
# category -> groups of words (stems); the quote must hold one word of every group, each at the
# start of a word, on the quote read as News reads a headline.
REQUIRED = {
    "covenant_breach": (("covenant",), ("breach",)),
    "debt_terms_change": (("extension", "extend", "revision", "revise", "restructur", "rollover",
                           "roll over", "defer", "reschedul"),
                          ("maturity", "terms", "redemption", "repayment", "debenture", "ncd")),
    "auditor_event": (("auditor",), ("resign", "qualif", "modified", "adverse", "disclaimer")),
    "insolvency": (("insolvency", "nclt", "ibc", "cirp"),
                   ("petition", "application", "admitted", "filed", "initiat")),
    "regulatory_action": (("rbi", "sebi", "reserve bank"),
                          ("penalty", "order", "restriction", "moratorium", "direction",
                           "show cause", "divergence")),
}
# A payment delay or default is the Default history's (analyze/defaults.py), never a filing here.
# A non-payment named in other words is one too (review of change 3): "overdue", "not paid".
DELAY = ("delay", "default", "non payment", "non-payment", "nonpayment", "not paid", "overdue",
         "failure to pay", "failed to pay", "unpaid")
HOSTS = facts.EXCHANGES + facts.REGULATORS
MAX_GIVEN = 20
ITEM_KEYS = ("category", "quote", "date", "source_url", "fetched_at")
CHECKED_KEYS = ("status", "source_url", "fetched_at")
_FOUND_KEYS = {"status"} | set(ITEM_KEYS)
SECTION_KEYS = {"state", "as_of", "items", "checked"}
STATES = ("found", "not_found", "not_checked")
TITLE = "Exchange and regulator filings"
KEY, CHECKED_KEY = "issuer_filings", "issuer_filings_checked"


def _starts(stem):
    return re.compile(r"\b" + re.escape(stem))


_DELAY = re.compile(r"\b(?:{})".format("|".join(DELAY)))


# --- reading a quote ---------------------------------------------------------------------------

def _need(category):
    return " plus ".join("one of " + "/".join(group) if len(group) > 1 else repr(group[0])
                         for group in REQUIRED[category])


def quote_fault(category, quote):
    """Why the quote cannot be a filing of this category (a sentence), or None."""
    words = stated_warnings.plain_words(quote)
    if words is None:
        return stated_warnings.PLAIN_TEXT_FAULT
    delay = _DELAY.search(words)
    if delay:
        return ("the quote holds {!r}, about a delay or default in payment: give it in the "
                'Default history or the payment status (facts file "defaults") instead, never '
                "here".format(delay.group()))
    fault = stated_warnings.statement_fault(words, "the event")
    if fault:
        return fault
    if not all(any(_starts(stem).search(words) for stem in group)
               for group in REQUIRED[category]):
        return "a {} quote must hold {}".format(category, _need(category))
    return None


def _date_fault(day, run_day):
    """Why the filing date is refused (a sentence), or None."""
    if not clock.is_date(day):
        return "is not a date. Give the date of the filing, YYYY-MM-DD"
    if day > clock.last_day(run_day):
        return "is {}. Give the date of the filing".format(clock.after_words(run_day))
    since = clock.a_year_before(run_day).isoformat()
    if day < since:
        return ("is before {}: only filings of the last 12 months ({} to {}) are taken. Leave "
                "it out".format(since, since, run_day.isoformat()))
    return None


def _key(one):
    """The same words on the same day are one filing."""
    return one["date"], stated_warnings.plain_words(one["quote"])


def _order(one):
    return -datetime.date.fromisoformat(one["date"]).toordinal(), CATEGORIES.index(
        one["category"])


# --- checking what the agent gives -------------------------------------------------------------

def _shape(raw, where, keys):
    if not isinstance(raw, dict):
        raise FactsError("{} must be an object: {}.".format(where, ", ".join(keys)))
    for key in raw:
        if key not in keys:
            raise FactsError("{} has {!r}. Allowed: {}.".format(where, key, ", ".join(keys)))
    for key in keys:
        if key not in raw:
            raise FactsError("{}.{} is missing.".format(where, key))


def _check_item(raw, at, run_day):
    where = "The facts file issuer_filings[{}]".format(at)
    _shape(raw, where, ITEM_KEYS)
    category = raw["category"]
    if category not in CATEGORIES:
        raise FactsError("{}.category {!r} is not one of {}.".format(
            where, category, ", ".join(CATEGORIES)))
    fault = _date_fault(raw["date"], run_day)
    if fault:
        raise FactsError("{}.date {} {}.".format(where, raw["date"], fault))
    facts.check_source(KEY, where, "agent_found", raw["source_url"], raw["fetched_at"],
                       {"agent_found": facts.site(where, HOSTS)}, run_day, quote=raw["quote"])
    fault = quote_fault(category, raw["quote"])
    if fault:
        raise FactsError("{}: {}.".format(where, fault))
    return dict(raw, status="agent_found")


def _check_checked(raw, run_day):
    where = "The facts file " + CHECKED_KEY
    _shape(raw, where, CHECKED_KEYS)
    if raw["status"] != "not_found":
        raise FactsError("{}.status must be not_found, got {!r}: it is the page you searched "
                         "that holds no such filing.".format(where, raw["status"]))
    facts.check_source(KEY, where, "not_found", raw["source_url"], raw["fetched_at"],
                       {"not_found": facts.site(where, HOSTS)}, run_day)
    return {"source_url": raw["source_url"], "fetched_at": raw["fetched_at"]}


def check_filings(given, run_day):
    """Check the facts file's "issuer_filings" and "issuer_filings_checked". Return None when
    the list is missing, else (items, checked): the checked items (each with status
    agent_found) newest first, then in category and given order, and the page checked
    ({source_url, fetched_at}) for an empty list, else None. Raise FactsError."""
    given = given or {}
    if KEY not in given:
        if CHECKED_KEY in given:
            raise FactsError('The facts file gives "{}" without "{}": give the list too (an '
                             "empty list when you searched and found none).".format(
                                 CHECKED_KEY, KEY))
        return None
    raw = given[KEY]
    if not isinstance(raw, list):
        raise FactsError('The facts file "{}" must be a list of {{{}}}, an empty list (with '
                         '"{}") when you searched and found none.'.format(
                             KEY, ", ".join(ITEM_KEYS), CHECKED_KEY))
    if len(raw) > MAX_GIVEN:
        raise FactsError("The facts file {}: give at most {} items.".format(KEY, MAX_GIVEN))
    if raw and CHECKED_KEY in given:
        raise FactsError("The facts file {} contradicts {}: you listed filings there, so "
                         "something was found. Remove {}.".format(CHECKED_KEY, KEY, CHECKED_KEY))
    if not raw:
        if CHECKED_KEY not in given:
            raise FactsError('The facts file "{}" is empty: give "{}" too, {{status: not_found, '
                             "source_url, fetched_at}}, the page of NSE, BSE, SEBI or RBI you "
                             "searched; leave both out if you could not search.".format(
                                 KEY, CHECKED_KEY))
        return [], _check_checked(given[CHECKED_KEY], run_day)
    seen = set()

    def check(at_one):
        at, one = at_one
        checked = _check_item(one, at, run_day)
        if _key(checked) in seen:
            raise FactsError("The facts file issuer_filings[{}] gives the same quote on the same "
                             "date twice. Give each filing once, under one category.".format(at))
        seen.add(_key(checked))
        return checked

    items = facts.each(enumerate(raw), check)
    return sorted(items, key=_order), None  # sorted() is stable: the given order is kept within


def _the_ask(run_day):
    since = clock.a_year_before(run_day).isoformat()
    rules = "; ".join("{}: {}".format(category, _need(category)) for category in CATEGORIES)
    return (
        'Exchange and regulator filings not given (rerun with --found once "{key}" is added). '
        "Search the Issuer's corporate announcements on NSE and BSE of the last 12 months "
        "({since} to {today}), and SEBI and RBI orders about the Issuer, on pages open to "
        "everyone only. Quote each filing's subject line, or one sentence of it, verbatim; "
        "never summarise. Pass under \"{key}\": a list of {{category, quote (one line, at most "
        "{max} characters), date (the filing date, YYYY-MM-DD), source_url (on nseindia.com, "
        "bseindia.com, sebi.gov.in or rbi.org.in), fetched_at}}. Categories and the words the "
        "quote must hold: {rules}. The words are a floor, not proof. A delay or default in "
        'payment goes in the Default history or payment status ("defaults"), never here; no '
        "hypothetical (if, could, may, any) and no negation (no, not, nil, never). If you "
        'searched and found none, give an empty list and "{checked}": {{status: not_found, '
        "source_url (the page you searched), fetched_at}}.").format(
            key=KEY, checked=CHECKED_KEY, since=since, today=run_day.isoformat(),
            max=bundle.MAX_QUOTE, rules=rules)


def _section(run_day, state, items=(), checked=None):
    section = {"state": state, "as_of": run_day.isoformat()}
    if clock.checked_on(run_day) is not None:  # an evidence day (clock.evidence_day)
        section["checked_on"] = clock.checked_on(run_day).isoformat()
    section.update(items=list(items), checked=checked)
    return section


def collect(given, fields, run_day):
    """Return (section, notes, warnings). given is the whole facts file (or None); fields the
    Bond fields (no ask for a Government bond); run_day the run clock. Notes are for the agent,
    not for the report."""
    found = check_filings(given, run_day)
    if found is None:
        notes = [] if resolve.is_government(fields) else [_the_ask(run_day)]
        return _section(run_day, "not_checked"), notes, []
    items, checked = found
    if not items:
        return _section(run_day, "not_found", checked=checked), [], []
    return _section(run_day, "found", items), [], []


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    section, notes, warnings = collect(context.found, context.fields, context.run_day)
    return {KEY: section}, notes, warnings


# --- the parts of this section (analyze/part.py) -----------------------------------------------

def parts(section):
    """The filings as one part: found with every item as a source, not_found with the page
    checked, not_checked unread. Data coverage does not count it (risk.NOT_COUNTED)."""
    sources = tuple((one["source_url"], one["fetched_at"]) for one in section["items"])
    if section["checked"]:
        sources += part.page_sources(section["checked"])
    return [part.Part(KEY, TITLE, part.of_state(section["state"]), part.unique(sources))]


# --- the bundle contract of this section: "issuer_filings" --------------------------------------

def validate(section):
    """Check the bundle's "issuer_filings": found (items newest first, then in category order,
    each on a page of HOSTS, dated in the 12 months before as_of, with a quote that meets the
    rules, no two the same), not_found (the page checked, on HOSTS) or not_checked (nothing).
    Raise bundle.ContractError."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: issuer_filings{} {}".format(where, reason))

    if not (isinstance(section, dict) and set(section) - {"checked_on"} == SECTION_KEYS):
        fail("", "must have exactly {} (and checked_on for an evidence day)".format(
            ", ".join(sorted(SECTION_KEYS))))
    state, items, checked = section["state"], section["items"], section["checked"]
    if state not in STATES:
        fail(".state", "must be one of {}".format(", ".join(STATES)))
    try:
        run_day = clock.from_bundle(section["as_of"], section.get("checked_on"))
    except ValueError:
        fail(".as_of", "must be a date YYYY-MM-DD, the run day or the evidence day (with a "
             "later checked_on, the run day)")
    if not isinstance(items, list) or bool(items) != (state == "found"):
        fail(".items", "must be a list, not empty exactly when found")
    if state == "not_found":
        if not (isinstance(checked, dict) and set(checked) == {"source_url", "fetched_at"}):
            fail(".checked", "must be the page checked: source_url and fetched_at")
        try:
            bundle.validate_source(KEY, "not_found", checked["source_url"], checked["fetched_at"])
        except bundle.ContractError as error:
            fail(".checked", str(error))
        if not facts.on_sites(checked["source_url"], HOSTS) or str(
                checked["fetched_at"])[:10] > clock.last_fetch_day(run_day):
            fail(".checked", "must be a page of {} fetched no later than the run day".format(
                ", ".join(HOSTS)))
    elif checked is not None:
        fail(".checked", "is only for a not_found section")
    last, seen = None, set()
    for at, one in enumerate(items):
        where = ".items[{}]".format(at)
        if not (isinstance(one, dict) and set(one) == _FOUND_KEYS):
            fail(where, "must have exactly {}".format(", ".join(sorted(_FOUND_KEYS))))
        if one["status"] != "agent_found":
            fail(where + ".status", "must be agent_found")
        if one["category"] not in CATEGORIES:
            fail(where + ".category", "must be one of {}".format(", ".join(CATEGORIES)))
        if _date_fault(one["date"], run_day):
            fail(where + ".date", "must be a date in the last 12 months, not after today")
        try:
            bundle.validate_source(KEY, "agent_found", one["source_url"], one["fetched_at"],
                                   one["quote"])
        except bundle.ContractError as error:
            fail(where, str(error))
        if not facts.on_sites(one["source_url"], HOSTS):
            fail(where + ".source_url", "must be a page of {}".format(", ".join(HOSTS)))
        if str(one["fetched_at"])[:10] > clock.last_fetch_day(run_day):
            fail(where + ".fetched_at", "is after today")
        fault = quote_fault(one["category"], one["quote"])
        if fault or screen.screen_message(where, "quote", one["quote"]):
            fail(where + ".quote", fault or "must not read as advice")
        if _key(one) in seen:
            fail(where, "is a duplicate of another item")
        seen.add(_key(one))
        if last is not None and _order(one) < last:
            fail(where, "must come newest first, then in category order")
        last = _order(one)
