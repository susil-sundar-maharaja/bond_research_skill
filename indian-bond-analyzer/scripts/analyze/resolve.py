"""Resolve an ISIN, with the Agent-found facts, into the Bond, Issuer and Issuer type.

No fetching and no parsing happens here (ADR 0001): the agent reads NSDL pages, or else
exchange and rating agency pages, and this checks. Facts from any other website are refused.

The facts file is {"isin": "...", "fields": {name: field}}, each field in the bundle contract
(see bundle.py) with status agent_found, not_found or not_checked. Names are FACT_FIELDS.
It may also hold "rating_pages", "ratings", "rating_history", "defaults", "trust_signals",
"financials", "issue_purpose" and "news", which analyze/ratings.py, analyze/history.py,
analyze/defaults.py, analyze/signals.py, analyze/financials.py, analyze/purpose.py and
analyze/news.py read.
"""

import json
import re
import unicodedata

import bundle
import clock
from analyze import facts, part

SHAPE = re.compile(r"IN[A-Z0-9]{10}")
# Third character of an Indian ISIN: 0 central government, 1 to 4 State Development Loan.
GOVERNMENT_CODES = "01234"

# Websites Bond facts may come from (and their subdomains): the depository NSDL, and when
# a depository page cannot be read, the exchanges and the rating agencies. Bond-selling and other
# websites are refused: a wrong fact would mislead the Reader.
BOND_FACT_HOSTS = facts.DEPOSITORIES + facts.EXCHANGES + facts.AGENCIES

FACT_FIELDS = ("issuer_name", "issuer_business", "issuer_ownership", "coupon", "maturity",
               "security", "listing", "issue_size")

# What the agent may put in a fact's value, as told to the agent.
CHOICES = {
    "issuer_business": ("bank", "hfc", "nbfc", "other"),
    "issuer_ownership": ("government", "private"),
    "security": ("secured", "unsecured"),
    "listing": ("listed", "unlisted"),
}
# Optional facts-file keys, checked by analyze/ratings.py, analyze/history.py and
# analyze/defaults.py, analyze/signals.py, analyze/financials.py, analyze/purpose.py and
# analyze/news.py (news, news_names), analyze/stated_warnings.py, analyze/issuer_filings.py and
# analyze/group.py (group_entities, group_entities_checked, and group_lists and
# group_parent_checked through analyze/group_lists.py), analyze/earlier_bonds.py
# (earlier_bonds, earlier_bonds_complete, earlier_bonds_checked), analyze/exchange_ratings.py and
# analyze/searches.py.
RATING_KEYS = {"rating_pages", "ratings", "rating_history", "defaults", "trust_signals",
               "stated_warnings", "issuer_filings", "issuer_filings_checked", "financials",
               "issue_purpose", "news", "news_names", "group_entities",
               "group_entities_checked", "group_lists", "group_parent_checked", "earlier_bonds",
               "earlier_bonds_complete", "earlier_bonds_checked", "exchange_ratings",
               "searches"}
COMPANY_ONLY_FIELDS = ("issuer_business", "issuer_ownership")
# The Reader name of each Bond fact, in the order the report shows them.
FACT_LABELS = {"issuer_name": "Issuer name", "issuer_type": "Issuer type",
               "issuer_business": "Issuer business", "issuer_ownership": "Issuer ownership",
               "coupon": "Coupon", "maturity": "Maturity date", "security": "Security",
               "listing": "Listing", "issue_size": "Issue size"}
# What a Bond fact means, in one plain line (the report shows it under the fact).
FACT_MEANINGS = {
    "coupon": "The coupon is the interest rate the Bond pays.",
    "maturity": "The maturity date is when the Bond is due to be repaid.",
    "security": "A secured Bond has assets set aside to back it; an unsecured Bond has none.",
    "listing": "A listed Bond is traded on an exchange; an unlisted one is not.",
    "issue_size": "The issue size is the total money the Bond issue raises."}
