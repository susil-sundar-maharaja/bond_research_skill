"""Earlier Bonds: other Bonds the Issuer issued before this one, repaid or still running, each with
the payment record the pages show (ticket 22 Part B).

The agent finds them (ADR 0001) in the facts file under "earlier_bonds", a list of {isin (or null
when the source gives none), issue_date, maturity_date (or null), source_url, fetched_at, quote},
and says under "earlier_bonds_complete" (true or false) whether the source holds more Bonds than
were listed. An empty list means it searched and found none: it then gives the page it checked
under "earlier_bonds_checked" ({status: not_found, source_url, fetched_at}). No key means Not
checked. This module checks every item and owns the bundle's "earlier_bonds" contract (validate).
It never infers a Bond or a payment: it only keeps what meets these rules, else refuses it with a
message for the agent.
- source_url: a page of LIST_HOSTS (a depository, NSE, BSE, SEBI or a rating agency).
- isin: well formed (resolve.normalise_isin), never this Bond's own, each once. An ISIN whose
  first seven characters (the Issuer's code) differ from this Bond's is kept only when the quote
  names the Issuer (every word of its name).
- the quote holds the Bond's own ISIN as a whole word; a payment's quote or page address holds it
  too, or an isin_quote of the same page does; one Default history event serves one Bond.
- dates: YYYY-MM-DD, never after the run day and before this Bond's own issue date when the Stated
  purpose gives it. There is no date window: old Bonds are the point.
- at most MAX_BONDS Bonds.
The Bonds are not counted in the Risk score or Data coverage (risk.NOT_COUNTED).
"""

import datetime
import re
import urllib.parse

import bundle
import clock
from analyze import defaults, facts, part, quoted, resolve, searches
from analyze.facts import FactsError

KEY, COMPLETE_KEY, CHECKED_KEY = "earlier_bonds", "earlier_bonds_complete", "earlier_bonds_checked"
TITLE = "Earlier Bonds"
MAX_BONDS = 20
# Where the list of Bonds may be read: a depository, an exchange, SEBI or a rating agency (the
# offer document's list of outstanding debentures and a rating annexure are on the last three).
LIST_HOSTS = facts.DEPOSITORIES + facts.EXCHANGES + facts.SEBI + facts.AGENCIES
BOND_KEYS = ("isin", "issue_date", "maturity_date", "source_url", "fetched_at", "quote")
PAYMENT_KEYS = ("kind", "date", "quote", "source_url", "fetched_at")
# isin_quote (optional): the words of the same page that hold the Bond's ISIN, for a payment quote
# and page address that do not.
PAYMENT_OPTIONAL = ("isin_quote",)
# A paid row dated later than this many days after the maturity date is refused (give "late").
PAID_GRACE_DAYS = 7
_ISIN_TOKEN = re.compile(r"(?<![A-Z0-9])IN[A-Z0-9]{9}[0-9](?![A-Z0-9])")
CHECKED_KEYS = ("status", "source_url", "fetched_at")
SECTION_KEYS = {"state", "as_of", "bonds", "complete", "checked"}
STATES = ("found", "not_found", "not_checked")
KINDS = ("paid", "late", "missed")
KIND_NAMES = {"paid": "Paid", "late": "Late", "missed": "Missed"}
# What a payment's quote must hold (each stem at the start of a word, on the quote read as News
# reads a headline): a floor, never proof of meaning (quoted.groups_fault). A paid quote names a
# payment and that it was made; a late or missed one names a delay, default or non-payment and a
# payment. A paid quote may hold none of the fault words, and no negation: "unpaid", "not paid"
# and "no payment" are never Paid.
_PAYMENT = ("payment", "interest", "principal", "coupon", "redemption", "repayment",
            "instalment", "installment")
_MADE = ("paid", "made", "timely", "on due date", "on the due date", "on time", "repaid",
         "redeemed", "credited", "discharged")
# A late word: a payment made or running late. A missed word: a payment not made, or a default.
# Matched on the quote read by quoted.plain_words ("non-payment" -> "non payment"). A quote that
# holds both kinds is ambiguous ("paid after a delay" is late, never missed) and fails closed.
_LATE = re.compile(r"\b(?:delay\w*|belated\w*|late|overdue|paid after|"
                   r"(?:after|beyond|past) (?:the |its )?due date)\b")
