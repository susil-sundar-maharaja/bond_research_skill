"""News: recent items about the Issuer and the issue, from credible sources only (rules.md rule 9).

The agent searches (ADR 0001: no news outlet may be read by script) and gives the items in the
facts file under "news". This module checks them, drops what is not credible, de-duplicates,
keeps the last 12 months and at most 10 items, groups them by type and owns the bundle's "news"
contract (validate). It only lists: it never summarises, infers or judges (rules.md rules 1
and 2), and every item keeps its source link and fetch date (rule 3).

Credible means the page is on facts.CREDIBLE (the one Credible outlet list, in order of preference):
named news outlets, the exchanges, SEBI, RBI and the rating agencies, by exact host or subdomain,
never by a part of the address. A page of any other host (a blog, a forum, social media, a site
nobody listed) is dropped, never shown, and the agent is told its host. A blog or forum
subdomain of a credible host is dropped too. The headline is the exact words of the page (the
quote): it may hold words that accuse when the credible source says them (rules.md rule 2), it
may never advise (rule 1).
Dates are judged by the run day (clock.last_day), never the wall clock.

News signals (change 5, ADR 0006): an item may carry a signal, one of SIGNALS, counted only
from the words of its exact headline, never from its meaning (signal_fault):
- the headline holds a word of every group of the signal's REQUIRED words, each at the start of
  a word (WHOLE_WORDS only as whole words, so "ban" in "bank" does not count), read the way the
  stated warnings are read (stated_warnings.plain_words: plain one-line text, casefolded,
  punctuation as spaces);
- it names the Issuer: its name without the legal suffix (Limited, Ltd, Private ...) as whole
  words, or a short name the agent gave in the facts file's "news_names", each with a quote of
  a Credible outlet page holding both that short name and the Issuer's name (name_fault). So
  news about a sector or a group company does not score;
- it holds no wrongdoing word (the text screen's accusing words, or WRONGDOING): the score never
  rests on an accusation (rules.md rule 2), though the headline is still shown;
- it is a reported fact: no hypothetical, condition or negation (stated_warnings.statement_fault,
  and NEWS_HYPOTHETICAL), no question mark, and no word that reverses the event (REVERSALS);
- rating_cut_elsewhere names an agency outside the six (OUTSIDE_AGENCIES) and none of the six
  (a cut by one of them is already in the Ratings).
A headline the rules refuse with a signal is refused (FactsError), so the agent gives it without
one; without a signal it is shown as before. The Risk factor (analyze/risk.py, news_signals)
counts each distinct signal once.
"""

import datetime
import re
import unicodedata
import urllib.parse

import bundle
import clock
from analyze import facts, part, screen, stated_warnings
from analyze.facts import FactsError

CATEGORIES = ("results", "rating_action", "legal_or_default", "issue_related")
# The Reader name of each category (the report heads each group of News with it).
CATEGORY_NAMES = {"results": "Results", "rating_action": "Rating actions",
                  "legal_or_default": "Legal or default", "issue_related": "Issue related"}
MAX_ITEMS = 10          # shown
MAX_GIVEN = 50          # the agent may give at most this many
NO_NEWS = "No reliable news found"
NOT_CHECKED_MESSAGE = "News was not checked: it was not searched, or the search was not possible."
STATUSES = ("agent_found", "not_found", "not_checked")

# --- news signals (change 5, ADR 0006) ---------------------------------------------------------
SIGNALS = ("payment_trouble", "legal_or_lender_action", "funding_stress",
           "management_or_auditor_exit", "regulatory_action", "rating_cut_elsewhere")
# The Reader name of each signal (the report says "Counted as: <name>").
SIGNAL_NAMES = {"payment_trouble": "Payment trouble",
                "legal_or_lender_action": "Legal or lender action",
                "funding_stress": "Funding stress",
                "management_or_auditor_exit": "Management or auditor exit",
                "regulatory_action": "Regulator action",
                "rating_cut_elsewhere": "Rating cut by an agency outside the six"}
