"""Group companies: other companies of the Issuer's group (its parent, a subsidiary, a sister or
holding company, a group company), each with a quote that states the relation, and the Ratings
and warnings of those companies as their own sources state them (change 4, ADR 0007). A study
of defaulted bonds found that some gave their warnings only through group companies: a sister
company's delay in redeeming commercial paper, a parent's rating cut, a subsidiary bank's
rationale naming refinancing risk at the Issuer.

The agent quotes them (ADR 0001) in the facts file under "group_entities", a list of {name,
relation, via (optional), relation_quote, relation_source_url, fetched_at, ratings (optional),
warnings (optional)}. An empty list means it searched and found none: it then gives the page it
checked under "group_entities_checked" ({status: not_found, source_url, fetched_at}). No key
means Not checked. This module checks every entity and owns the bundle's "group_entities"
contract (validate). It never infers a relation or judges an entity: it keeps what meets these
rules and refuses the rest with a message for the agent.
- relation: one of RELATIONS. The relation_quote, on a page of RELATION_HOSTS (a rating agency,
  NSE, BSE, SEBI or RBI; an offer document is on an exchange or SEBI), holds a relation word
  (RELATION_WORDS, each at the start of a word, outside the names) and names the Issuer and the
  entity (their names without the legal ending, as whole words; "and" and "&" are the same; a
  shorter name inside a longer one does not count). A relation is never inferred from a shared
  name. Two exceptions, both still quoted: a quote on the page of one of the entity's own listed
  Ratings (its own rationale) need not name the entity; a sister or group company may be
  related through a listed parent or holding company (via) whose own quote names the Issuer:
  its quote then names that parent in place of the Issuer. One hop only.
- A relation is a standing fact: its page has no date window (it may be dated after the
  evidence day); only its fetch date is checked. Ratings and warnings are dated, and each date
  is within the 12 months to the run day or evidence day and not after it (as the Issuer
  filings, ADR 0004 and ADR 0005).
- An entity whose name is the Issuer's is refused, so the Issuer's own Ratings are never
  counted here; so is a group Rating read from a page of one of the Issuer's own Ratings.
- ratings: long-term Ratings as published, each {agency, rating, outlook_or_watch (or null),
  rating_date, instrument, source_url (on that agency's site), fetched_at, quote (holding the
  rating, and the outlook or watch when one is given)}. A short-term or unreadable symbol is
  refused (never guessed).
- warnings: {category, quote, date, source_url (a rating agency, NSE or BSE), fetched_at}, the
  quote holding the category's REQUIRED words and passing the guards of the stated warnings
  (stated_warnings.plain_words and statement_fault: plain one-line text, no condition or
  rating-sensitivity word, no negation); the text screen refuses advice. A warning that names
  the Issuer is kept here, marked about_issuer: a Stated warning needs the Issuer's own current
  rationale (ADR 0003), and this one is in a group company's source.
- At most MAX_ENTITIES entities, MAX_RATINGS Ratings and MAX_WARNINGS warnings each.
signals(section) gives the group signals the script computes from what is kept (SIGNALS); the
Risk factor (analyze/risk.py, group) counts each kind once.
"""

import datetime
import re
import urllib.parse

import bundle
import clock
from analyze import (agencies, facts, issuer_filings, news, outlook, part, rating_reader,
                     resolve, stated_warnings)
from analyze.facts import FactsError

KEY, CHECKED_KEY = "group_entities", "group_entities_checked"
TITLE = "Group companies"
RELATIONS = ("parent", "subsidiary", "sister", "holding_company", "group_company")
RELATION_NAMES = {"parent": "Parent", "subsidiary": "Subsidiary", "sister": "Sister company",
                  "holding_company": "Holding company", "group_company": "Group company"}
# Only these may be related through another listed entity, and only through these.
THROUGH = ("sister", "group_company")
THROUGH_PARENTS = ("parent", "holding_company")
# A relation word the quote must hold (each at the start of a word), outside the names.
RELATION_WORDS = ("parent", "subsidiar", "holding compan", "holdco", "sister", "group compan",
                  "group entit", "promoter", "wholly owned", "affiliate", "associate compan",
                  "fellow subsidiar")
RELATION_HOSTS = facts.AGENCIES + facts.EXCHANGES + facts.REGULATORS
WARNING_HOSTS = facts.AGENCIES + facts.EXCHANGES

CATEGORIES = ("payment_delay", "refinancing_risk", "liquidity_stress", "covenant_breach",
              "insolvency", "rating_cut")
CATEGORY_NAMES = {"payment_delay": "Payment delay", "refinancing_risk": "Refinancing risk",
                  "liquidity_stress": "Liquidity stress", "covenant_breach": "Covenant breach",
                  "insolvency": "Insolvency proceeding", "rating_cut": "Rating cut"}
CATEGORY_MEANINGS = {
    "payment_delay": "a payment of a debt made late, or not made, by that company",
    "refinancing_risk": stated_warnings.CATEGORY_MEANINGS["refinancing_risk"],
    "liquidity_stress": stated_warnings.CATEGORY_MEANINGS["liquidity_stress"],
    "covenant_breach": stated_warnings.CATEGORY_MEANINGS["covenant_breach"],
    "insolvency": issuer_filings.CATEGORY_MEANINGS["insolvency"],
    "rating_cut": "a rating agency lowered that company's Rating",
}


def _from_stated(category):
    every, some = stated_warnings.REQUIRED[category]
    return tuple((stem,) for stem in every) + ((some,) if some else ())