_MISSED = re.compile(r"\b(?:default\w*|non payment|nonpayment|not paid|not been paid|not been made|"
                    r"not made|could not be paid|cannot be paid|unpaid|failed to pay|failure to pay|"
                    r"could not pay|cannot pay|unable to pay|unable to make (?:the )?payment|"
                    r"not repaid|not been repaid|missed)\b")
# A missed phrase that holds its own negation: taken out before looking for a negated fault.
_OWN_NEGATION = re.compile(r"\b(?:not paid|not been paid|not been made|not made|could not be paid|"
                           r"cannot be paid|could not pay|cannot pay|not repaid|"
                           r"not been repaid)\b")
_NEGATED_FAULT = re.compile(
    r"\b(?:no|not|nil|without|never|none|neither|nor|zero|t)\b(?:\W+\w+){0,4}?\W+"
    r"(?:delay\w*|default\w*|overdue|late|unpaid|missed|nonpayment|non payment)\b")
# The delay of a filing is no late payment: "delay in submission of the certificate".
_FILING = (r"(?:submission|submitting|submitted|filing|filed|intimation|certificate|disclosure|"
           r"report\w*)")
_FILING_DELAY = re.compile(
    r"\b(?:delay\w*|late|belated\w*)\W+(?:\w+\W+){0,2}?" + _FILING + r"\b|"
    r"\b(?:submission|submitting|submitted|filing|filed)\W+(?:\w+\W+){0,2}?"
    r"(?:delay\w*|late|belated\w*)\b")
# A payment still to come is no payment made.
_FUTURE = re.compile(r"\b(?:will|shall|would|to be paid|to be made|scheduled|payable|proposed|"
                     r"is due|are due|falls due|fall due|due for payment)\b")
_PAY = _PAYMENT + ("pay", "paid")
REQUIRED = {"paid": (_PAYMENT, _MADE), "late": (_PAY,), "missed": (_PAY,)}
FAULT_WORDS = {"late": _LATE, "missed": _MISSED}
_WORDS_NEEDED = {
    "late": "a word of a payment made or running late (delay, delayed, late, overdue, paid "
            "after) and a word of a payment",
    "missed": "a word of a payment not made (default, non-payment, not paid, unpaid, failed to "
              "pay) and a word of a payment"}


# --- reading what the agent gives ----------------------------------------------------------------

def _shape(raw, where, keys, required=None):
    if not isinstance(raw, dict):
        raise FactsError("{} must be an object: {}.".format(where, ", ".join(keys)))
    for key in raw:
        if key not in keys:
            raise FactsError("{} has {!r}. Allowed: {}.".format(where, key, ", ".join(keys)))
    for key in keys if required is None else required:
        if key not in raw:
            raise FactsError("{}.{} is missing.".format(where, key))


def _isins_in(text):
    """The ISIN-shaped words of a text, capital letters."""
    return set(_ISIN_TOKEN.findall(text.upper())) if isinstance(text, str) else set()


def _holds(text, isin):
    return isin in _isins_in(text)


def _names(quote, issuer):
    """True when the quote holds every word of the Issuer's name, in order (resolve.name_words)."""
    words, wanted = resolve.name_words(quote), resolve.name_words(issuer)
    return bool(wanted) and any(words[at:at + len(wanted)] == wanted
                                for at in range(len(words) - len(wanted) + 1))


def _date_fault(day, run_day, latest=True):
    """Why a date is refused (a sentence), or None. A maturity date may be in the future."""
    if not (isinstance(day, str) and clock.is_date(day)):
        return "{!r} is not a date. Give YYYY-MM-DD".format(day)
    if latest and day > clock.last_day(run_day):
        return "{} is {}. Give the date the Bond was issued".format(day, clock.after_words(run_day))
    return None