# signal -> groups of words; the headline must hold one word of every group, each at the start
# of a word (a word of WHOLE_WORDS as a whole word).
REQUIRED = {
    "payment_trouble": (("delay", "default", "miss", "misses", "missed", "non payment",
                         "nonpayment", "overdue", "unpaid"),
                        ("payment", "interest", "repay", "redemption", "debt", "loan", "ncd",
                         "debenture", "bond", "commercial paper", "cp", "coupon", "dues")),
    "legal_or_lender_action": (("insolvency", "nclt", "winding up", "wind up", "ibc",
                                "acceleration", "recall", "drt", "attach"),
                               ("petition", "plea", "pleas", "admit", "files", "filed",
                                "notice", "lender", "bank", "order")),
    "funding_stress": (("liquidity crunch", "cash crunch", "fund crunch", "funds crunch",
                        "funding crunch", "struggl", "fails to raise", "failed to raise",
                        "unable to raise", "stake sale to repay", "asset sale to repay",
                        "rescue", "bailout", "bail out"),),
    "management_or_auditor_exit": (("auditor", "ceo", "md", "managing director", "chairman",
                                    "cfo"),
                                   ("resign", "quit", "quits", "steps down", "step down",
                                    "stepped down", "exit", "curtail")),
    "regulatory_action": (("rbi", "sebi", "reserve bank"),
                          ("penalty", "penalties", "curb", "bars", "barred", "ban", "bans",
                           "banned", "restrict", "moratorium", "divergence", "supersed",
                           "order", "fine", "fines", "fined")),
    "rating_cut_elsewhere": (("downgrad", "cut", "cuts", "lower"), ("rating",)),
}
WHOLE_WORDS = ("cp", "miss", "misses", "missed", "ibc", "drt", "plea", "pleas", "md", "ceo", "cfo",
               "quit", "quits", "ban", "bans", "fine", "fines", "fined", "cut", "cuts", "bars",
               "ed", "fir", "sfio", "cbi")
# Words that imply wrongdoing, beyond the text screen's accusing words (analyze/screen.py): a
# headline holding one is shown, but never carries a signal (rules.md rule 2).
WRONGDOING = ("raid", "probe", "arrest", "ed", "cbi", "sfio", "investigat", "launder", "forensic",
              "fir", "chargesheet", "charge sheet", "wilful", "willful", "lookout", "whistleblow",
              "whistle blow", "misconduct", "irregularit", "illegal", "criminal", "crime",
              # review of change 5
              "enforcement directorate", "divert", "diversion", "siphon", "evergreen", "ponzi",
              "cheat", "money trail", "shell compan", "search", "income tax")
# A hypothetical or a forecast, beyond the stated warnings' (statement_fault): only a reported
# fact counts. The question mark is checked on the headline itself.
NEWS_HYPOTHETICAL = ("likely", "unlikely", "fear", "fears", "feared", "concern", "concerns",
                     "worry", "worries", "set to", "plans to", "plan to", "planning to",
                     "mulls", "expected to", "possible", "potential", "risk of", "warns")
# Words that reverse the event ("dismisses insolvency plea", "repays overdue dues").
REVERSALS = ("dismiss", "reject", "quash", "withdr", "revok", "acquit", "refut", "upgrad",
             "set aside", "rules out", "ruled out", "deny", "denies", "denied", "lifts",
             "lifted", "stays", "stayed", "relief", "resolved", "averts", "averted", "pays",
             "paid", "repays", "repaid", "clears", "cleared", "settles", "settled", "no longer")
# The six agencies the skill reads (a cut by one of them is in the Ratings) and the agencies
# outside them a rating_cut_elsewhere headline must name.
SIX_AGENCIES = ("crisil", "icra", "care", "careedge", "india ratings", "ind ra", "acuite",
                "infomerics")
OUTSIDE_AGENCIES = ("moody", "fitch", "brickwork", "s p", "standard poor", "standard and poor")
# The end of a legal name, dropped before the Issuer's name is looked for in a headline.
LEGAL_SUFFIXES = ("limited", "ltd", "pvt", "private", "plc", "llp", "inc")
# Words that are never a short name of the Issuer by themselves (every word of a short name in
# this list is refused): they name a kind of firm, a place or a regulator, not this Issuer.
NOT_A_NAME = ("bank", "banks", "finance", "financial", "capital", "india", "indian", "limited",
              "ltd", "company", "co", "services", "housing", "infrastructure", "power", "group",
              "the", "of", "and", "corporation", "corp", "holdings", "industries", "home",
              "credit", "fund", "funds", "investments", "money", "energy", "ventures", "small",
              "nbfc", "hfc", "lender", "rbi", "sebi", "nse", "bse", "nclt", "reserve") + tuple(
                  SIX_AGENCIES)
MAX_NAMES = 5
NAMES_KEY = "news_names"
_NAME_KEYS = ("name", "quote", "source_url", "fetched_at")
_FOUND_NAME_KEYS = {"status"} | set(_NAME_KEYS)
MAX_NAME_CHARS = 40
MAX_NAME_WORDS = 4


def _term(stem):
    return r"\b" + re.escape(stem) + (r"\b" if stem in WHOLE_WORDS else "")


def _any(stems):
    return re.compile("|".join(_term(stem) for stem in sorted(stems, key=len, reverse=True)))


_GROUPS = {signal: tuple(_any(group) for group in groups) for signal, groups in REQUIRED.items()}
_WRONGDOING = _any(WRONGDOING)
_NEWS_HYPOTHETICAL = re.compile(r"\b(?:{})\b".format("|".join(
    re.escape(words) for words in sorted(NEWS_HYPOTHETICAL, key=len, reverse=True))))
_REVERSAL_STEMS = ("dismiss", "reject", "quash", "withdr", "revok", "acquit", "refut", "upgrad")
_REVERSAL = re.compile("|".join(
    r"\b" + re.escape(stem) + ("" if stem in _REVERSAL_STEMS else r"\b")
    for stem in sorted(REVERSALS, key=len, reverse=True)))