# issuer_business values that decide the Issuer type by themselves.
FINANCIAL_TYPES = {"nbfc": "NBFC", "hfc": "HFC", "bank": "bank"}
# For any other business, issuer_ownership decides.
COMPANY_TYPES = {"government": "PSU", "private": "normal company"}
# Words that say only what legal form a name has, and so are ignored when comparing names.
# "Private" is kept: a Private Limited and a Limited can be different companies.
FILLER_WORDS = {"limited", "ltd", "the"}


class InvalidIsin(Exception):
    pass


class UnknownIsin(Exception):
    pass


FactsError = facts.FactsError  # the facts file is checked in analyze/facts.py


def _describe_values(name):
    if name in CHOICES:
        return ", ".join(CHOICES[name])
    return "YYYY-MM-DD or perpetual" if name == "maturity" else "text"


def _still_to_find(isin, fields):
    wanted = [name for name in FACT_FIELDS
              if fields[name]["status"] == "not_checked"
              and not (_is_government_isin(isin) and name in COMPANY_ONLY_FIELDS)]
    if not wanted:
        return None
    return (
        "Still to check: {}. Read them on NSDL India Bond Info "
        "(https://www.indiabondinfo.nsdl.com, search by ISIN), in your own "
        "browser. Never accept terms, cookie banners or sign-ins for the Reader: if a page asks "
        "for one, stop and ask the Reader to open it themselves, or leave the field "
        "not_checked. Do not use CDSL: its bond search is behind a CAPTCHA. If the page cannot be opened or the search is rejected, find the fact by web "
        "search on NSE, BSE or a rating agency's own page about this ISIN. Never use a "
        "bond-selling or any other website. If two sources disagree, or NSDL could "
        "not be read and no fallback has the fact, leave the field not_checked and "
        "carry on with the rest. If the Reader pastes NSDL "
        "page text unasked, you may use it, with the page address and the date viewed; "
        "say in the quote that it was pasted by the Reader. Never bypass a "
        "CAPTCHA, login, "
        "block or certificate warning. Pass the results, with those already found, "
        'with --found PATH, a JSON file {{"isin": ..., "fields": {{name: field}}}}. Each field '
        "has status agent_found (with value, source_url, fetched_at, quote: the exact words from the page, no paraphrase, at most 300 characters), not_found (value "
        "null, with source_url and fetched_at) or not_checked (all null). Use not_found only "
        "after reading NSDL and finding nothing there; an NSE, BSE or agency page "
        "without it is not_checked, and so is a blocked, unreachable, login or CAPTCHA page.".format(
            "; ".join("{} ({})".format(name, _describe_values(name)) for name in wanted)))


def _value_ok(name, value):
    if not isinstance(value, str):
        return False
    if name in CHOICES:
        return value in CHOICES[name]
    if name == "maturity":
        return value == "perpetual" or clock.is_date(value)
    return True  # other text; the bundle contract has already refused blank text


def _check_fact(name, field, run_day):
    if name not in FACT_FIELDS:
        raise FactsError("The facts file has {!r}, which is not a field the agent may give. "
                         "Allowed: {}.".format(name, ", ".join(FACT_FIELDS)))
    where = "The facts file field {!r}".format(name)

    def refuse_value(value):
        if not _value_ok(name, value):
            return "{}: value {!r} is not allowed. Give {}.".format(
                where, value, _describe_values(name))

    # A page that does not mention a Bond is no proof that the Bond or the fact is absent.
    sources = {
        "not_found": facts.site(where, facts.DEPOSITORIES, "{where}: not_found needs a page of "
                                "NSDL, got {url!r}. Otherwise give not_checked."),
        "agent_found": facts.site(where, BOND_FACT_HOSTS, "{where}: source_url must be a page "
                                  "of NSDL, NSE or BSE, or a rating agency ({hosts}), "
                                  "got {url!r}.")}
    facts.check_field(name, field, where, sources, run_day, contract_where="The facts file",
                      value=refuse_value)