def _isin_fault(isin, this, issuer, unknown, quote):
    """Why this ISIN cannot be an earlier Bond of the Issuer (a sentence), or None."""
    try:
        if not (isinstance(isin, str) and resolve.normalise_isin(isin) == isin):
            return "{!r} is not an ISIN in capital letters (12 letters and digits)".format(isin)
    except resolve.InvalidIsin as error:
        return str(error)
    if isin == this:
        return "is this Bond itself. List only Bonds issued before it"
    if isin[:7] != this[:7] and not (unknown or (issuer and _names(quote, issuer))):
        return ("starts {} but this Bond starts {} (the Issuer's own code). Leave it out, or "
                "quote the page's words that name the Issuer {} next to the ISIN".format(
                    isin[:7], this[:7], "(the Issuer name Bond fact is needed)" if not issuer
                    else repr(issuer)))
    return None


def _check_bond(raw, at, this, issuer, unknown, past, run_day, this_issued=None):
    where = "The facts file {}[{}]".format(KEY, at)
    _shape(raw, where, BOND_KEYS + ("payments", "payments_checked"), required=BOND_KEYS)
    problems = facts.Problems()
    if raw["isin"] is not None:
        fault = _isin_fault(raw["isin"], this, issuer, unknown, raw["quote"]
                            if isinstance(raw["quote"], str) else "")
        if fault:
            problems.found.append("{}.isin {}.".format(where, fault))
        elif not _holds(raw["quote"], raw["isin"]):
            problems.found.append(
                "{}.quote must hold the Bond's own ISIN {} (as a whole word), exactly as the page "
                "shows it: a quote that names no ISIN, or another one, does not show this "
                "Bond.".format(where, raw["isin"]))
    for name in ("issue_date", "maturity_date"):
        if raw[name] is None and name == "maturity_date":
            continue
        fault = _date_fault(raw[name], run_day, latest=name == "issue_date")
        if fault:
            problems.found.append("{}.{} {}.".format(where, name, fault))
    if (this_issued and clock.is_date(raw["issue_date"]) and raw["issue_date"] >= this_issued):
        problems.found.append(
            "{}.issue_date {} is not before this Bond's issue date {} (the Stated purpose): list "
            "only Bonds issued before it.".format(where, raw["issue_date"], this_issued))
    if (clock.is_date(raw["issue_date"]) and clock.is_date(raw["maturity_date"])
            and raw["maturity_date"] < raw["issue_date"]):
        problems.found.append("{}.maturity_date {} is before issue_date {}.".format(
            where, raw["maturity_date"], raw["issue_date"]))
    problems.attempt(facts.check_source, KEY, where, "agent_found", raw["source_url"],
                     raw["fetched_at"], {"agent_found": facts.site(where, LIST_HOSTS)}, run_day,
                     raw["quote"])
    payments = problems.attempt(_check_payments, raw, where, past, run_day)
    problems.finish()
    return dict(raw, status="agent_found", payments=payments[0], payments_checked=payments[1])


def check_bonds(given, this, issuer, unknown, past, run_day, this_issued=None):
    """Check the facts file's "earlier_bonds", "earlier_bonds_complete" and
    "earlier_bonds_checked". Return None when the list is missing, else (bonds, complete,
    checked): the Bonds (each with status agent_found) newest issue first, whether the source
    holds no more (True or False; None for an empty list), and the page checked
    ({source_url, fetched_at}) for an empty list, else None. Raise FactsError."""
    given = given or {}
    if KEY not in given:
        for other in (COMPLETE_KEY, CHECKED_KEY):
            if other in given:
                raise FactsError('The facts file gives "{}" without "{}": give the list too (an '
                                 "empty list when you searched and found none).".format(other, KEY))
        return None
    raw = given[KEY]
    if not isinstance(raw, list):
        raise FactsError('The facts file "{}" must be a list of {{{}}}, an empty list (with '
                         '"{}") when you searched and found none.'.format(
                             KEY, ", ".join(BOND_KEYS), CHECKED_KEY))
    if len(raw) > MAX_BONDS:
        raise FactsError("The facts file {}: give at most {} Bonds (the latest issued), and set "
                         "{} to false: the source has more.".format(KEY, MAX_BONDS, COMPLETE_KEY))
    if raw and CHECKED_KEY in given:
        raise FactsError("The facts file {} contradicts {}: you listed Bonds there, so something "
                         "was found. Remove {}.".format(CHECKED_KEY, KEY, CHECKED_KEY))
    if not raw:
        if COMPLETE_KEY in given:
            raise FactsError("The facts file {} is for a list of Bonds: remove it from the empty "
                             "list.".format(COMPLETE_KEY))
        if CHECKED_KEY not in given:
            raise FactsError('The facts file "{}" is empty: give "{}" too, {{status: not_found, '
                             "source_url, fetched_at}}, the page of {} you searched; leave both "
                             "out if you could not search.".format(
                                 KEY, CHECKED_KEY, ", ".join(LIST_HOSTS)))
        return [], None, _check_marker(given[CHECKED_KEY], "The facts file " + CHECKED_KEY,
                                       run_day, LIST_HOSTS, "earlier Bond")
    complete = given.get(COMPLETE_KEY)
    if not isinstance(complete, bool):
        raise FactsError('The facts file must give "{}": true when the source lists no more '
                         "Bonds than yours, false when it holds more.".format(COMPLETE_KEY))
    seen = set()

    def check(at_one):
        at, one = at_one
        checked = _check_bond(one, at, this, issuer, unknown, past, run_day, this_issued)
        same = checked["isin"] or (checked["issue_date"], checked["maturity_date"],
                                   checked["source_url"])
        if same in seen:
            raise FactsError("The facts file {}[{}] gives {} twice. Give each Bond once.".format(
                KEY, at, checked["isin"] or "the same Bond"))
        seen.add(same)
        return checked

    bonds = facts.each(enumerate(raw), check)
    _one_event_one_bond(bonds, past)
    return _newest_first(bonds), complete, None