_SIX = re.compile(r"\b(?:{})\b".format("|".join(re.escape(one) for one in SIX_AGENCIES)))
_OUTSIDE = re.compile(r"\b(?:moody|fitch|brickwork)|\b(?:s p|standard poor|standard and poor)\b")


def _need(signal):
    return " plus ".join("one of " + "/".join(group) if len(group) > 1 else repr(group[0])
                         for group in REQUIRED[signal])


def _phrase(words, name):
    """True when the words (plain_words) hold name (plain_words) as whole words."""
    return bool(name) and re.search(r"\b" + re.escape(name) + r"\b", words) is not None


def issuer_words(issuer):
    """The Issuer's name as a headline must hold it: plain words, the legal suffix (Limited,
    Ltd, Private ...) and a leading "the" dropped; None when there is no usable name."""
    words = stated_warnings.plain_words(issuer) if isinstance(issuer, str) else None
    if not words:
        return None
    parts = words.split()
    if parts and parts[0] == "the":
        parts = parts[1:]
    while parts and parts[-1] in LEGAL_SUFFIXES:
        parts = parts[:-1]
    return " ".join(parts) or None


def name_fault(name, quote, issuer):
    """Why name cannot be a short name of the Issuer (a sentence), or None. quote is the text of
    a credible page; it must hold name apart from the Issuer's name, and the Issuer's name."""
    if not isinstance(name, str):
        return "the name must be text"
    words = stated_warnings.plain_words(name)
    if words is None:
        return stated_warnings.PLAIN_TEXT_FAULT.replace("the quote", "the name")
    if len(words.replace(" ", "")) < 2 or len(name) > MAX_NAME_CHARS or len(
            words.split()) > MAX_NAME_WORDS:
        return ("a short name has 2 to {} characters and at most {} words".format(
            MAX_NAME_CHARS, MAX_NAME_WORDS))
    if all(word in NOT_A_NAME for word in words.split()):
        return ("{!r} names a kind of firm, a place, a regulator or an agency, not this Issuer: "
                "give a short name that is the Issuer's own".format(name))
    core = issuer_words(issuer)
    if core is None:
        return "the Issuer name is not stated, so no short name can be checked"
    text = stated_warnings.plain_words(quote) if isinstance(quote, str) else None
    if text is None:
        return stated_warnings.PLAIN_TEXT_FAULT
    if not _phrase(text, core):
        return "the quote must hold the Issuer's name ({!r})".format(core)
    if not _phrase(re.sub(r"\b" + re.escape(core) + r"\b", " ", text), words):
        return ("the quote must hold the short name {!r} as well as the Issuer's name, showing "
                "it is that Issuer".format(name))
    return None


# A word right after the Issuer's name (past a legal suffix or "'s") that makes it another
# entity ("Acme Finance Securities", "Acme Finance's arm"), or a relation word right before it
# ("subsidiary of Acme Finance", "unit Acme Finance"): such a headline is about another company
# (review of change 5; group news is a later change).
OTHER_ENTITY = ("finance", "financial", "securities", "capital", "holding", "holdings",
                "foundation", "ventures", "investments", "unit", "units", "subsidiary",
                "subsidiaries", "parent", "sister", "arm", "arms", "group", "affiliate",
                "affiliates", "promoter", "promoters", "trust")
RELATIONS = ("unit", "units", "subsidiary", "subsidiaries", "parent", "sister", "arm", "arms",
             "group", "affiliate", "affiliates", "promoter", "promoters")


def _names_this_issuer(words, name):
    """True when the words hold name as whole words at least once where it is not part of, or
    tied to, another entity's name."""
    if not name:
        return False
    tokens, size = words.split(), len(name.split())
    target = name.split()
    for at in range(len(tokens) - size + 1):
        if tokens[at:at + size] != target:
            continue
        after = at + size
        while after < len(tokens) and (tokens[after] in LEGAL_SUFFIXES or tokens[after] == "s"):
            after += 1
        if after < len(tokens) and tokens[after] in OTHER_ENTITY:
            continue
        before = tokens[at - 1] if at >= 1 else None
        if before in RELATIONS or (before == "of" and at >= 2 and tokens[at - 2] in RELATIONS):
            continue
        return True
    return False


def _named(words, issuer, names):
    core = issuer_words(issuer)
    return any(_names_this_issuer(words, one) for one in [core] + [
        stated_warnings.plain_words(name) for name in names] if one)