# category -> groups of words (stems); the quote holds one word of every group, each at the
# start of a word. A group company's payment delay is taken here (unlike the Issuer filings,
# where the Issuer's own delay belongs in its Default history).
REQUIRED = {
    "payment_delay": (("delay", "default", "non payment", "nonpayment", "overdue", "unpaid",
                       "failure to pay", "failed to pay", "missed"),
                      ("payment", "interest", "repay", "redemption", "debt", "loan", "ncd",
                       "debenture", "bond", "commercial paper", "coupon", "dues", "principal",
                       "servic", "obligation")),
    "refinancing_risk": _from_stated("refinancing_risk"),
    "liquidity_stress": _from_stated("liquidity_stress"),
    "covenant_breach": _from_stated("covenant_breach"),
    "insolvency": issuer_filings.REQUIRED["insolvency"],
    "rating_cut": (("downgrad", "cut", "lower"), ("rating",)),
}
STRESS = ("refinancing_risk", "liquidity_stress", "covenant_breach", "insolvency")

SIGNALS = ("group_default_or_delay", "group_downgrade", "group_negative_watch",
           "group_stated_stress")
SIGNAL_NAMES = {"group_default_or_delay": "Default or payment delay in the group",
                "group_downgrade": "Downgrade in the group",
                "group_negative_watch": "Negative outlook or watch in the group",
                "group_stated_stress": "Stress stated in the group"}
# A long-term Rating below this symbol (CCC+ down to C, and D) is a default-grade group Rating.
DEFAULT_BELOW = "B-"
DOWNGRADE_NOTCHES = 2
ABOUT_ISSUER = "About the Issuer, stated in a group company's source"

MAX_ENTITIES, MAX_RATINGS, MAX_WARNINGS = 10, 10, 5
ENTITY_KEYS = ("name", "relation", "relation_quote", "relation_source_url", "fetched_at")
OPTIONAL_KEYS = ("via", "entity_quote", "ratings", "warnings")
RATING_KEYS = ("agency", "rating", "outlook_or_watch", "rating_date", "instrument",
               "source_url", "fetched_at", "quote")
WARNING_KEYS = ("category", "quote", "date", "source_url", "fetched_at")
CHECKED_KEYS = ("status", "source_url", "fetched_at")
_ENTITY_BUNDLE = set(ENTITY_KEYS) | set(OPTIONAL_KEYS) | {"status"}
_RATING_BUNDLE = set(RATING_KEYS) | {"status"}
_WARNING_BUNDLE = set(WARNING_KEYS) | {"status", "about_issuer"}
SECTION_KEYS = {"state", "as_of", "entities", "checked"}
STATES = ("found", "not_found", "not_checked")


# --- names -------------------------------------------------------------------------------------

def _text(quote):
    """A quote as names are looked for in it: plain words (stated_warnings.plain_words), "and"
    dropped (so "&" and "and" are the same), or None when it is not plain one-line text."""
    words = stated_warnings.plain_words(quote) if isinstance(quote, str) else None
    return None if words is None else " ".join(w for w in words.split() if w != "and")


def core(name):
    """A company name as a quote must hold it: plain words without a leading "the", the legal
    ending (Limited, Ltd ...) and "and"; None when nothing is left."""
    words = _text(name)
    parts = words.split() if words else []
    if parts and parts[0] == "the":
        parts = parts[1:]
    while parts and parts[-1] in news.LEGAL_SUFFIXES:
        parts = parts[:-1]
    return " ".join(parts) or None


def _form(name):
    found = core(name)
    return tuple(found.split()) if found else None


def _tokens(text):
    words = _text(text)
    return words.split() if words else []


# An abbreviation a quote states in brackets right after a company's name: "IL&FS Financial
# Services Ltd. (IFIN)", "Limited (IL&FS, rated ...)". Only text up to a comma or the bracket's
# end is read.
_ABBREVIATION = re.compile(r"\(\s*([^(),;]{2,30}?)\s*[,)]")


def _brackets(quote):
    """(the words before, the abbreviation) for each bracket in a quote."""
    for found in _ABBREVIATION.finditer(quote if isinstance(quote, str) else ""):
        before = _tokens(quote[:found.start()])
        while before and before[-1] in news.LEGAL_SUFFIXES:
            before.pop()
        form = _form(found.group(1))
        if form and len("".join(form)) >= 2 and not all(w in news.NOT_A_NAME for w in form):
            yield tuple(before), form


def _quotes(entities):
    for one in filter(None, entities):
        yield one["relation_quote"]
        if one.get("entity_quote"):
            yield one["entity_quote"]
        for row in one["ratings"] + one["warnings"]:
            yield row["quote"]


def _names(issuer, aliases, entities):
    """The name forms by company ("issuer", or an entity's index): its core name; for the
    Issuer also its short names (news_names); and every abbreviation a quote states in
    brackets right after a core name. An abbreviation two companies would share is dropped
    (never guessed). An entity whose core name is a form of the Issuer is refused (review of
    change 4): the Issuer is never its own group company."""
    cores = {"issuer": tuple(issuer.split())}
    cores.update((at, _form(one["name"])) for at, one in enumerate(entities) if one)
    forms = {key: {name} for key, name in cores.items()}
    forms["issuer"].update(form for form in map(_form, aliases) if form)
    for quote in _quotes(entities):
        for before, form in _brackets(quote):
            for key, name in cores.items():
                if before[-len(name):] == name and form != name:
                    forms[key].add(form)
    for at, one in enumerate(entities):
        if one and cores[at] in forms["issuer"]:
            raise FactsError("The facts file {}[{}].name {!r} is the Issuer itself (its name, a "
                             "short name or an abbreviation a quote gives it): only other "
                             "companies of the group are listed here (the Issuer's own Ratings "
                             "are in the Ratings).".format(KEY, at, one["name"]))
    owners = {}
    for key, found in forms.items():
        for form in found:
            owners.setdefault(form, set()).add(key)
    for form, keys in owners.items():
        if len(keys) > 1:
            for key in keys:
                if cores[key] != form:
                    forms[key].discard(form)
    return forms