# --- the payment record of a Bond ------------------------------------------------------------

def _quote_fault(kind, quote):
    """Why the quote cannot state a payment of this kind (a sentence), or None."""
    words = quoted.plain_words(quote)
    if words is None:
        return quoted.PLAIN_TEXT_FAULT
    if kind == "paid":
        fault = _LATE.search(words) or _MISSED.search(words)
        if fault:
            return ("the quote holds {!r}, about a delay, default or non-payment: it cannot "
                    "state a payment made. Quote a sentence that says the payment was made"
                    .format(fault.group()))
        future = _FUTURE.search(words)
        if future:
            return ("the quote holds {!r}, a payment still to come: quote a sentence that says "
                    "the payment was made".format(future.group()))
        fault = quoted.statement_fault(words, "the payment")
        return fault or quoted.groups_fault(kind, words, REQUIRED[kind])
    # "could not be paid" states a fact (the payment was not possible), not a condition
    fault = quoted.hypothetical_fault(re.sub(r"\bcould not (?:be paid|pay)\b", "not paid",
                                             words))
    if fault:
        return fault
    future = _FUTURE.search(words)
    if future:
        return "the quote holds {!r}, a payment still to come: quote what happened".format(
            future.group())
    negated = _NEGATED_FAULT.search(_OWN_NEGATION.sub(" ", words))
    if negated:
        return ("the quote holds {!r}, a negated fault: it says the opposite of a {} payment. "
                "Quote a sentence that states the {}".format(
                    negated.group(), kind, "delay" if kind == "late" else "default or non-payment"))
    if _FILING_DELAY.search(words):
        return ("the quote is about a delay of a filing (submission, certificate, intimation), "
                "not a payment: quote the sentence that says the payment was {}".format(
                    "made late" if kind == "late" else "not made"))
    other = FAULT_WORDS["missed" if kind == "late" else "late"].search(words)
    if other:
        return ("the quote holds {!r}, a word of the other kind: a {} quote states only a {} "
                "payment (\"paid after a delay\" is late, never missed)".format(
                    other.group(), kind, kind))
    if not FAULT_WORDS[kind].search(words):
        return "a {} quote must hold {}".format(kind, _WORDS_NEEDED[kind])
    return quoted.groups_fault(kind, words, REQUIRED[kind])


def _payment_site(kind, where):
    """The rule for the page of a payment row: a paid one only on NSE or BSE; a late or missed one
    where the Default history takes a delay or default (defaults.HISTORY_HOSTS)."""
    if kind == "paid":
        return facts.site(where, facts.EXCHANGES)
    return facts.site(where, defaults.HISTORY_HOSTS,
                      accepts=lambda url: facts.on_group_sites(url, defaults.ROWS["history"]))