def signal_fault(signal, headline, issuer, names=()):
    """Why the headline cannot carry the signal (a sentence), or None. issuer is the Issuer's
    stated name (None when not stated); names are the short names the agent showed are the
    Issuer's (news_names)."""
    if signal not in SIGNALS:
        return "the signal {!r} is not one of {}".format(signal, ", ".join(SIGNALS))
    if issuer_words(issuer) is None:
        return ("the Issuer name is not stated, so no headline can be shown to name the Issuer: "
                "give the item without a signal")
    words = stated_warnings.plain_words(headline)
    if words is None:
        return stated_warnings.PLAIN_TEXT_FAULT.replace("the quote", "the headline")
    found = _WRONGDOING.search(words)
    if found or screen.screen_message("headline", "value", headline):
        return ("the headline holds {}, a word of wrongdoing: it may be shown as news, but "
                "never with a signal (the score never rests on an accusation)".format(
                    repr(found.group()) if found else "an accusing word"))
    if "?" in unicodedata.normalize("NFKC", headline):
        return ("the headline is a question: only a reported fact carries a signal; give it "
                "without one")
    found = _NEWS_HYPOTHETICAL.search(words)
    fault = ("the headline holds {!r}, a forecast or a hypothetical: only a reported fact "
             "carries a signal; give it without one".format(found.group())) if found else (
        stated_warnings.statement_fault(words, "the event"))
    if fault:
        return fault.replace("the quote", "the headline")
    found = _REVERSAL.search(words)
    if found:
        return ("the headline holds {!r}, which reverses or ends the event: give it without a "
                "signal".format(found.group()))
    if not all(group.search(words) for group in _GROUPS[signal]):
        return "a {} headline must hold {}".format(signal, _need(signal))
    if signal == "rating_cut_elsewhere":
        if _SIX.search(words):
            return ("the headline names one of the six agencies the skill reads (CRISIL, ICRA, "
                    "CARE Ratings, India Ratings, Acuite, Infomerics): its Rating is already "
                    "counted in the Ratings, so it is never counted here as well")
        if not _OUTSIDE.search(words):
            return ("a rating_cut_elsewhere headline must name the agency outside the six that "
                    "cut the Rating (such as Moody's, S&P, Fitch or Brickwork)")
    if not _named(words, issuer, names):
        return ("the headline must name the Issuer: its name ({!r}) or a short name given in "
                '"{}" with a quote showing it is the Issuer; news about a sector or a group '
                "company carries no signal".format(issuer_words(issuer), NAMES_KEY))
    return None


_TRACKING = re.compile(r"utm_.*|fbclid|gclid|mc_cid|mc_eid", re.I)
_ITEM_KEYS = ("category", "outlet", "date", "source_url", "fetched_at", "quote")
_OPTIONAL_ITEM_KEYS = ("signal",)
_NEWS_KEYS = ("status", "source_url", "fetched_at", "items")
_FOUND_ITEM_KEYS = {"status", "outlet", "date", "url", "fetched_at", "headline"}
SECTION_KEYS = {"state", "as_of", "message", "checked", "groups"}
# Optional keys: checked_on (an evidence day), names (the short names of the Issuer, when given)
_OPTIONAL_SECTION_KEYS = {"checked_on", "names"}


def _same_words(text):
    return " ".join(text.split()).casefold()


def _url_key(url):
    """A page address as compared: no scheme, www., fragment, tracking parameters or trailing
    slash."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    query = sorted(pair for pair in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
                   if not _TRACKING.fullmatch(pair[0]))
    return host, parts.path.rstrip("/"), tuple(query)


def _headline_key(text):
    """A headline as compared: case, punctuation and spacing do not matter."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in text)
    return " ".join(text.split())


def _the_ask(fields, run_day):
    name = (fields.get("issuer_name") or {}).get("value") if isinstance(fields, dict) else None
    since = clock.a_year_before(run_day).isoformat()
    return (
        'The facts file has no usable "news" (rerun with --found once it is added). Search for '
        "news about the Issuer{who} and this issue (the ISIN), on pages open to everyone only (never bypass a CAPTCHA, login or block): credible "
        "outlets ({outlets}), exchange filings (NSE, BSE), SEBI and RBI, and rating "
        "agency press releases. Never use blogs, forums, social media or rumours. Only the last "
        "12 months ({since} to {today}), about 10 items at most. Pass under \"news\": status "
        "agent_found with items, each {{category (results, rating_action, legal_or_default or "
        "issue_related), outlet, date YYYY-MM-DD, source_url, fetched_at, quote (the exact "
        "headline)}}. An item may also give \"signal\" ({signals}), only when its exact "
        "headline names the Issuer (or a short name given in \"news_names\" with a credible "
        "quote) and states the event in the words the script checks (SKILL.md); never for a "
        "headline about wrongdoing, a forecast or a question. If you searched and found nothing, "
        "give status not_found with the source_url of a credible page you checked and "
        "fetched_at, and no items.").format(signals=", ".join(SIGNALS),
            who=" ({})".format(name) if isinstance(name, str) and name else "",
            outlets=", ".join(dict(facts.CREDIBLE)[domain][0] for domain in facts.NEWS_OUTLETS),
            since=since, today=run_day.isoformat())