def _spans(tokens, forms):
    """[(start, end, company)] of the names in tokens, the longest form first, never
    overlapping (so a shorter name inside a longer one does not count), and which tokens they
    take."""
    flat = sorted(((form, key) for key, found in forms.items() for form in found),
                  key=lambda pair: -len(pair[0]))
    taken, spans = [False] * len(tokens), []
    for form, key in flat:
        size = len(form)
        for at in range(len(tokens) - size + 1):
            if tuple(tokens[at:at + size]) == form and not any(taken[at:at + size]):
                taken[at:at + size] = [True] * size
                spans.append((at, at + size, key))
    return sorted(spans, key=lambda span: span[0]), taken


def names_company(text, key, forms):
    """True when the text names the company (key) by one of its forms."""
    return any(span[2] == key for span in _spans(_tokens(text), forms)[0])


# --- relations ----------------------------------------------------------------------------------
# A relation word, each at the start of a word and outside the names, and what it shows: "child"
# (X is a subsidiary of Y), "parent" (Y is the parent of X; its holding company, Y) or "group"
# (no direction: a sister, a group company, an affiliate). Longest first.
_RELATION_KINDS = (("fellow subsidiar", "group"), ("subsidiar", "child"),
                   ("holding compan", "parent"), ("holdco", "parent"), ("parent", "parent"),
                   ("promoter", "parent"), ("sister", "group"), ("group compan", "group"),
                   ("group entit", "group"), ("affiliate", "group"), ("associate compan", "group"))
RELATION_WORDS = tuple(stem for stem, _ in _RELATION_KINDS)
PAGE = "page"  # the company whose own rating page the quote is on
# Only these words, a number (a year, a share) or a bracketed aside ("(IFIN)", "(IL&FS, rated
# ...)") may stand between the name before a relation word and the word (re-review of change 4):
# any other word may be another company's relation ("X lent to Gamma Ltd, a subsidiary of Y").
FILLER = ("is", "was", "are", "were", "has", "been", "a", "an", "the", "its", "their", "wholly",
          "owned", "step", "down", "incorporated", "in", "as", "both") + news.LEGAL_SUFFIXES
# A relation the quote states as past is not the group now: refused (re-review of change 4).
PAST_WORDS = ("formerly", "former", "erstwhile", "ceased", "ceases", "earlier")
_PAST = re.compile(r"\b(" + "|".join(PAST_WORDS) + r")\b")
_NOUNS = ("company", "companies", "concern", "concerns", "entity", "entities")
_LEAD = ("the", "its", "their", "a", "an", "is", "are", "namely", "viz")
_OF_LEAD = ("the", "its", "their", "a", "an")
_JOINED = ("both",) + news.LEGAL_SUFFIXES


def _relation_words(tokens, taken):
    taken, found = list(taken), []
    for stem, kind in _RELATION_KINDS:
        parts = stem.split()
        size = len(parts)
        for at in range(len(tokens) - size + 1):
            if (not any(taken[at:at + size]) and tokens[at:at + size - 1] == parts[:-1]
                    and tokens[at + size - 1].startswith(parts[-1])):
                taken[at:at + size] = [True] * size
                found.append((at, at + size, kind))
    return sorted(found)


def _bracketed(clause):
    """(tokens, aside) of a clause: aside[i] is 0 for a word outside brackets, else the number of
    the top-level bracket it is in (nested brackets are part of it)."""
    tokens, aside, depth, count, piece = [], [], 0, 0, ""

    def flush():
        words = _tokens(piece)
        tokens.extend(words)
        aside.extend([count if depth else 0] * len(words))

    for char in clause:
        if char in "()":
            flush()
            piece = ""
            if char == "(":
                count += depth == 0
                depth += 1
            else:
                depth = max(depth - 1, 0)
        else:
            piece += char
    flush()
    return tokens, aside


def _filler(tokens, aside, start, end, inside):
    """True when every word in tokens[start:end] is a filler word, a number, or in a bracketed
    aside other than the one the relation word is in (inside)."""
    return all(tokens[at] in FILLER or tokens[at].isdigit() or aside[at] not in (0, inside)
               for at in range(start, end))


def _clause_facts(tokens, aside, forms, page):
    """The relations one clause states, [(kind, first, second)]: ("child", X, Y) when X is a
    subsidiary of Y, ("group", X, Y) when they are in one group (no direction). The relation
    word joins the two names: one before it, with only filler words, numbers or bracketed
    asides between (FILLER), and one right after it (after "of", or as "its parent, Y"). Names
    inside an aside are not read as the first name, unless the word is in that aside. The
    page's own company (PAGE) is the child only when
    page is True, the word is a parent word right before the named parent ("the holding
    companies, Y") and no name stands before it in the clause."""
    spans, taken = _spans(tokens, forms)
    found = []
    for r0, r1, kind in _relation_words(tokens, taken):
        inside = aside[r0]
        before = [span for span in spans if span[1] <= r0 and aside[span[0]] in (0, inside)]
        firsts = []
        if before and _filler(tokens, aside, before[-1][1], r0, inside):
            firsts = [before[-1]]
            for one in reversed(before[:-1]):  # "A and B are group companies"
                if not all(t in _JOINED for t in tokens[one[1]:firsts[0][0]]):
                    break
                firsts.insert(0, one)
        firsts = [span[2] for span in firsts]
        end = r1
        while end < len(tokens) and tokens[end] in _NOUNS:
            end += 1
        of = end < len(tokens) and tokens[end] == "of"
        start, lead = (end + 1, _OF_LEAD) if of else (end, _LEAD)
        after = next((span for span in spans if span[0] >= start), None)
        second = None
        if after is not None and after[0] - start <= 2 and all(
                t in lead for t in tokens[start:after[0]]):
            second = after[2]
        if second is None:
            if kind == "group" and len(firsts) >= 2:
                found += [("group", a, b) for a in firsts for b in firsts if a != b]
            continue
        if kind == "child":
            found += ([("child", first, second) for first in firsts] if of
                      else [("child", second, firsts[-1])] if firsts else [])
        elif kind == "parent":
            if of:
                found += [("child", second, first) for first in firsts]
            elif firsts:
                found.append(("child", firsts[-1], second))
            elif page and not before:
                found.append(("child", PAGE, second))
        else:
            found += [("group", first, second) for first in firsts]
    return found