def _given_fields(isin, found, run_day, problems):
    if found is None:
        return {}
    shape = (isinstance(found, dict) and {"isin", "fields"} <= set(found)
             and isinstance(found["isin"], str) and isinstance(found["fields"], dict))
    if not (shape and set(found) <= {"isin", "fields"} | RATING_KEYS):
        problem = ('The facts file must be {"isin": "...", "fields": {...}} and nothing '
                         'else but the optional "rating_pages", "ratings", "rating_history", "defaults", '
                         '"trust_signals", "stated_warnings", "issuer_filings", "issuer_filings_checked", '
                         '"group_entities", "group_entities_checked", "group_lists", '
                         '"group_parent_checked", '
                         '"earlier_bonds", "earlier_bonds_complete", "earlier_bonds_checked", '
                         '"financials", "issue_purpose", "news", "news_names", '
                         '"exchange_ratings" and "searches": '
                         '"isin" is text and "fields" is an object.')
        if not shape:  # nothing else in it can be read
            raise FactsError(problem)
        problems.found.append(problem)
    if found["isin"].strip().upper() != isin:
        raise FactsError("The facts file is for ISIN {!r}, but you asked for {}.".format(
            found["isin"], isin))
    given = {}
    for name, field in found["fields"].items():
        before = len(problems.found)
        problems.attempt(_check_fact, name, field, run_day)
        if len(problems.found) == before:
            given[name] = field
        elif name in FACT_FIELDS:
            problems.broken.add(name)
            value = field.get("value") if isinstance(field, dict) else None
            readable = (isinstance(value, str) and value.strip() if name == "issuer_name"
                        else name in CHOICES and value in CHOICES[name])
            if readable:
                problems.assumed[name] = {"value": value, "source_url": None,
                                          "fetched_at": None, "status": "agent_found"}
    return given


def _not_checked():
    return {"value": None, "source_url": None, "fetched_at": None, "status": "not_checked"}


def _check_digit_ok(isin):
    """ISIN check: letters become 10..35, then the Luhn test over all the digits."""
    digits = "".join(str(int(char, 36)) for char in isin)
    total = 0
    for position, digit in enumerate(reversed(digits)):
        doubled = int(digit) * (2 if position % 2 else 1)
        total += doubled // 10 + doubled % 10
    return total % 10 == 0


def normalise_isin(text):
    isin = text.strip()
    # ASCII is checked before upper-casing, which would turn some other letters into A-Z.
    if not isin.isascii() or not SHAPE.fullmatch(isin.upper()):
        raise InvalidIsin(
            "{!r} is not a valid ISIN: an Indian ISIN is 12 letters and digits "
            "starting with IN.".format(isin))
    isin = isin.upper()
    if not _check_digit_ok(isin):
        raise InvalidIsin("{} is not a valid ISIN: the check digit is wrong.".format(isin))
    # Characters 8 and 9 are the security type; 01 is equity shares.
    if isin[2] == "E" and isin[7:9] == "01":
        raise InvalidIsin("{} is not a Bond: it is the ISIN of a company share.".format(isin))
    if isin[2] != "E" and isin[2] not in GOVERNMENT_CODES:
        raise InvalidIsin(
            "{} is not a Bond this tool handles. It handles company bonds (INE), central "
            "government securities and State Development Loans.".format(isin))
    return isin


def _is_government_isin(isin):
    return isin[2] in GOVERNMENT_CODES


def load_found(path):
    try:
        with open(path, encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError, RecursionError) as error:
        raise FactsError("Cannot read the facts file {}: {}".format(path, error))
    if found is None:  # a file saying null must not count as "no facts given"
        raise FactsError("The facts file {} holds only null; "
                         'it needs "isin" and "fields".'.format(path))
    return found