def _check_item(raw, at, run_day, issuer, names):
    where = "The facts file news.items[{}]".format(at)
    if not isinstance(raw, dict):
        raise FactsError("{} must be an object: {}.".format(where, ", ".join(_ITEM_KEYS)))
    for key in raw:
        if key not in _ITEM_KEYS + _OPTIONAL_ITEM_KEYS:
            raise FactsError("{} has {!r}. Allowed: {} (and signal).".format(
                where, key, ", ".join(_ITEM_KEYS)))
    for key in _ITEM_KEYS:
        if key not in raw:
            raise FactsError("{}.{} is missing.".format(where, key))
    if raw["category"] not in CATEGORIES:
        raise FactsError("{}.category {!r} is not one of {}.".format(
            where, raw["category"], ", ".join(CATEGORIES)))
    day = raw["date"]
    if not clock.is_date(day):
        raise FactsError("{}.date {!r} is not a date. Give the date of the news, "
                         "YYYY-MM-DD.".format(where, day))
    if day > clock.last_day(run_day):
        raise FactsError("{}.date {} is {}. Give the date of the news.".format(
            where, day, clock.after_words(run_day)))
    outlet = raw["outlet"]
    if not (isinstance(outlet, str) and outlet.strip()):
        raise FactsError("{}.outlet must be the name of the outlet, as text.".format(where))
    # The page, fetch date and headline every agent-found item has (the outlet is screened as
    # the agent's own words). This runs before the page is judged credible, so an item with a
    # fetched_at after the run day (or another fault) is refused even when its page would be
    # dropped as not credible; a page that is not credible is dropped later, never refused.
    facts.check_source("news", where, "agent_found", raw["source_url"], raw["fetched_at"], {},
                       run_day, quote=raw["quote"], values=(outlet,))
    if "signal" in raw and names is not None:  # None: the Issuer's name cannot be judged
        fault = signal_fault(raw["signal"], raw["quote"], issuer, names)
        if fault:
            raise FactsError("{}: {}. Give the item without a signal, or leave it out.".format(
                where, fault))
    found = facts.credible(raw["source_url"])
    item = dict(raw, _host=urllib.parse.urlsplit(raw["source_url"]).hostname, _order=None)
    if found is not None:
        order, names = found
        if _same_words(outlet) not in [_same_words(name) for name in names]:
            raise FactsError("{}.outlet {!r} does not belong to the page, which is on {}. Give "
                             "the outlet that published it (for example {}).".format(
                                 where, outlet, item["_host"], names[0]))
        item.update(outlet=names[0], _order=order)
    return item


def _check_names(given, issuer, run_day, unknown=False):
    """The facts file's "news_names", checked: [{name, quote, source_url, fetched_at, status}]
    ([] when not given). Raise FactsError."""
    if NAMES_KEY not in given:
        return []
    raw, where = given[NAMES_KEY], "The facts file " + NAMES_KEY
    news_given = given.get("news")
    if not (isinstance(news_given, dict) and news_given.get("status") == "agent_found"):
        raise FactsError('{}: give short names only with "news" items (status agent_found); '
                         "they are only used to see that a headline names the Issuer.".format(
                             where))
    if not (isinstance(raw, list) and raw):
        raise FactsError("{} must be a list of {{{}}} (leave it out when there is none).".format(
            where, ", ".join(_NAME_KEYS)))
    if len(raw) > MAX_NAMES:
        raise FactsError("{}: give at most {} short names.".format(where, MAX_NAMES))
    seen = set()

    def check(at_one):
        at, one = at_one
        place = "{}[{}]".format(where, at)
        if not (isinstance(one, dict) and set(one) == set(_NAME_KEYS)):
            raise FactsError("{} must be an object with exactly {}.".format(
                place, ", ".join(_NAME_KEYS)))

        def accepts(url):
            return facts.credible(url) is not None

        def message(url, place=place):
            return ("{}: source_url must be a page of a credible outlet, an exchange, SEBI, RBI "
                    "or a rating agency, got {!r}.".format(place, url))

        facts.check_source(NAMES_KEY, place, "agent_found", one["source_url"], one["fetched_at"],
                           {"agent_found": (accepts, message)}, run_day, quote=one["quote"],
                           values=(one["name"],) if isinstance(one["name"], str) else ())
        fault = None if unknown else name_fault(one["name"], one["quote"], issuer)
        if fault:
            raise FactsError("{}: {}.".format(place, fault))
        key = stated_warnings.plain_words(one["name"])
        if key in seen:
            raise FactsError("{} gives the short name {!r} twice.".format(place, one["name"]))
        seen.add(key)
        return dict(one, status="agent_found")

    return facts.each(enumerate(raw), check)


def _issuer(fields):
    """The Issuer's stated name from the Bond fields, or None."""
    entry = fields.get("issuer_name") if isinstance(fields, dict) else None
    if isinstance(entry, dict) and entry.get("status") in bundle.HAS_VALUE and isinstance(
            entry.get("value"), str):
        return entry["value"]
    return None