def relation_facts(quote, forms, page=False):
    """The relations a quote states, clause by clause (a ";" ends a clause)."""
    found = []
    for clause in quote.split(";"):
        found += _clause_facts(*_bracketed(clause), forms, page)
    return found


def _allowed(found, entity, anchor):
    """The relation labels the stated relations allow for entity towards anchor."""
    allowed = set()
    for kind, first, second in found:
        if {first, second} != {entity, anchor}:
            continue
        if kind == "group":
            allowed |= {"sister", "group_company"}
        elif first == entity:
            allowed.add("subsidiary")
        else:
            allowed |= {"parent", "holding_company"}
    return allowed


def _starts(stems):
    return re.compile("|".join(r"\b" + re.escape(stem) for stem in stems))


_GROUPS = {category: tuple(_starts(group) for group in groups)
           for category, groups in REQUIRED.items()}


def _issuer(fields):
    entry = fields.get("issuer_name") if isinstance(fields, dict) else None
    if isinstance(entry, dict) and entry.get("status") in bundle.HAS_VALUE:
        return core(entry.get("value"))
    return None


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


def _own_pages(ratings):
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


def _is_own(url, own):
    """True when url is a page of the Issuer's own Rating: the same host and path, with every
    query parameter of that page (more added, such as "?x=1", do not make it another page)."""
    name, path, query = page_key(url)
    return any(name == n and path == p and q <= query for n, p, q in own)


def _aliases(given):
    """The short names of the Issuer the facts file gives for News (news_names)."""
    raw = (given or {}).get("news_names")
    return [one["name"] for one in raw if isinstance(one, dict)
            and isinstance(one.get("name"), str)] if isinstance(raw, list) else []


def _news_aliases(news_section):
    names = (news_section or {}).get("names", []) if isinstance(news_section, dict) else []
    return [one["name"] for one in names if isinstance(one, dict)
            and isinstance(one.get("name"), str)]


# --- checking what the agent gives -------------------------------------------------------------

def _shape(raw, where, keys, optional=()):
    if not isinstance(raw, dict):
        raise FactsError("{} must be an object: {}.".format(where, ", ".join(keys)))
    for key in raw:
        if key not in keys + tuple(optional):
            raise FactsError("{} has {!r}. Allowed: {}.".format(
                where, key, ", ".join(keys + tuple(optional))))
    for key in keys:
        if key not in raw:
            raise FactsError("{}.{} is missing.".format(where, key))


def _text_value(raw, key, where, optional=False):
    value = raw[key]
    if optional and value is None:
        return
    if not (isinstance(value, str) and value.strip()):
        raise FactsError("{}.{} must be text{}.".format(where, key,
                                                        " or null" if optional else ""))


def _date_fault(day, run_day):
    if not clock.is_date(day):
        return "is not a date. Give YYYY-MM-DD"
    if day > clock.last_day(run_day):
        return "is {}".format(clock.after_words(run_day))
    since = clock.a_year_before(run_day).isoformat()
    if day < since:
        return ("is before {}: only the 12 months to {} are taken. Leave it out".format(
            since, run_day.isoformat()))
    return None


def _check_date(day, where, run_day):
    fault = _date_fault(day, run_day)
    if fault:
        raise FactsError("{} {} {}.".format(where, day, fault))


def _read(text):
    """The Reading of a group Rating on the long-term scale, or None."""
    found = rating_reader.read(text, "long term")
    return found if found is not None and found.term == "long" else None


def _folded(text):
    return " ".join(str(text).split()).casefold()


def _check_rating(raw, where, run_day, own):
    _shape(raw, where, RATING_KEYS)
    agency = raw["agency"]
    if agency not in agencies.all_keys():
        raise FactsError("{}.agency {!r} is not one of {}.".format(
            where, agency, ", ".join(agencies.all_keys())))
    for key in ("rating", "instrument", "quote"):
        _text_value(raw, key, where)
    _text_value(raw, "outlook_or_watch", where, optional=True)
    if _read(raw["rating"]) is None:
        raise FactsError("{}.rating {!r} must be one long-term Rating symbol as published (a "
                         "short-term or unreadable one is not taken).".format(where,
                                                                             raw["rating"]))
    _check_date(raw["rating_date"], where + ".rating_date", run_day)
    hosts = agencies.domains(agency)
    values = tuple(raw[key] for key in ("rating", "instrument", "outlook_or_watch") if raw[key])
    facts.check_source(KEY, where, "agent_found", raw["source_url"], raw["fetched_at"],
                       {"agent_found": facts.site(where, hosts)}, run_day, quote=raw["quote"],
                       values=values)
    for key in ("rating", "outlook_or_watch"):
        if raw[key] is not None and _folded(raw[key]) not in _folded(raw["quote"]):
            raise FactsError("{}.quote must hold the {} {!r} as published.".format(
                where, "Rating" if key == "rating" else "outlook or watch", raw[key]))
    if _is_own(raw["source_url"], own):
        raise FactsError("{}.source_url is a page of the Issuer's own Rating: a group company's "
                         "Rating is read from that company's own rating page.".format(where))
    return dict(raw, status="agent_found")


def quote_fault(category, quote):
    """Why the quote cannot be a group warning of this category (a sentence), or None."""
    words = stated_warnings.plain_words(quote)
    if words is None:
        return stated_warnings.PLAIN_TEXT_FAULT
    fault = stated_warnings.statement_fault(words, "the event")
    if fault:
        return fault
    if not all(group.search(words) for group in _GROUPS[category]):
        need = " plus ".join("one of " + "/".join(group) if len(group) > 1 else repr(group[0])
                             for group in REQUIRED[category])
        return "a {} quote must hold {}".format(category, need)
    return None