def _issuer_type(isin, fields):
    if _is_government_isin(isin):
        name = fields["issuer_name"]
        if name["status"] == "agent_found":
            return dict(name, value="Government")
        return _not_checked()
    business = fields["issuer_business"]
    if business["value"] in FINANCIAL_TYPES:
        return dict(business, value=FINANCIAL_TYPES[business["value"]])
    ownership = fields["issuer_ownership"]
    if business["value"] == "other" and ownership["value"] in COMPANY_TYPES:
        return dict(ownership, value=COMPANY_TYPES[ownership["value"]])
    return _not_checked()


def name_words(name):
    text = unicodedata.normalize("NFC", name).casefold().replace("&", " and ")
    # Punctuation, symbols, spaces and control characters separate words.
    text = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in text)
    return ["private" if word == "pvt" else word for word in text.split()
            if word not in FILLER_WORDS]


def assumed_fields(isin, fields, assumed):
    """The fields to judge other facts by: fields, with what a faulty fact said (assumed)."""
    if not assumed:
        return fields
    with_assumed = dict(fields, **assumed)
    with_assumed["issuer_type"] = _issuer_type(isin, with_assumed)
    return with_assumed


def resolve(isin, issuer, found, run_day, problems=None):
    """Return (normalised ISIN, bundle fields, warnings, notes, name_mismatch). run_day is the
    run day: a fetched_at after it (clock.last_day) is refused. name_mismatch is
    None, or {"given", "found"} when the issuer name the Reader gave differs from the one found
    (a Name mismatch: also a warning sentence for the Reader). problems (facts.Problems) keeps
    the faults of the facts for the caller, a faulty fact then being not_checked; without it
    they are raised here."""
    isin = normalise_isin(isin)
    own = problems is None
    problems = facts.Problems() if own else problems
    given = _given_fields(isin, found, run_day, problems)
    if own:
        problems.finish()
    fields = {name: given.get(name, _not_checked()) for name in FACT_FIELDS}
    name = fields["issuer_name"]
    if name["status"] == "not_found":
        problems.finish()
        raise UnknownIsin("No Bond was found for ISIN {}. Checked: {}".format(
            isin, name["source_url"]))
    fields["issuer_type"] = _issuer_type(isin, fields)
    warnings, notes, mismatch = [], [], None
    if _is_government_isin(isin):
        notes.append("This is a government Bond, so company-style credit analysis does not apply.")
    if issuer is not None and name["status"] == "agent_found":
        given_words = name_words(issuer)
        if not given_words or given_words != name_words(name["value"]):
            mismatch = {"given": issuer, "found": name["value"]}
            warnings.append(
                "Name mismatch: you gave the issuer name {!r}, but the issuer name found for "
                "this ISIN is {!r}. Please check that this is the Bond you mean.".format(
                    issuer, name["value"]))
    if name["status"] == "not_checked" and issuer is not None:
        notes.append("The issuer name you gave, {!r}, could not be checked: the issuer for "
                     "this ISIN has not been found yet.".format(issuer))
    still_to_find = _still_to_find(isin, fields)
    if still_to_find:
        notes.append(still_to_find)
    return isin, fields, warnings, notes, mismatch


def is_government(fields):
    """True when the bundle fields state the Issuer type as Government (credit analysis does not
    apply). The one test every part of the skill uses on a bundle."""
    kind = fields.get("issuer_type")
    return (isinstance(kind, dict) and kind.get("status") in bundle.HAS_VALUE
            and kind["value"] == "Government")


def parts(fields):
    """The Bond facts as parts (analyze/part.py), in FACT_LABELS order; a fact the fields do not
    hold has no part. For a Government Issuer the company-only facts are never asked for, so
    they do not apply."""
    government = is_government(fields)
    return [part.of_field(name, label, fields[name],
                          applies=not (government and name in COMPANY_ONLY_FIELDS))
            for name, label in FACT_LABELS.items() if name in fields]
