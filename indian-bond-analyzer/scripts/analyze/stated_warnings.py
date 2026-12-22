"""Warnings stated by the agencies: weaknesses an agency states in its own words in the rationale
of its current Rating (ADR 0003), for example ICRA's "was in breach of financial covenants".

The agent quotes them (ADR 0001) in the facts file under "stated_warnings", a list of {agency,
category, quote, source_url, fetched_at}; an empty list means it read the current rationales and
none is stated, and no key means Not checked. This module checks every item and owns the
bundle's "stated_warnings" contract (validate). It never infers a warning: it only keeps a quote
that meets these rules, else refuses it with a message for the agent.
- agency: one of agencies.all_keys(), with a stated current Rating. source_url must be that
  Rating's rationale: the agency's stated rationale_url, or the page its Rating was read on when
  no rationale_url is stated. So a warning is as old as the Rating (rules.md rule 8 warns on the
  Rating's age); there is no window of its own.
- category: one of CATEGORIES. The quote must hold the category's required words (REQUIRED,
  case-insensitive): a floor, never proof that the sentence is a weakness (the agent must quote
  only a weakness of the Issuer itself, never a strength, market context or an annexure table).
- quote: the exact words, at most 300 characters (bundle.MAX_QUOTE), plain text: one line, no
  control or format characters, and every letter and digit plain ASCII once accents are taken
  off (so look-alike letters cannot hide a word). It is read the way News reads a headline
  (casefolded, punctuation and symbols as spaces). A quote with a word of HYPOTHETICAL (a
  condition or a rating sensitivity, as a whole word) is refused: only a present or past
  statement of fact counts. The text screen (analyze/screen.py) refuses advice, as for every
  quote.
The Risk factor (analyze/risk.py) gives points per distinct category; the report shows each item
as the agency's own words, never judged.
"""

import re
import unicodedata

import bundle
from analyze import agencies, facts, part, resolve, screen
from analyze.facts import FactsError

CATEGORIES = ("covenant_breach", "refinancing_risk", "liquidity_stress", "asset_quality_stress",
              "capital_weakness")
# The Reader name of each category, and a plain definition of its main word (never a judgement).
CATEGORY_NAMES = {"covenant_breach": "Covenant breach",
                  "refinancing_risk": "Refinancing risk",
                  "liquidity_stress": "Liquidity stress",
                  "asset_quality_stress": "Asset quality stress",
                  "capital_weakness": "Capital weakness"}
CATEGORY_MEANINGS = {
    "covenant_breach": "a covenant is a condition agreed with lenders",
    "refinancing_risk": "refinancing is replacing loans with new ones as they fall due",
    "liquidity_stress": "liquidity is the cash and easily sold assets to meet payments due soon",
    "asset_quality_stress": "asset quality is how well the loans a lender gave are being repaid",
    "capital_weakness": "capital is the Issuer's own money, held as a cushion against losses",
}
# category -> (words that must all be in the quote, words of which at least one must be), as
# parts of words (stems), matched on the quote read as News reads a headline. Coordinator
# addendum 2026-12-19: refinancing needs a stress word ("access to refinance limits" is a
# strength), and "capital" inside "working capital" does not count.
REQUIRED = {
    "covenant_breach": (("covenant", "breach"), ()),
    "refinancing_risk": (("refinanc",), ("risk", "pressure", "challeng", "difficult", "unable",
                                         "repayment")),
    "liquidity_stress": (("liquidity",), ("stretched", "weak", "tight", "stress", "pressure",
                                          "constrained")),
    "asset_quality_stress": (("asset quality",), ("deteriorat", "weak", "stress", "impact",
                                                  "slippage")),
    "capital_weakness": (("capital",), ("below", "weaken", "erosion", "shortfall", "decline",
                                        "deteriorat")),
}
_NOT_COUNTED = {"capital_weakness": ("working capital",)}  # removed before the words are looked for
# A condition or a rating sensitivity, as whole words: such a quote is refused. "may" is one too
# (see _HYPOTHETICAL), except as the month.
HYPOTHETICAL = ("if", "could", "would", "might", "should", "unless", "sensitivity",
                "sensitivities", "downward factor", "downward factors", "upward factor",
                "upward factors", "any")
# "may" is the modal unless a year follows it (the month: "as of May 2025").
_HYPOTHETICAL = re.compile(r"\b(?:{})\b|\bmay\b(?!\s*\d{{4}}\b)".format("|".join(
    re.escape(words) for words in sorted(HYPOTHETICAL, key=len, reverse=True))))