def _check_warning(raw, where, run_day):
    _shape(raw, where, WARNING_KEYS)
    if raw["category"] not in CATEGORIES:
        raise FactsError("{}.category {!r} is not one of {}.".format(
            where, raw["category"], ", ".join(CATEGORIES)))
    _check_date(raw["date"], where + ".date", run_day)
    facts.check_source(KEY, where, "agent_found", raw["source_url"], raw["fetched_at"],
                       {"agent_found": facts.site(where, WARNING_HOSTS)}, run_day,
                       quote=raw["quote"])
    fault = quote_fault(raw["category"], raw["quote"])
    if fault:
        raise FactsError("{}: {}.".format(where, fault))
    return dict(raw, status="agent_found")


# A warning about the Issuer itself of these kinds is the Issuer's own record, counted there
# (review of change 4): refused here with where to give it.
_ABOUT_ISSUER_ELSEWHERE = {
    "payment_delay": 'a payment delay of the Issuer itself belongs in its Default history (facts '
                     'file "defaults"), where it is counted once',
    "rating_cut": "a cut of the Issuer's own Rating is in the Ratings and the rating history, "
                  "where it is counted once",
}


def _about_issuer(entities, forms):
    """Mark each warning that names the Issuer (any of its forms); refuse such a payment delay
    or rating cut."""
    for at, one in enumerate(entities):
        for n, row in enumerate(one["warnings"] if one else ()):
            row["about_issuer"] = names_company(row["quote"], "issuer", forms)
            if row["about_issuer"] and row["category"] in _ABOUT_ISSUER_ELSEWHERE:
                raise FactsError("The facts file {}[{}].warnings[{}] names the Issuer: {}. "
                                 "Give it there, not here.".format(
                                     KEY, at, n, _ABOUT_ISSUER_ELSEWHERE[row["category"]]))


def _rating_order(one):
    return (agencies.all_keys().index(one["agency"]),
            -datetime.date.fromisoformat(one["rating_date"]).toordinal())


def _warning_order(one):
    return (-datetime.date.fromisoformat(one["date"]).toordinal(),
            CATEGORIES.index(one["category"]))


def _list(raw, key, where, limit):
    items = raw.get(key, [])
    if not isinstance(items, list):
        raise FactsError("{}.{} must be a list.".format(where, key))
    if len(items) > limit:
        raise FactsError("{}.{}: give at most {} items.".format(where, key, limit))
    return items


def _check_entity(raw, at, run_day, own):
    where = "The facts file {}[{}]".format(KEY, at)
    _shape(raw, where, ENTITY_KEYS, OPTIONAL_KEYS)
    for key in ("name", "relation_quote"):
        _text_value(raw, key, where)
    if raw["relation"] not in RELATIONS:
        raise FactsError("{}.relation {!r} is not one of {}.".format(
            where, raw["relation"], ", ".join(RELATIONS)))
    name = core(raw["name"])
    if name is None or len(name.replace(" ", "")) < 2:
        raise FactsError("{}.name must be the company's name as published.".format(where))
    if all(word in news.NOT_A_NAME for word in name.split()):
        raise FactsError("{}.name {!r} names a kind of firm, a place or a regulator, not one "
                         "company: give its full name.".format(where, raw["name"]))
    via = raw.get("via")
    if via is not None and not (isinstance(via, str) and core(via)):
        raise FactsError("{}.via must be the name of a listed parent or holding company, or "
                         "left out.".format(where))
    facts.check_source(KEY, where + ".relation_source_url", "agent_found",
                       raw["relation_source_url"], raw["fetched_at"],
                       {"agent_found": facts.site(where + ".relation_source_url",
                                                  RELATION_HOSTS)},
                       run_day, quote=raw["relation_quote"], values=(raw["name"],))
    entity_quote = raw.get("entity_quote")
    if entity_quote is not None:
        facts.check_source(KEY, where + ".entity_quote", "agent_found",
                           raw["relation_source_url"], raw["fetched_at"], {}, run_day,
                           quote=entity_quote)
        if not names_company(entity_quote, 0, {0: {_form(raw["name"])}}):
            raise FactsError("{}.entity_quote must hold the company's full name, {!r} (the "
                             "heading or a sentence of the relation page that names it)."
                             .format(where, raw["name"]))
    ratings = [_check_rating(one, "{}.ratings[{}]".format(where, n), run_day, own)
               for n, one in enumerate(_list(raw, "ratings", where, MAX_RATINGS))]
    keys = [(one["agency"], _folded(one["instrument"]), one["rating_date"]) for one in ratings]
    if len(set(keys)) != len(keys):
        raise FactsError("{}.ratings gives the same agency, instrument and date twice.".format(
            where))
    warnings = [_check_warning(one, "{}.warnings[{}]".format(where, n), run_day)
                for n, one in enumerate(_list(raw, "warnings", where, MAX_WARNINGS))]
    keys = [(one["date"], stated_warnings.plain_words(one["quote"])) for one in warnings]
    if len(set(keys)) != len(keys):
        raise FactsError("{}.warnings gives the same quote on the same date twice.".format(where))
    return dict({key: raw[key] for key in ENTITY_KEYS}, via=via, entity_quote=entity_quote,
                status="agent_found",
                ratings=sorted(ratings, key=_rating_order),
                warnings=sorted(warnings, key=_warning_order))


_WHAT = {"subsidiary": "a subsidiary", "parent": "the parent or holding company",
         "group": "in one group (a sister or group company)"}