def check_news(given, run_day, fields=None, issuer_unknown=False):
    """Check the facts file's "news" (and "news_names"). Return None when it is missing, else
    (status, checked, items, names): checked is {source_url, fetched_at} for not_found, else
    None; items are the checked items in the order given, each with _host and _order (None when
    the page is not credible); names are the checked short names of the Issuer. fields are the
    Bond fields (the Issuer's name, for the signals). issuer_unknown: the name is faulty, so
    what a headline or short name must say of it is not judged."""
    given = given or {}
    issuer = _issuer(fields)
    problems = facts.Problems()
    names = problems.attempt(_check_names, given, issuer, run_day, issuer_unknown)
    if issuer_unknown:
        short = None
    elif names is None:  # faulty: what they give still tells which headlines name the Issuer
        rows = given[NAMES_KEY] if isinstance(given[NAMES_KEY], list) else []
        short = [one["name"] for one in rows
                 if isinstance(one, dict) and isinstance(one.get("name"), str)]
    else:
        short = [one["name"] for one in names]
    checked = None
    if "news" in given:
        checked = problems.attempt(_check_given, given["news"], run_day, issuer, short)
    problems.finish()
    return None if checked is None else checked + (names,)


def _check_given(raw, run_day, issuer, short):
    """The facts file's "news", checked: (status, checked, items). short is the short names of
    the Issuer, None when its name cannot be judged."""
    if not isinstance(raw, dict):
        raise FactsError('The facts file "news" must be an object: {}.'.format(
            ", ".join(_NEWS_KEYS)))
    for key in raw:
        if key not in _NEWS_KEYS:
            raise FactsError("The facts file news has {!r}. Allowed: {}.".format(
                key, ", ".join(_NEWS_KEYS)))
    status = raw.get("status")
    if status not in STATUSES:
        raise FactsError("The facts file news.status must be one of {}, got {!r}.".format(
            ", ".join(STATUSES), status))
    items = raw.get("items", [])
    if not isinstance(items, list):
        raise FactsError("The facts file news.items must be a list.")
    where = "The facts file news"
    if status == "agent_found":
        if raw.get("source_url") is not None or raw.get("fetched_at") is not None:
            raise FactsError("{}: an agent_found news has no source_url or fetched_at of its "
                             "own; every item has its own.".format(where))
        if not items:
            raise FactsError("{}: agent_found needs at least one item; if you searched and "
                             "found nothing, give status not_found.".format(where))
        if len(items) > MAX_GIVEN:
            raise FactsError("{}: give at most {} items (the {} newest are shown).".format(
                where, MAX_GIVEN, MAX_ITEMS))
        return status, None, facts.each(enumerate(items), lambda item: _check_item(
            item[1], item[0], run_day, issuer, short))
    if items:
        raise FactsError("{}.items must be empty for status {}.".format(where, status))
    page = raw.get("source_url"), raw.get("fetched_at")

    def accepts(url):
        return facts.credible(url) is not None

    def message(url):
        return ("{}: source_url must be a page of a credible outlet, an exchange, SEBI, RBI or a "
                "rating agency, got {!r}.".format(where, url))

    facts.check_source("news", where, status, page[0], page[1], {"not_found": (accepts, message)},
                       run_day)
    checked = ({"source_url": page[0], "fetched_at": page[1]} if status == "not_found"
               else None)
    return status, checked, []


def _select(items, run_day):
    """(the items to show, notes): credible ones only, no duplicates, the last 12 months, the 10
    newest, by date then credible-list order."""
    notes = []
    dropped = [one for one in items if one["_order"] is None]
    if dropped:
        hosts = list(dict.fromkeys(one["_host"] for one in dropped))
        notes.append("News: {} item(s) were dropped because their page is not a credible outlet, "
                     "exchange, regulator or rating agency page (blogs, forums and social media "
                     "are never used): {}. Find the same news on a credible page, or leave it "
                     "out.".format(len(dropped), ", ".join(hosts)))
    since = clock.a_year_before(run_day).isoformat()
    credible = [(i, one) for i, one in enumerate(items) if one["_order"] is not None]
    recent = [pair for pair in credible if pair[1]["date"] >= since]
    if len(recent) < len(credible):
        notes.append("News: {} item(s) dated before {} were dropped: only the last 12 months "
                     "are shown.".format(len(credible) - len(recent), since))
    # Earliest dated first (then credible-list order) so the earliest copy of a story is kept.
    recent.sort(key=lambda pair: (pair[1]["date"], pair[1]["_order"], pair[0]))
    kept, seen_urls, seen_heads, copies = [], set(), set(), 0
    for i, one in recent:
        url_key, head_key = _url_key(one["source_url"]), _headline_key(one["quote"])
        if url_key in seen_urls or head_key in seen_heads:
            copies += 1
            continue
        seen_urls.add(url_key)
        seen_heads.add(head_key)
        kept.append((i, one))
    if copies:
        notes.append("News: {} duplicate item(s) of the same page or headline were merged; the "
                     "earliest dated copy is kept.".format(copies))
    # Newest first; the same date keeps the credible-list order, then the order given.
    kept.sort(key=lambda pair: (-datetime.date.fromisoformat(pair[1]["date"]).toordinal(),
                                pair[1]["_order"], pair[0]))
    recent = [one for _, one in kept]
    if len(recent) > MAX_ITEMS:
        notes.append("News: only the {} newest of {} items are shown.".format(
            MAX_ITEMS, len(recent)))
        recent = recent[:MAX_ITEMS]
    return recent, notes