def _history_days(past):
    """The days of the Default history's own events (a recorded default or payment delay; not the
    Rating of D the script derives)."""
    return {row["event_date"]["value"] for row in past["history"]["rows"]
            if row["kind"]["value"] in defaults.KINDS}


def _check_payment(raw, where, one, run_day, days):
    """One payment row of the Bond one (its raw facts-file item)."""
    _shape(raw, where, PAYMENT_KEYS + PAYMENT_OPTIONAL, required=PAYMENT_KEYS)
    issued = one["issue_date"] if clock.is_date(one["issue_date"]) else None
    kind = raw["kind"]
    if kind not in KINDS:
        raise FactsError("{}.kind {!r} must be exactly one of: {}.".format(
            where, kind, ", ".join(KINDS)))
    day = raw["date"]
    fault = _date_fault(day, run_day)
    if fault is None and issued and day < issued:
        fault = "{} is before the Bond was issued ({})".format(day, issued)
    if (fault is None and kind == "paid" and clock.is_date(one["maturity_date"])
            and day > _after_days(one["maturity_date"], PAID_GRACE_DAYS)):
        fault = ("{} is more than {} days after the Bond matured ({}): a payment made that late "
                 'is "late" (when the page says it was late), not "paid"'.format(
                     day, PAID_GRACE_DAYS, one["maturity_date"]))
    if fault:
        raise FactsError("{}.date {}.".format(where, fault))
    facts.check_source(KEY, where, "agent_found", raw["source_url"], raw["fetched_at"],
                       {"agent_found": _payment_site(kind, where)}, run_day, quote=raw["quote"])
    fault = _quote_fault(kind, raw["quote"])
    if fault:
        raise FactsError("{}: {}.".format(where, fault))
    if one["isin"]:
        _check_names_the_bond(raw, where, one["isin"], run_day, kind)
    if kind != "paid" and days is not None and day not in days:
        raise FactsError(
            "{}: a {} payment on {} must also be in the Default history, so the Risk score counts "
            'it there once. Add it to "defaults.events" ({{event_date {}, kind (default or '
            "payment_delay), description}} with its source and quote), or leave this row "
            "out.".format(where, kind, day, day))
    return dict(raw, status="agent_found")


def _check_names_the_bond(raw, where, isin, run_day, kind):
    """The words of a payment must be about this Bond (ISIN) and not another one: the quote
    names it among its ISINs, or none and the page address or isin_quote holds it."""
    named = _isins_in(raw["quote"])
    if named and isin not in named:
        raise FactsError("{}.quote names {} but not this Bond's ISIN {}: quote the words about "
                         "this Bond.".format(where, ", ".join(sorted(named)), isin))
    if "isin_quote" in raw:
        fault = quoted.plain_words(raw["isin_quote"]) is None and quoted.PLAIN_TEXT_FAULT
        if fault or not _holds(raw["isin_quote"], isin):
            raise FactsError("{}.isin_quote must be plain words of the same page that hold the "
                             "Bond's ISIN {}.".format(where, isin))
        facts.check_source(KEY, where, "agent_found", raw["source_url"], raw["fetched_at"],
                           {"agent_found": _payment_site(kind, where)}, run_day,
                           quote=raw["isin_quote"])
    elif not (named or _holds(raw["source_url"], isin)):
        raise FactsError(
            "{}: neither the quote nor the page address holds this Bond's ISIN {}. Give "
            '"isin_quote": the words of the same page that hold it (the Regulation 57 filing '
            "heading or the scrip row), or quote the ISIN in the quote.".format(where, isin))


def _after_days(day, count):
    return (datetime.date.fromisoformat(day) + datetime.timedelta(days=count)).isoformat()