def _own_page(one, forms, at):
    """True when the relation page is one of the entity's own listed rating pages and that
    page names the entity: its entity_quote, or the quote of a Rating read there."""
    key = page_key(one["relation_source_url"])
    rows = [row for row in one["ratings"] if page_key(row["source_url"]) == key]
    return bool(rows) and (one["entity_quote"] is not None or any(
        names_company(row["quote"], at, forms) for row in rows))


def _check_relation(one, at, by_name, forms):
    """The relation quote of a checked entity: a statement that names the entity and the
    Issuer (or, with via, the listed parent it is related through) and joins them with a
    relation word in one clause, in the direction the relation label says."""
    where = "The facts file {}[{}].relation_quote".format(KEY, at)
    text = _text(one["relation_quote"])
    if text is None:
        raise FactsError("{}: {}.".format(where, stated_warnings.PLAIN_TEXT_FAULT))
    fault = stated_warnings.statement_fault(text, "the relation")
    if fault:
        raise FactsError("{}: {}.".format(where, fault))
    past = _PAST.search(text)
    if past:
        raise FactsError("{} holds {!r}: a past relation is not the group now. Quote a sentence "
                         "that states the relation as it stands.".format(where, past.group(1)))
    if one["via"] is None:
        anchor, label = "issuer", "the Issuer"
    else:
        parent = by_name.get(_form(one["via"]))  # (index, entity) or None
        if one["relation"] not in THROUGH or parent is None or parent[1] is one or (
                parent[1]["relation"] not in THROUGH_PARENTS or parent[1]["via"] is not None):
            raise FactsError(
                "The facts file {}[{}].via {!r}: only a sister or group company may be related "
                "through another entity, and only through a parent or holding company listed "
                "here whose own quote names the Issuer (one hop, never a longer chain)."
                .format(KEY, at, one["via"]))
        anchor, label = parent[0], "the parent it is related through, " + parent[1]["name"]
    page = _own_page(one, forms, at)
    missing = [what for key, what in ((anchor, label), (at, one["name"]))
               if not names_company(one["relation_quote"], key, forms)
               and not (key == at and page)]
    if missing:
        raise FactsError(
            "{} must name {} (each by its name or an abbreviation a quote states in brackets "
            "right after its name, as whole words; a shorter name inside a longer one does not "
            "count). A relation is never inferred from a shared name: quote a sentence that "
            "names both, or, for the entity, quote its own rating rationale, list that Rating "
            "and give entity_quote, the heading or a sentence of that page that names it."
            .format(where, " and ".join(missing)))
    found = [(kind, at if first == PAGE else first, at if second == PAGE else second)
             for kind, first, second in relation_facts(one["relation_quote"], forms, page)]
    allowed = _allowed(found, at, anchor)
    if not allowed:
        raise FactsError(
            "{} must state how {} and {} are related, in one clause: a relation word ({}) "
            "between or right beside the two names, as in \"X is a subsidiary of Y\", \"Y is "
            "the parent of X\", \"its holding company, Y\" or \"X and Y are group companies\". "
            "A relation is never inferred from a shared name.".format(
                where, one["name"], label, ", ".join(RELATION_WORDS)))
    if one["via"] is not None:
        if not allowed & {"subsidiary", "sister", "group_company"}:
            raise FactsError("{} must state that {} is a subsidiary or a group company of {}."
                             .format(where, one["name"], label))
        return
    if one["relation"] not in allowed:
        what = ("subsidiary" if "subsidiary" in allowed else "parent" if "parent" in allowed
                else "group")
        raise FactsError("{} states that {} is {} of the Issuer, so relation must be {}, not "
                         "{!r}.".format(where, one["name"], _WHAT[what],
                                        " or ".join(sorted(allowed)), one["relation"]))


def check_entities(raw, issuer, own, run_day, aliases=()):
    """Check a list of entities (facts file shape). Return the checked entities, in the order
    given. issuer is the Issuer's name (core); own the page keys of its own Ratings; aliases its
    short names (news_names). Raise FactsError."""
    if len(raw) > MAX_ENTITIES:
        raise FactsError("The facts file {}: give at most {} entities.".format(KEY, MAX_ENTITIES))
    by_name, problems = {}, facts.Problems()

    def check(at_one):
        at, one = at_one
        checked = _check_entity(one, at, run_day, own)
        name = _form(checked["name"])
        if name in by_name:
            raise FactsError("The facts file {}[{}] gives {!r} twice. Give each company once."
                             .format(KEY, at, checked["name"]))
        by_name[name] = (at, checked)
        return checked

    # None in the place of a faulty entity, so each keeps its position in the list.
    entities = [problems.attempt(check, item) for item in enumerate(raw)]
    faulty = bool(problems.found)
    forms = problems.attempt(_names, issuer, aliases, entities)
    if forms is not None:
        problems.attempt(_about_issuer, entities, forms)
        for at, one in enumerate(entities):
            # Its parent may be the faulty one: then the link through it cannot be judged.
            if one and not (faulty and one["via"] is not None):
                problems.attempt(_check_relation, one, at, by_name, forms)
    problems.finish()
    return entities


def _check_checked(raw, run_day):
    where = "The facts file " + CHECKED_KEY
    _shape(raw, where, CHECKED_KEYS)
    if raw["status"] != "not_found":
        raise FactsError("{}.status must be not_found, got {!r}: it is the page you searched "
                         "that names no group company.".format(where, raw["status"]))
    facts.check_source(KEY, where, "not_found", raw["source_url"], raw["fetched_at"],
                       {"not_found": facts.site(where, RELATION_HOSTS)}, run_day)
    return {"source_url": raw["source_url"], "fetched_at": raw["fetched_at"]}