def _section(run_day, state, message, checked=None, groups=(), names=()):
    section = {"state": state, "as_of": run_day.isoformat()}
    if clock.checked_on(run_day) is not None:  # an evidence day (clock.evidence_day)
        section["checked_on"] = clock.checked_on(run_day).isoformat()
    section.update(message=message, checked=checked, groups=list(groups))
    if names:
        section["names"] = list(names)
    return section


def _shown(one):
    shown = {"status": "agent_found", "outlet": one["outlet"], "date": one["date"],
             "url": one["source_url"], "fetched_at": one["fetched_at"], "headline": one["quote"]}
    if "signal" in one:
        shown["signal"] = one["signal"]
    return shown


def collect(given, fields, run_day, issuer_unknown=False):
    """Return (section, notes, warnings). given is the whole facts file (or None); fields are
    the bundle's fields (for the Issuer's name in the note); run_day is the run clock. Notes are
    for the agent, not for the report."""
    checked = check_news(given, run_day, fields, issuer_unknown)
    if checked is None or checked[0] == "not_checked":
        return (_section(run_day, "not_checked", NOT_CHECKED_MESSAGE),
                [_the_ask(fields, run_day)], [])
    status, source, items, names = checked
    if status == "not_found":
        return _section(run_day, "not_found", NO_NEWS, source), [], []
    shown, notes = _select(items, run_day)
    if not shown:
        return _section(run_day, "not_found", NO_NEWS), notes, []
    groups = [{"category": category,
               "items": [_shown(one) for one in shown if one["category"] == category]}
              for category in CATEGORIES if any(one["category"] == category for one in shown)]
    return _section(run_day, "found", None, None, groups, names), notes, []


def step(context):
    """The section's step (scripts/sections.py): (data by key, notes, warnings)."""
    section, notes, warnings = collect(context.found, context.fields_to_check, context.run_day,
                                       context.issuer_unknown)
    return {"news": section}, notes, warnings


# --- the parts of this section (analyze/part.py) -----------------------------------------------

def parts(section):
    """News as one part: found is stated, with every item as a source; not_found has the page
    checked, or no source when the agent gave items and none could be used (none credible or in
    the last 12 months); not_checked could not be read."""
    checked = section["checked"]
    sources = part.page_sources(checked) if checked else ()
    for group in section["groups"]:
        sources += tuple((item["url"], item["fetched_at"]) for item in group["items"])
    sources += tuple((one["source_url"], one["fetched_at"]) for one in section.get("names", ()))
    return [part.Part("news", "News", part.of_state(section["state"]), part.unique(sources))]


# --- the bundle contract of this section: "news" ------------------------------------------------

def _validate_names(section, issuer, run_day, fail):
    """The section's short names of the Issuer, checked; returns them as given."""
    if "names" not in section:
        return []
    names = section["names"]
    if section["state"] != "found" or not (isinstance(names, list) and names) or len(
            names) > MAX_NAMES:
        fail(".names", "must be a list of 1 to {} short names, only for a found news".format(
            MAX_NAMES))
    for at, one in enumerate(names):
        where = ".names[{}]".format(at)
        if not (isinstance(one, dict) and set(one) == _FOUND_NAME_KEYS
                and one["status"] == "agent_found"):
            fail(where, "must have exactly {}, status agent_found".format(
                ", ".join(sorted(_FOUND_NAME_KEYS))))
        try:
            bundle.validate_source(NAMES_KEY, "agent_found", one["source_url"], one["fetched_at"],
                                   one["quote"])
        except bundle.ContractError as error:
            fail(where, str(error))
        if facts.credible(one["source_url"]) is None or str(
                one["fetched_at"])[:10] > clock.last_fetch_day(run_day):
            fail(where, "must be read on a credible page, fetched no later than the run day")
        fault = name_fault(one["name"], one["quote"], issuer)
        if fault:
            fail(where, fault)
    return [one["name"] for one in names]