def _check_payments(raw, where, past, run_day):
    """(rows oldest first, the page checked or None) of a Bond's payment record; raise
    FactsError. past is the bundle's "defaults" section, or None when it is faulty (its own
    faults are told once, there)."""
    rows, marker = raw.get("payments", []), raw.get("payments_checked")
    days = None if past is None else _history_days(past)
    if not isinstance(rows, list):
        raise FactsError('{}.payments must be a list of {{{}}} (give "payments_checked" instead '
                         "of an empty list).".format(where, ", ".join(PAYMENT_KEYS)))
    problems, seen = facts.Problems(), set()

    def check(at_row):
        at, row = at_row
        here = "{}.payments[{}]".format(where, at)
        made = _check_payment(row, here, raw, run_day, days)
        same = (made["kind"], made["date"], quoted.plain_words(made["quote"]))
        if same in seen:
            raise FactsError("{} gives the same payment twice. Give each once.".format(here))
        seen.add(same)
        return made

    checked = problems.attempt(facts.each, enumerate(rows), check) or []
    if marker is not None:
        here = where + ".payments_checked"
        if rows:
            problems.found.append("{} contradicts payments: you listed rows there, so something "
                                  "was found. Remove payments_checked.".format(here))
        else:
            marker = problems.attempt(_check_marker, marker, here, run_day, facts.EXCHANGES,
                                      "payment record", True)
    problems.finish()
    return sorted(checked, key=lambda one: (one["date"], one["kind"])), (
        None if marker is None or rows else marker)


def _check_marker(raw, where, run_day, hosts, held, about_a_bond=False):
    """A page of hosts that was read and shows no Bond (held "earlier Bond") or no payment record
    (held "payment record"): {source_url, fetched_at}."""
    _shape(raw, where, CHECKED_KEYS)
    if raw["status"] != "not_found":
        raise FactsError("{}.status must be not_found, got {!r}: it is the page you read that "
                         "holds no {}.".format(where, raw["status"], held))
    facts.check_source(KEY, where, "not_found", raw["source_url"], raw["fetched_at"],
                       {"not_found": facts.site(where, hosts)}, run_day)
    if about_a_bond and not urllib.parse.urlsplit(raw["source_url"]).path.strip("/"):
        raise FactsError("{}.source_url is a site's front page: give the page about the Issuer or "
                         "this Bond that you read (a front page shows no payment record, and it "
                         "is not counted as a look at the Bond; see analyze/sites.py).".format(
                             where))
    return {"source_url": raw["source_url"], "fetched_at": raw["fetched_at"]}


def _event_text(event):
    return " ".join("{} {}".format(event[name]["value"], event[name].get("quote", ""))
                    for name in ("event_date", "kind", "description"))


def _one_event_one_bond(bonds, past):
    """Refuse a Default history event that serves the late or missed rows of two Bonds (matched by
    date) when its words name only some of them. An event that names every one of them or none
    (it says nothing of which Bond) is kept: the limit is told in references/facts-file.md."""
    if past is None:
        return
    by_day = {}
    for one in bonds:
        for row in one["payments"]:
            if row["kind"] != "paid":
                by_day.setdefault(row["date"], []).append(one)
    problems = facts.Problems()
    for day, group in sorted(by_day.items()):
        group = list({id(one): one for one in group}.values())
        if len(group) < 2:
            continue
        text = " ".join(_event_text(event) for event in past["history"]["rows"]
                        if event["kind"]["value"] in defaults.KINDS
                        and event["event_date"]["value"] == day)
        named = [one for one in group if one["isin"] and _holds(text, one["isin"])]
        if named and len(named) < len(group):
            left = [one["isin"] or "a Bond with no ISIN" for one in group if one not in named]
            problems.found.append(
                "The Default history event of {} names {} only, but {} also has a late or missed "
                "payment that day. One event is one Bond's: give the others their own event, or "
                "leave those rows out.".format(day, ", ".join(one["isin"] for one in named),
                                               ", ".join(left)))
    problems.finish()


def _newest_first(bonds):
    """Newest issue first; the same day in ISIN order."""
    return sorted(sorted(bonds, key=lambda one: one["isin"] or ""),
                  key=lambda one: one["issue_date"], reverse=True)


# --- the section -----------------------------------------------------------------------------

def _the_ask():
    return (
        'Earlier Bonds not given (rerun with --found once "{key}" is added). List the Bonds the '
        "Issuer issued before this one, repaid or running, from NSDL India Bond Info (every ISIN "
        "of the Issuer), the Issuer's NSE and BSE debt pages, the offer document's list of "
        "outstanding debentures or a rating agency's annexure that lists ISINs. Pass under "
        '"{key}" a list of at most {max} Bonds {{isin (or null), issue_date, maturity_date (or '
        "null), source_url, fetched_at, quote (the exact words that show the Bond, holding its ISIN)}} and "
        '"{complete}" (false when the source holds more). If you searched and found none, give '
        'an empty list and "{checked}": {{status: not_found, source_url (the page you '
        "searched), fetched_at}}.").format(key=KEY, max=MAX_BONDS, complete=COMPLETE_KEY,
                                           checked=CHECKED_KEY)