# A negation turns a warning into its opposite ("no covenant breach was reported"): refused as
# whole words, failing closed.
# "t" is what a contraction leaves once the words are split ("didn't" -> "didn t"); a list can
# never be complete, so the agent's reading stays the real control (ADR 0003).
NEGATIONS = ("no", "not", "nil", "without", "never", "none", "absence", "free of", "t", "cannot",
             "neither", "nor", "zero", "nobody")
_NEGATION = re.compile(r"\b(?:{})\b".format("|".join(
    re.escape(words) for words in sorted(NEGATIONS, key=len, reverse=True))))
MAX_GIVEN = 30
ITEM_KEYS = ("agency", "category", "quote", "source_url", "fetched_at")
_FOUND_KEYS = {"status"} | set(ITEM_KEYS)
_CHECKED_KEYS = {"agency", "source_url", "fetched_at"}
SECTION_KEYS = {"state", "items", "checked"}
STATES = ("found", "not_found", "not_checked")
TITLE = "Warnings stated by the agencies"


# --- reading a quote ---------------------------------------------------------------------------

def _plain(text):
    """The quote with accents taken off (NFKD, combining marks dropped), or None when it is not
    plain text: a line break, a control or format character, or a letter or digit that is not
    ASCII (a look-alike letter, another script)."""
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in text):
        return None
    bare = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if unicodedata.category(c) != "Mn")
    if any(not c.isascii() and unicodedata.category(c)[0] in "LN" for c in bare):
        return None
    return bare


def _words(bare):
    """The quote as News reads a headline: casefolded, punctuation, symbols and spaces as one
    space."""
    bare = bare.casefold()
    bare = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in bare)
    return " ".join(bare.split())


# The guards every quoted fact of this kind shares (analyze/issuer_filings.py reads quotes the
# same way): plain_words, PLAIN_TEXT_FAULT and statement_fault.
PLAIN_TEXT_FAULT = ("the quote must be plain text: one line, no control characters, and plain "
                    "letters (accents are fine, other scripts and look-alike letters are not)")


def plain_words(quote):
    """The quote as News reads a headline (accents off, casefolded, punctuation as spaces), or
    None when it is not plain one-line text."""
    bare = _plain(quote) if isinstance(quote, str) else None
    return None if bare is None else _words(bare)


def statement_fault(words, what="the weakness"):
    """Why the quote (read by plain_words) is not a present or past statement of fact: a
    hypothetical or rating-sensitivity word, or a negation, as whole words; else None. what
    names the thing the quote must state."""
    found = _HYPOTHETICAL.search(words)
    if found:
        return ("the quote holds {!r}, a hypothetical or rating-sensitivity word: quote only a "
                "present or past statement of fact, never a rating sensitivity or a condition"
                .format(found.group()))
    negated = _NEGATION.search(words)
    if negated:
        return ("the quote holds {!r}, a negation (no, not, nil, without, never, none, absence, "
                "free of): quote only a sentence that states {} itself, never one that says it "
                "is absent".format(negated.group(), what))
    return None


def quote_fault(category, quote):
    """Why the quote cannot be a warning of this category (a sentence), or None."""
    words = plain_words(quote)
    if words is None:
        return PLAIN_TEXT_FAULT
    fault = statement_fault(words)
    if fault:
        return fault
    for skip in _NOT_COUNTED.get(category, ()):
        words = words.replace(skip, " ")
    every, some = REQUIRED[category]
    if not (all(stem in words for stem in every)
            and (not some or any(stem in words for stem in some))):
        need = " and ".join(repr(stem) for stem in every)
        if some:
            need += " and one of " + ", ".join(repr(stem) for stem in some)
        if category in _NOT_COUNTED:
            need += " ({} does not count)".format(", ".join(
                repr(one) for one in _NOT_COUNTED[category]))
        return "a {} quote must hold {}".format(category, need)
    return None


# --- the current rationale of each agency ------------------------------------------------------

def _stated(field):
    return isinstance(field, dict) and field.get("status") in bundle.HAS_VALUE


def current_rationales(ratings):
    """[{agency, source_url, fetched_at}] of every agency with a stated current Rating, in the
    bundle's agency order: its stated rationale_url (the address, fetched when that field was
    read), else the page its Rating was read on."""
    found = []
    for key in agencies.all_keys():
        one = ratings.get(key) if isinstance(ratings, dict) else None
        if not (isinstance(one, dict) and _stated(one.get("rating"))):
            continue
        rationale = one.get("rationale_url")
        if _stated(rationale) and bundle.valid_url(rationale["value"]):
            found.append({"agency": key, "source_url": rationale["value"],
                          "fetched_at": rationale["fetched_at"]})
        else:
            found.append({"agency": key, "source_url": one["rating"]["source_url"],
                          "fetched_at": one["rating"]["fetched_at"]})
    return found