def check_group(given, fields, ratings, run_day, issuer_unknown=False):
    """Check the facts file's "group_entities" and "group_entities_checked". Return None when
    the list is missing, else (entities, checked): checked is the page checked for an empty
    list, else None. Raise FactsError."""
    given = given or {}
    if KEY not in given:
        if CHECKED_KEY in given:
            raise FactsError('The facts file gives "{}" without "{}": give the list too (an '
                             "empty list when you searched and found none).".format(
                                 CHECKED_KEY, KEY))
        return None
    raw = given[KEY]
    if not isinstance(raw, list):
        raise FactsError('The facts file "{}" must be a list of entities, an empty list (with '
                         '"{}") when you searched and found none.'.format(KEY, CHECKED_KEY))
    if raw and CHECKED_KEY in given:
        raise FactsError("The facts file {} contradicts {}: you listed companies there, so "
                         "something was found. Remove {}.".format(CHECKED_KEY, KEY, CHECKED_KEY))
    if not raw:
        if CHECKED_KEY not in given:
            raise FactsError('The facts file "{}" is empty: give "{}" too, {{status: not_found, '
                             "source_url, fetched_at}}, the page you searched; leave both out if "
                             "you could not search.".format(KEY, CHECKED_KEY))
        return [], _check_checked(given[CHECKED_KEY], run_day)
    if issuer_unknown:  # no relation to the Issuer can be judged: only each company itself
        if len(raw) <= MAX_ENTITIES:
            own = _own_pages(ratings)
            facts.each(enumerate(raw), lambda item: _check_entity(item[1], item[0], run_day, own))
        return None
    issuer = _issuer(fields)
    if issuer is None:
        raise FactsError("The facts file {}: the Issuer name is not stated, so no relation to "
                         "it can be checked. Give the Issuer name in fields first.".format(KEY))
    return check_entities(raw, issuer, _own_pages(ratings), run_day, _aliases(given)), None


def _the_ask(run_day):
    since = clock.a_year_before(run_day).isoformat()
    return (
        'Group companies not given (rerun with --found once "{key}" is added). Look for the '
        "Issuer's parent, holding company, subsidiaries and sister or group companies in its "
        "rating rationales (text on the group, the parent, support or the shareholding) and in "
        "its offer document, on pages open to everyone only. For each, quote one sentence "
        "verbatim that names both the Issuer and that company and states the relation (or, for "
        "a sister or group company, names it and a listed parent); never infer a relation from "
        "a shared name. Pass under \"{key}\": a list of {{name, relation ({relations}), via "
        "(optional), relation_quote, relation_source_url (a rating agency, NSE, BSE, SEBI or RBI "
        "page), fetched_at, ratings (optional: long-term ones, {{agency, rating, outlook_or_watch, "
        "rating_date, instrument, source_url, fetched_at, quote}}), warnings (optional: "
        "{{category ({categories}), quote, date, source_url (a rating agency, NSE or BSE), "
        "fetched_at}})}}. Ratings and warnings dated {since} to {today} only; at most {most} "
        "companies and {warnings} warnings each. If you searched and found none, give an empty "
        'list and "{checked}": {{status: not_found, source_url, fetched_at}}.').format(
            key=KEY, checked=CHECKED_KEY, relations=", ".join(RELATIONS),
            categories=", ".join(CATEGORIES), since=since, today=run_day.isoformat(),
            most=MAX_ENTITIES, warnings=MAX_WARNINGS)


def _section(run_day, state, entities=(), checked=None):
    section = {"state": state, "as_of": run_day.isoformat()}
    if clock.checked_on(run_day) is not None:  # an evidence day (clock.evidence_day)
        section["checked_on"] = clock.checked_on(run_day).isoformat()
    section.update(entities=list(entities), checked=checked)
    return section


def collect(given, fields, ratings, run_day, issuer_unknown=False):
    """Return (section, notes, warnings). given is the whole facts file (or None); fields the
    Bond fields; ratings the bundle's Ratings of the Issuer; run_day the run clock."""
    found = check_group(given, fields, ratings, run_day, issuer_unknown)
    if found is None:
        notes = [] if resolve.is_government(fields) else [_the_ask(run_day)]
        return _section(run_day, "not_checked"), notes, []
    entities, checked = found
    if not entities:
        return _section(run_day, "not_found", checked=checked), [], []
    return _section(run_day, "found", entities), [], []


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    section, notes, warnings = collect(context.found, context.fields_to_check,
                                       context.sections["ratings"], context.run_day,
                                       context.issuer_unknown)
    return {KEY: section}, notes, warnings


# --- the group signals ---------------------------------------------------------------------------

def _signal(kind, one, item, at, row, what, about=False):
    return {"signal": kind, "entity": one["name"], "relation": one["relation"],
            "via": one["via"], "item": item, "at": at, "date": row.get("rating_date",
                                                                      row.get("date")),
            "source_url": row["source_url"], "what": what, "about_issuer": about,
            "category": row.get("category")}


def _entity_signals(one):
    found = []
    ratings = one["ratings"]
    for at, row in enumerate(ratings):
        if not rating_reader.at_least(_read(row["rating"]), DEFAULT_BELOW):
            found.append(_signal("group_default_or_delay", one, "rating", at, row,
                                 "rated {} by {}".format(row["rating"],
                                                         agencies.display_name(row["agency"]))))
    for at, row in enumerate(one["warnings"]):
        if row["category"] == "payment_delay":
            found.append(_signal("group_default_or_delay", one, "warning", at, row,
                                 "payment delay stated", row["about_issuer"]))
    for at, row in enumerate(ratings):
        key = rating_reader.instrument_key(row["instrument"])
        if key is None:
            continue
        older = [other for other in ratings if other["agency"] == row["agency"]
                 and rating_reader.instrument_key(other["instrument"]) == key
                 and other["rating_date"] < row["rating_date"]
                 and _read(row["rating"]).position - _read(other["rating"]).position
                 >= DOWNGRADE_NOTCHES]
        if older:
            found.append(_signal("group_downgrade", one, "rating", at, row,
                                 "{} by {}, down from {}".format(
                                     row["rating"], agencies.display_name(row["agency"]),
                                     older[0]["rating"])))
    for at, row in enumerate(one["warnings"]):
        if row["category"] == "rating_cut":
            found.append(_signal("group_downgrade", one, "warning", at, row,
                                 "rating cut stated", row["about_issuer"]))
    newest = {}
    for at, row in enumerate(ratings):  # newest first within an agency
        newest.setdefault((row["agency"], _folded(row["instrument"])), (at, row))
    for at, row in sorted(newest.values(), key=lambda pair: pair[0]):
        if outlook.is_negative(row["outlook_or_watch"]):
            found.append(_signal("group_negative_watch", one, "rating", at, row,
                                 "{} by {}".format(row["outlook_or_watch"],
                                                   agencies.display_name(row["agency"]))))
    for at, row in enumerate(one["warnings"]):
        if row["category"] in STRESS:
            found.append(_signal("group_stated_stress", one, "warning", at, row,
                                 CATEGORY_NAMES[row["category"]].lower() + " stated",
                                 row["about_issuer"]))
    return found