def _section(run_day, state, bonds=(), complete=None, checked=None):
    section = {"state": state, "as_of": run_day.isoformat()}
    if clock.checked_on(run_day) is not None:  # an evidence day (clock.evidence_day)
        section["checked_on"] = clock.checked_on(run_day).isoformat()
    section.update(bonds=list(bonds), complete=complete, checked=checked)
    return section


def collect(given, this, issuer, past, run_day, issuer_unknown=False, government=False,
            this_issued=None):
    """Return (section, notes, warnings). given is the whole facts file (or None); this the ISIN
    of the Bond; issuer the stated Issuer name (None when not stated); past the bundle's
    "defaults" section; run_day the run clock; this_issued the issue date of this Bond when the Stated
    purpose states it (an earlier Bond is issued before it). Notes are for the agent, not for the report."""
    found = check_bonds(given, this, issuer, issuer_unknown, past, run_day, this_issued)
    if found is None:
        return _section(run_day, "not_checked"), [] if government else [_the_ask()], []
    bonds, complete, checked = found
    if not bonds:
        return _section(run_day, "not_found", checked=checked), [], []
    return _section(run_day, "found", bonds, complete), [], []


# --- the bundle contract of this section: "earlier_bonds" ----------------------------------------

def _again(section, fail):
    """The facts file's own shape of a bundle section (the keys the agent gives), to be checked
    again by the same checks. fail(where, reason) raises the ContractError."""
    if not (isinstance(section["bonds"], list)
            and all(isinstance(one, dict) for one in section["bonds"])):
        fail(".bonds", "must be a list of Bonds")
    given = {}
    if section["state"] == "found":
        bonds = []
        for one in section["bonds"]:
            raw = {key: value for key, value in one.items() if key != "status"}
            if not isinstance(raw.get("payments"), list):
                fail(".bonds", "must each have a list of payments")
            raw["payments"] = [{key: value for key, value in row.items() if key != "status"}
                               if isinstance(row, dict) else row for row in raw["payments"]]
            if raw.get("payments_checked") is None:
                raw.pop("payments_checked", None)
            elif isinstance(raw["payments_checked"], dict):
                raw["payments_checked"] = dict(raw["payments_checked"], status="not_found")
            if not raw["payments"]:
                raw.pop("payments")
            bonds.append(raw)
        given[KEY], given[COMPLETE_KEY] = bonds, section["complete"]
    elif section["state"] == "not_found" and isinstance(section["checked"], dict):
        given[KEY] = []
        given[CHECKED_KEY] = dict(section["checked"], status="not_found")
    return given