# --- checking what the agent gives -------------------------------------------------------------

def _check_item(raw, at, current, run_day):
    where = "The facts file stated_warnings[{}]".format(at)
    if not isinstance(raw, dict):
        raise FactsError("{} must be an object: {}.".format(where, ", ".join(ITEM_KEYS)))
    for key in raw:
        if key not in ITEM_KEYS:
            raise FactsError("{} has {!r}. Allowed: {}.".format(where, key, ", ".join(ITEM_KEYS)))
    for key in ITEM_KEYS:
        if key not in raw:
            raise FactsError("{}.{} is missing.".format(where, key))
    agency, category = raw["agency"], raw["category"]
    if agency not in agencies.all_keys():
        raise FactsError("{}.agency {!r} is not one of {}.".format(
            where, agency, ", ".join(agencies.all_keys())))
    if category not in CATEGORIES:
        raise FactsError("{}.category {!r} is not one of {}.".format(
            where, category, ", ".join(CATEGORIES)))
    facts.check_source("stated_warnings", where, "agent_found", raw["source_url"],
                       raw["fetched_at"], {}, run_day, quote=raw["quote"])
    link = None if current is None else current.get(agency)
    if current is not None and link is None:
        raise FactsError("{}: {} has no stated current Rating in the facts, so no warning of it "
                         "can be shown. Give its Rating first, or leave the item out.".format(
                             where, agency))
    if current is not None and raw["source_url"] != link:
        raise FactsError("{}.source_url {!r} is not the rationale of the current Rating of {}: "
                         "quote only from {} (its rationale_url, or the page its Rating was "
                         "read on when no rationale_url is given).".format(
                             where, raw["source_url"], agency, link))
    fault = quote_fault(category, raw["quote"])
    if fault:
        raise FactsError("{}: {}.".format(where, fault))
    return dict(raw, status="agent_found")


def _order(one):
    return agencies.all_keys().index(one["agency"]), CATEGORIES.index(one["category"])


def check_warnings(given, ratings, run_day):
    """Check the facts file's "stated_warnings" against the bundle's Ratings. Return None when it
    is missing, else the checked items (each with status agent_found) in agency, then category,
    then given order. Raise FactsError."""
    if "stated_warnings" not in (given or {}):
        return None
    raw = given["stated_warnings"]
    if not isinstance(raw, list):
        raise FactsError('The facts file "stated_warnings" must be a list of {{{}}}, an empty '
                         "list when you read the current rationales and none is stated.".format(
                             ", ".join(ITEM_KEYS)))
    if len(raw) > MAX_GIVEN:
        raise FactsError("The facts file stated_warnings: give at most {} items.".format(
            MAX_GIVEN))
    current = (None if ratings is None else
               {one["agency"]: one["source_url"] for one in current_rationales(ratings)})
    seen = set()

    def check(at_one):
        at, one = at_one
        checked = _check_item(one, at, current, run_day)
        key = (checked["agency"], checked["category"], _words(_plain(checked["quote"])))
        if key in seen:
            raise FactsError("The facts file stated_warnings[{}] gives the same agency, category "
                             "and quote twice. Give each once.".format(at))
        seen.add(key)
        return checked

    items = facts.each(enumerate(raw), check)
    return sorted(items, key=_order)  # sorted() is stable: the given order is kept within


def _the_ask(current):
    names = ", ".join(agencies.note_name(one["agency"]) for one in current)
    rules = "; ".join("{}: {}".format(category, _need(category)) for category in CATEGORIES)
    return (
        'Warnings stated by the agencies not given (rerun with --found once "stated_warnings" is '
        "added). For each agency with a current Rating ({names}), read the rationale of that "
        "Rating (its rationale_url, or the page the Rating was read on). Quote only sentences in "
        'its weakness or challenge text (for example under "Weaknesses" or "Credit challenges") '
        "that state a weakness of the Issuer itself, as a present or past fact; never a strength, "
        'market context, an annexure table or the "Rating sensitivities" (no if, could, would, '
        "may, might, should, unless, any, sensitivity, upward or downward factor), and never "
        "paraphrase. Pass under \"stated_warnings\": a list of {{agency, category, quote (the "
        "exact words, one line, at most {max} characters), source_url (that rationale), "
        "fetched_at}}. Categories and the words the quote must hold: {rules}. The words are a "
        "floor, not proof: a sentence that holds them but is not a weakness of the Issuer must "
        "not be given. If you read every current rationale and none states such a weakness, "
        "give an empty list.").format(names=names, max=bundle.MAX_QUOTE, rules=rules)