def signals(section):
    """The group signals of a section, as the script computes them from the kept Ratings and
    warnings (never the agent's judgement): [{signal, entity, relation, via, item ("rating" or
    "warning"), at (its index in the entity's list), date, source_url, what, about_issuer}], by
    entity, then in SIGNALS order."""
    found = []
    for one in section["entities"]:
        mine = _entity_signals(one)
        found += sorted(mine, key=lambda s: SIGNALS.index(s["signal"]))
    return found


def warnings_of(one):
    """The warnings of one bundle entity. report.py reads them through this: there the bundle
    key "warnings" is the Reader's warning sentences, which it only prints
    (tests/test_report.py, WarningsAreOnlyShownTest)."""
    return one["warnings"]


def host(url):
    """The site of a page, as a reason names it (www. dropped)."""
    name = urllib.parse.urlsplit(url).hostname or ""
    return name[4:] if name.startswith("www.") else name


# --- the parts of this section (analyze/part.py) -----------------------------------------------

def parts(section):
    """The group as one part: found with every page as a source, not_found with the page
    checked, not_checked unread. Data coverage does not count it (risk.NOT_COUNTED)."""
    sources = []
    for one in section["entities"]:
        sources.append((one["relation_source_url"], one["fetched_at"]))
        sources += [(row["source_url"], row["fetched_at"])
                    for row in one["ratings"] + one["warnings"]]
    if section["checked"]:
        sources += part.page_sources(section["checked"])
    return [part.Part(KEY, TITLE, part.of_state(section["state"]), part.unique(sources))]


# --- the bundle contract of this section: "group_entities" ---------------------------------------

def _as_given(one):
    """A bundle entity as the facts file gave it, so the same checks can read it again."""
    raw = {key: one[key] for key in ENTITY_KEYS}
    if one["via"] is not None:
        raw["via"] = one["via"]
    if one["entity_quote"] is not None:
        raw["entity_quote"] = one["entity_quote"]
    raw["ratings"] = [{key: row[key] for key in RATING_KEYS} for row in one["ratings"]]
    raw["warnings"] = [{key: row[key] for key in WARNING_KEYS} for row in one["warnings"]]
    return raw


def validate(section, fields, ratings, news_section=None):
    """Check the bundle's "group_entities" against the Bond fields (the Issuer's name) and its
    Ratings: found (entities that are exactly what the checks make of them: each relation
    quoted, Ratings and warnings dated in the 12 months to as_of, in order, with status and
    about_issuer as worked out), not_found (the page checked) or not_checked (nothing). Raise
    bundle.ContractError."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: group_entities{} {}".format(where, reason))

    if not (isinstance(section, dict) and set(section) - {"checked_on"} == SECTION_KEYS):
        fail("", "must have exactly {} (and checked_on for an evidence day)".format(
            ", ".join(sorted(SECTION_KEYS))))
    state, entities, checked = section["state"], section["entities"], section["checked"]
    if state not in STATES:
        fail(".state", "must be one of {}".format(", ".join(STATES)))
    try:
        run_day = clock.from_bundle(section["as_of"], section.get("checked_on"))
    except ValueError:
        fail(".as_of", "must be a date YYYY-MM-DD, the run day or the evidence day (with a "
             "later checked_on, the run day)")
    if not isinstance(entities, list) or bool(entities) != (state == "found"):
        fail(".entities", "must be a list, not empty exactly when found")
    if state == "not_found":
        if not (isinstance(checked, dict) and set(checked) == {"source_url", "fetched_at"}):
            fail(".checked", "must be the page checked: source_url and fetched_at")
        try:
            _check_checked(dict(checked, status="not_found"), run_day)
        except FactsError as error:
            fail(".checked", str(error))
    elif checked is not None:
        fail(".checked", "is only for a not_found section")
    if state != "found":
        return
    for at, one in enumerate(entities):
        where = ".entities[{}]".format(at)
        if not (isinstance(one, dict) and set(one) == _ENTITY_BUNDLE
                and isinstance(one["ratings"], list) and isinstance(one["warnings"], list)
                and all(isinstance(r, dict) and set(r) == _RATING_BUNDLE
                        for r in one["ratings"])
                and all(isinstance(w, dict) and set(w) == _WARNING_BUNDLE
                        for w in one["warnings"])):
            fail(where, "must have exactly {}, with its ratings and warnings".format(
                ", ".join(sorted(_ENTITY_BUNDLE))))
    issuer = _issuer(fields)
    if issuer is None:
        fail("", "needs a stated Issuer name in fields")
    try:
        again = check_entities([_as_given(one) for one in entities], issuer, _own_pages(ratings),
                               run_day, _news_aliases(news_section))
    except FactsError as error:
        fail(".entities", str(error))
    if again != entities:
        fail(".entities", "must be as checked: status agent_found, about_issuer as worked out, "
             "Ratings by agency then newest first, warnings newest first")