def issued_on(purpose_section):
    """The issue date of this Bond when the Stated purpose states it, else None."""
    stated = (purpose_section or {}).get("stated") or {}
    return stated.get("issue_date") if stated.get("state") == "found" else None


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings). A faulty
    Default history is told once, there: a late or missed payment is then not matched to it."""
    name = context.fields_to_check.get("issuer_name")
    issuer = name["value"] if isinstance(name, dict) and name.get("status") in bundle.HAS_VALUE \
        else None
    past = None if "defaults" in context.broken else context.sections["defaults"]
    section, notes, warnings = collect(context.found, context.isin, issuer, past, context.run_day,
                                       issuer_unknown=context.issuer_unknown,
                                       government=resolve.is_government(context.fields),
                                       this_issued=issued_on(
                                           context.sections.get("issue_purpose")))
    return {KEY: section}, notes, warnings


# --- the gates and the words of a Bond with no payment record ----------------------------------

TOPIC = KEY  # the search record's topic (analyze/searches.py)


def _naming(items, isin):
    """The records of this topic whose search words name the ISIN."""
    word = re.compile(r"(?<![A-Z0-9]){}(?![A-Z0-9])".format(re.escape(isin)))
    return [one for one in items if one.get("topic") == TOPIC
            and word.search(one["looked_at"].upper())]


def searched(items, isin):
    """True when a search for this Bond's payments is recorded, naming the ISIN and what it
    showed (searches.SAW)."""
    return any(one.get(searches.SAW) for one in _naming(items, isin))


def unchecked_reason(bond, items):
    """The "Not checked" sentence for a Bond with no payment rows and no page checked: no search
    naming its ISIN, a search with no usable fact, or a source that could not be read
    (searches.reason); or that it has no ISIN to search by."""
    if bond["isin"] is None:
        return "Not checked (the source gives no ISIN to look its payments up by)"
    return searches.reason(_naming(items, bond["isin"]), TOPIC)


def asks(data):
    """What the agent must still do for the Bonds' payments (run.py, require_searches): [] when
    nothing. data is the bundle so far."""
    if resolve.is_government(data["fields"]):
        return []
    left = [one["isin"] for one in data["earlier_bonds"]["bonds"]
            if one["isin"] and not one["payments"] and not one["payments_checked"]
            and not searched(data["searches"], one["isin"])]
    if not left:
        return []
    return [
        "Payments of these earlier Bonds not searched: {}. Look for each Bond's payments in the "
        "Issuer's SEBI LODR Regulation 57 filings on NSE and BSE (every Bond, not a few), then "
        'give them under its "payments" ({{kind (paid, late, missed), date, quote, source_url, '
        'fetched_at}}; a late or missed one also goes in "defaults.events"), or "payments_checked" '
        "({{status: not_found, source_url (a page about the Issuer or this Bond, not a front page), "
        "fetched_at}}) when the page shows none; add \"isin_quote\" (the words of the same page that "
        "hold the ISIN) to a payment whose quote and page address do not; or record the "
        'search under "searches" with topic {}, looked_at naming the ISIN, its result and saw '
        "(the exact words that came back).".format(", ".join(left), TOPIC)]


# --- the parts of this section (analyze/part.py) -----------------------------------------------

def parts(section):
    """The earlier Bonds as one part: found with every page read as a source, not_found with the
    page checked, not_checked unread. Data coverage does not count it (risk.NOT_COUNTED)."""
    sources = ()
    for one in section["bonds"]:
        sources += part.page_sources(one)
        for row in one["payments"]:
            sources += part.page_sources(row)
        if one["payments_checked"]:
            sources += part.page_sources(one["payments_checked"])
    if section["checked"]:
        sources += part.page_sources(section["checked"])
    return [part.Part(KEY, TITLE, part.of_state(section["state"]), part.unique(sources))]


def validate(section, past, fields, isin, issue_purpose=None):
    """Check the bundle's "earlier_bonds": the section is made again from its own Bonds by the
    same checks as the facts file (collect: ISINs, dates, sites, the words of each payment's
    quote, the Default history match of a late or missed payment), so a hand-edited bundle is
    refused, and must be exactly what that gives. past is the bundle's "defaults", fields the
    Bond facts, isin this Bond's and issue_purpose the bundle's Stated purpose section. Raise bundle.ContractError."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: earlier_bonds{} {}".format(where, reason))

    if not (isinstance(section, dict) and set(section) - {"checked_on"} == SECTION_KEYS):
        fail("", "must have exactly {} (and checked_on for an evidence day)".format(
            ", ".join(sorted(SECTION_KEYS))))
    if section["state"] not in STATES:
        fail(".state", "must be one of {}".format(", ".join(STATES)))
    try:
        run_day = clock.from_bundle(section["as_of"], section.get("checked_on"))
    except (ValueError, TypeError):
        fail(".as_of", "must be a date YYYY-MM-DD, the run day or the evidence day (with a "
             "later checked_on, the run day)")
    name = fields.get("issuer_name")
    issuer = name["value"] if isinstance(name, dict) and name.get("status") in bundle.HAS_VALUE \
        else None
    try:
        made = collect(_again(section, fail), isin, issuer, past, run_day,
                       this_issued=issued_on(issue_purpose))[0]
    except FactsError as error:
        fail("", "is not valid: {}".format(error.problems[0]))
    if made != section:
        fail("", "is not what its own Bonds give: the sections' checks make it {} with {} "
             "Bond(s), listed newest first, each with its payments oldest first".format(
                 made["state"], len(made["bonds"])))