def _need(category):
    every, some = REQUIRED[category]
    text = " and ".join(every)
    if some:
        text += " plus one of " + "/".join(some)
    if category in _NOT_COUNTED:
        text += " (not " + ", ".join(_NOT_COUNTED[category]) + ")"
    return text


def _section(state, items=(), checked=()):
    return {"state": state, "items": list(items), "checked": list(checked)}


def collect(given, ratings, fields, run_day):
    """Return (section, notes, warnings). given is the whole facts file (or None); ratings the
    bundle's Ratings; fields the Bond fields (no ask for a Government bond); run_day the run
    clock. Notes are for the agent, not for the report."""
    items = check_warnings(given, ratings, run_day)
    if ratings is None:  # the Ratings are faulty: only the items themselves can be judged
        return _section("not_checked"), [], []
    current = current_rationales(ratings)
    if items is None or not current:
        notes = ([_the_ask(current)] if items is None and current
                 and not resolve.is_government(fields) else [])
        return _section("not_checked"), notes, []
    if not items:
        return _section("not_found", checked=current), [], []
    return _section("found", items), [], []


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    ratings = None if "ratings" in context.broken else context.sections["ratings"]
    section, notes, warnings = collect(context.found, ratings, context.fields, context.run_day)
    return {"stated_warnings": section}, notes, warnings


# --- the parts of this section (analyze/part.py) -----------------------------------------------

def parts(section):
    """The warnings as one part: found with every item as a source, not_found with the
    rationales checked, not_checked unread. Data coverage does not count it (risk.NOT_COUNTED)."""
    sources = tuple((one["source_url"], one["fetched_at"])
                    for one in section["items"] + section["checked"])
    return [part.Part("stated_warnings", TITLE, part.of_state(section["state"]),
                      part.unique(sources))]


# --- the bundle contract of this section: "stated_warnings" -------------------------------------

def validate(section, ratings):
    """Check the bundle's "stated_warnings" against its "ratings": found (items in agency then
    category order, each from the current rationale of its agency, with a quote that meets the
    rules), not_found (the current rationales checked, exactly) or not_checked (nothing). Raise
    bundle.ContractError."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: stated_warnings{} {}".format(where, reason))

    if not (isinstance(section, dict) and set(section) == SECTION_KEYS):
        fail("", "must have exactly {}".format(", ".join(sorted(SECTION_KEYS))))
    state, items, checked = section["state"], section["items"], section["checked"]
    if state not in STATES:
        fail(".state", "must be one of {}".format(", ".join(STATES)))
    if not (isinstance(items, list) and isinstance(checked, list)):
        fail("", "items and checked must be lists")
    if bool(items) != (state == "found"):
        fail(".items", "must be a list, not empty exactly when found")
    current = current_rationales(ratings)
    if state == "not_found":
        if not current or checked != current:
            fail(".checked", "must be the current rationale of every agency with a stated Rating")
    elif checked:
        fail(".checked", "is only for a not_found section")
    links = {one["agency"]: one["source_url"] for one in current}
    last = None
    for at, one in enumerate(items):
        where = ".items[{}]".format(at)
        if not (isinstance(one, dict) and set(one) == _FOUND_KEYS):
            fail(where, "must have exactly {}".format(", ".join(sorted(_FOUND_KEYS))))
        if one["status"] != "agent_found":
            fail(where + ".status", "must be agent_found")
        if one["agency"] not in agencies.all_keys() or one["category"] not in CATEGORIES:
            fail(where, "needs a known agency and category")
        if links.get(one["agency"]) != one["source_url"]:
            fail(where + ".source_url", "must be the current rationale of its agency")
        try:
            bundle.validate_source("stated_warnings", "agent_found", one["source_url"],
                                   one["fetched_at"], one["quote"])
        except bundle.ContractError as error:
            fail(where, str(error))
        fault = quote_fault(one["category"], one["quote"])
        if fault or screen.screen_message(where, "quote", one["quote"]):
            fail(where + ".quote", fault or "must not read as advice")
        if last is not None and _order(one) < last:
            fail(where, "must come in agency, then category order")
        last = _order(one)