def validate(section, fields=None):
    """Check the bundle's "news": found (groups in the fixed order, each item with an outlet that
    belongs to its credible page, a date in the last 12 months, a link, a fetch date and the
    headline, and a signal only when the headline meets its rules, read with the Issuer's name
    in fields and the section's short names; at most 10, newest first, no duplicates),
    not_found (No reliable news found, with the page checked when there is one) or not_checked
    (nothing). Raise bundle.ContractError."""
    def fail(where, reason):
        raise bundle.ContractError("Bundle: news{} {}".format(where, reason))

    if not (isinstance(section, dict) and SECTION_KEYS <= set(section)
            and set(section) - _OPTIONAL_SECTION_KEYS == SECTION_KEYS):
        fail("", "must have exactly {} (and checked_on for an evidence day, names when short "
             "names of the Issuer are given)".format(", ".join(sorted(SECTION_KEYS))))
    state, groups = section["state"], section["groups"]
    if state not in ("found", "not_found", "not_checked"):
        fail(".state", "must be found, not_found or not_checked")
    try:
        run_day = clock.from_bundle(section["as_of"], section.get("checked_on"))
    except ValueError:
        fail(".as_of", "must be a date YYYY-MM-DD, the run day or the evidence day (with a "
             "later checked_on, the run day)")
    if not isinstance(groups, list) or bool(groups) != (state == "found"):
        fail(".groups", "must be a list, not empty exactly when found")
    if state != "found" and section["message"] != (
            NO_NEWS if state == "not_found" else NOT_CHECKED_MESSAGE):
        fail(".message", "must be {!r}".format(NO_NEWS if state == "not_found"
                                               else NOT_CHECKED_MESSAGE))
    checked = section["checked"]
    if state != "not_found" and checked is not None:
        fail(".checked", "is only for a not_found news")
    if state == "not_found" and checked is not None:
        if not (isinstance(checked, dict) and set(checked) == {"source_url", "fetched_at"}
                and bundle.valid_url(checked["source_url"])
                and bundle.parse_date(checked["fetched_at"]) is not None
                and str(checked["fetched_at"])[:10] <= clock.last_fetch_day(run_day)
                and facts.credible(checked["source_url"]) is not None):
            fail(".checked", "must be a source_url on a credible page and a fetched_at (not after "
                 "the run day), or null")
    issuer = _issuer(fields)
    names = _validate_names(section, issuer, run_day, fail)
    if state != "found":
        return
    if section["message"] is not None:
        fail(".message", "must be null when found")
    since, last = clock.a_year_before(run_day).isoformat(), clock.last_day(run_day)
    seen_urls, seen_heads, count, last_category = set(), set(), 0, -1
    for g, group in enumerate(groups):
        where = ".groups[{}]".format(g)
        if not (isinstance(group, dict) and set(group) == {"category", "items"}):
            fail(where, "must have exactly category, items")
        if group["category"] not in CATEGORIES or CATEGORIES.index(group["category"]) <= last_category:
            fail(where + ".category", "must be one of {}, each once, in that order".format(
                ", ".join(CATEGORIES)))
        last_category = CATEGORIES.index(group["category"])
        if not (isinstance(group["items"], list) and group["items"]):
            fail(where + ".items", "must be a list that is not empty")
        newest = None
        for at, one in enumerate(group["items"]):
            place = "{}.items[{}]".format(where, at)
            count += 1
            if not (isinstance(one, dict) and set(one) - {"signal"} == _FOUND_ITEM_KEYS):
                fail(place, "must have exactly {} (and signal)".format(
                    ", ".join(sorted(_FOUND_ITEM_KEYS))))
            if one["status"] != "agent_found":
                fail(place + ".status", "must be agent_found")
            if not (bundle.valid_url(one["url"]) and bundle.parse_date(one["fetched_at"])
                    is not None):
                fail(place, "needs a valid url and fetched_at")
            if str(one["fetched_at"])[:10] > clock.last_fetch_day(run_day):
                fail(place + ".fetched_at", "is after today")
            credible = facts.credible(one["url"])
            if credible is None:
                fail(place + ".url", "must be a page of a credible outlet, an exchange, SEBI, "
                     "RBI or a rating agency")
            if one["outlet"] != credible[1][0]:
                fail(place + ".outlet", "must be {!r}, the outlet of the page".format(
                    credible[1][0]))
            if not (clock.is_date(one["date"]) and since <= one["date"] <= last):
                fail(place + ".date", "must be a date in the last 12 months, not after today")
            if newest is not None and one["date"] > newest:
                fail(place + ".date", "must not be later than the item before it (newest first)")
            newest = one["date"]
            headline = one["headline"]
            if not (isinstance(headline, str) and headline.strip()
                    and len(headline) <= bundle.MAX_QUOTE):
                fail(place + ".headline", "must be text of at most {} characters".format(
                    bundle.MAX_QUOTE))
            if screen.screen_message(place, "quote", headline):
                fail(place + ".headline", "must not read as advice")
            if "signal" in one:
                fault = signal_fault(one["signal"], headline, issuer, names)
                if fault:
                    fail(place + ".signal", fault)
            url_key, head_key = _url_key(one["url"]), _headline_key(headline)
            if url_key in seen_urls or head_key in seen_heads:
                fail(place, "is a duplicate of another item")
            seen_urls.add(url_key)
            seen_heads.add(head_key)
    if count > MAX_ITEMS:
        fail(".groups", "must hold at most {} items".format(MAX_ITEMS))
