"""Ratings: the Rating of one Bond from each rating agency.

Acuite and Infomerics are read by script (parse/acuite.py, parse/infomerics.py) from the press
release the agent found. The other agencies are read by the agent from public pages found by
normal web search (ADR 0001) and checked here: check_ratings (the facts file's rating_pages and
ratings) and check_rating_history (its rating_history, which analyze/history.py reads), with
one_action_word, the one reading of a published action word.
"""

import json
import re
import urllib.parse

import clock
from analyze import agencies, facts, rating_reader, resolve
from analyze.rating_fields import (HISTORY_FIELDS, MAX_ITEM_CHARS, MAX_ITEMS, RATING_FIELDS,
                                   REASON_FIELDS)
from parse import acuite, infomerics

VALUE_FORMS = {
    "rating": 'the symbol exactly as published, for example "CRISIL AA+"',
    "as_published": "the whole rating text as published",
    "outlook": "Stable, Positive, Negative or Developing, as published",
    "watch": "the watch wording as published, if any",
    "rating_date": "YYYY-MM-DD, the date of the rating action",
    "instrument": "the instrument the Rating is for, as published",
    "rationale_url": "the web address of the agency page that has the rationale",
}
LIST_FORM = "a list of 1 to {} texts of at most {} characters each, ".format(MAX_ITEMS,
                                                                         MAX_ITEM_CHARS)
VALUE_FORMS.update(
    strengths=LIST_FORM + "the agency's strength headings as published, never paragraphs",
    weaknesses=LIST_FORM + "the agency's weakness headings as published, never paragraphs",
    key_figures=LIST_FORM + "figure rows as published, the first naming the basis, unit and "
    "dates, never paragraphs")


# --- the agent's Rating facts: rating_pages, ratings and rating_history --------------------------
# The checks the facts file's Ratings meet on top of the Agent-found checker (analyze/facts.py):
# which agencies and fields the agent may give, each value in its form (VALUE_FORMS), and each
# page on the agency's own site. analyze/history.py reads the rating history they let through.

_TEXT_FIELDS = ("rating", "as_published", "outlook", "watch", "instrument", "action")
_ACTION_WORD = re.compile(r"\b(?:assigned|reaffirmed|upgraded|downgraded|withdrawn)\b"
                          r"|\bissuer\s+not\s+cooperating\b", re.I)


def _is_short_list(items):
    return (isinstance(items, list) and 1 <= len(items) <= MAX_ITEMS
            and all(isinstance(item, str) and item.strip() and len(item) <= MAX_ITEM_CHARS
                    for item in items))


def _check_rating_field(agency, names, name, field, where, run_day):
    """Check one field the agent gave for an agency; names are the fields allowed here."""
    if name not in names:
        raise facts.FactsError("{} is not a field the agent may give. Allowed: {}.".format(
            where, ", ".join(names)))
    script = agency in agencies.script_keys()
    hosts = agencies.cite_hosts(agency) or agencies.domains(agency)
    if script:
        rule = facts.site(where, hosts, "{where}: source_url must be a page of {first} itself, "
                          "the page you read on {first}, got {url!r}.", exact=True)

        def refuse(status):
            if status != "not_found":
                return ("{}: status {!r} is refused, because the script reads {}. Give "
                        "rating_pages.{} (the press release address); under ratings only "
                        "not_found is allowed.".format(where, status, agency, agency))
    else:
        refuse = None
        rule = facts.site(where, hosts, "{where}: source_url must be a page of " + agency
                          + " ({hosts}), got {url!r}.")

    def refuse_value(value):
        if name in _TEXT_FIELDS and not (isinstance(value, str) and value.strip()):
            return "{}: value must be text, got {!r}.".format(where, value)
        if name in REASON_FIELDS and not _is_short_list(value):
            return ("{}: value must be a list of 1 to {} non-empty texts of at most {} "
                    "characters each.".format(where, MAX_ITEMS, MAX_ITEM_CHARS))
        if name == "rating_date" and not clock.is_date(value):
            return "{}: value {!r} is not a date. Give YYYY-MM-DD.".format(where, value)
        if name == "rationale_url" and not (isinstance(value, str)
                                            and facts.on_sites(value, hosts)):
            return "{}: value {!r} must be a page of {} ({}).".format(
                where, value, agency, ", ".join(hosts))

    facts.check_field(name, field, where, {"agent_found": rule, "not_found": rule}, run_day,
                      refuse=refuse, value=refuse_value)


def check_ratings(given, run_day):
    """Check the facts file's rating_pages and ratings. Return the agent's fields by agency. A
    fetched_at after the run day (clock.last_day) is refused."""
    given = given or {}
    pages = given.get("rating_pages", {})
    if not isinstance(pages, dict):
        raise facts.FactsError('The facts file "rating_pages" must be an object: agency to URL.')
    def check_page(one):
        agency, url = one
        if agency not in agencies.script_keys():
            raise facts.FactsError(
                "The facts file rating_pages has {!r}; only {} can be given a page address."
                .format(agency, ", ".join(agencies.script_keys())))
        if not (isinstance(url, str) or (
                isinstance(url, list) and url and all(isinstance(item, str) for item in url))):
            raise facts.FactsError(
                "The facts file rating_pages.{} must be a URL (text) or a non-empty list of "
                "URLs (text).".format(agency))

    problems = facts.Problems()
    problems.attempt(facts.each, pages.items(), check_page)
    by_agent = given.get("ratings", {})
    if not isinstance(by_agent, dict):
        raise facts.FactsError('The facts file "ratings" must be an object: agency to fields.')

    def check_agency(one):
        agency, fields = one
        if agency in agencies.script_keys() and agency in pages:
            raise facts.FactsError(
                "The facts file has both rating_pages.{0} and ratings.{0}, which contradict "
                "each other. Give rating_pages.{0} if {0} rates the Issuer, else ratings.{0} "
                "with every field not_found.".format(agency))
        if agency not in agencies.all_keys():
            raise facts.FactsError("The facts file ratings has {!r}, which is not an agency "
                             "the agent may give. Allowed: {}.".format(
                                 agency, ", ".join(agencies.agent_keys())))
        if not isinstance(fields, dict):
            raise facts.FactsError("The facts file ratings.{} must be an object: field name "
                             "to field.".format(agency))
        # One problem for a script agency (its fields are all the same one fact: not_found);
        # one for each field of an agency the agent reads.
        def check_one(item):
            name, field = item
            _check_rating_field(agency, RATING_FIELDS, name, field,
                                "The facts file ratings.{}.{}".format(agency, name), run_day)

        if agency in agencies.script_keys():
            for item in fields.items():
                check_one(item)
        else:
            facts.each(fields.items(), check_one)
        if agency in agencies.script_keys() and fields:
            lacking = [name for name in RATING_FIELDS if name not in fields]
            if lacking:
                raise facts.FactsError(
                    "The facts file ratings.{} must give every field as not_found; missing: "
                    "{}. Every one of {} is {{\"value\": null, \"status\": \"not_found\", "
                    "\"source_url\": the agency's page you read, \"fetched_at\": the day}}."
                    .format(agency, ", ".join(lacking), ", ".join(RATING_FIELDS)))

    problems.attempt(facts.each, by_agent.items(), check_agency)
    problems.finish()
    return by_agent


def one_action_word(text):
    """The one known action word in text as published, or None (none, or two different)."""
    words = {" ".join(m.group(0).lower().split()): " ".join(m.group(0).split())
             for m in _ACTION_WORD.finditer(text or "")}
    return next(iter(words.values())) if len(words) == 1 else None


def _is_agent_found(field):
    return isinstance(field, dict) and field.get("status") == "agent_found"


# An outlook or watch after a slash, as rating history tables print it ("CRISIL BBB+/Watch
# Negative"). Such text is never read as a Rating (no guess): the agent gives the symbol alone.
_AFTER_SLASH = re.compile(r"^(?P<symbol>[^/]+?)\s*/\s*(?:credit\s+)?(?:watch|outlook|stable|"
                          r"positive|negative|developing)\b", re.I)


def _check_history_rating(row, where):
    """Refuse a stated rating the reader cannot read when it holds more than the symbol: an
    outlook or watch after a slash, or (in a row with no action) an action word the source
    states, which belongs in action. Other unread text stays unread, as everywhere."""
    if not _is_agent_found(row.get("rating")):
        return
    text = row["rating"]["value"]
    if rating_reader.read(text, None) is not None or rating_reader.is_plain_d(text):
        return
    word = None if _is_agent_found(row.get("action")) else one_action_word(text)
    if word is not None:
        raise facts.FactsError(
            "{}.rating: value {!r} holds the action word {!r}. Give it in action, as published, "
            "and only the Rating symbol in rating (leave rating out when the source states no "
            "symbol for this action).".format(where, text, word))
    after = _AFTER_SLASH.match(text)
    if after and rating_reader.read(after.group("symbol"), None) is not None:
        raise facts.FactsError(
            "{}.rating: value {!r} holds more than the Rating symbol. Give only the symbol as "
            "published (here {!r}) in rating; the outlook or watch words stay in the quote, as "
            "published.".format(where, text, after.group("symbol")))


def check_rating_history(given, run_day):
    """Check the facts file's rating_history. Return {agency: [row, ...]} (a row: field name to
    field), each row's action cut down to its one action word. Every row needs an agent_found
    rating_date. The action may be left out (or given not_found or not_checked) when the source,
    such as an agency's rating history table, states no action word; such a row needs an
    agent_found rating and comes back with no action field. A rating_date or fetched_at after
    the run day (clock.last_day) is refused."""
    raw = (given or {}).get("rating_history", {})
    if not isinstance(raw, dict):
        raise facts.FactsError('The facts file "rating_history" must be an object: agency to a '
                         'list of Rating actions.')
    def check_agency(one):
        agency, rows = one
        if agency in agencies.script_keys():
            raise facts.FactsError(
                "The facts file rating_history has {0!r}, but the script reads {0} from its press "
                "release pages. Give every {0} press release as a list in rating_pages.{0}."
                .format(agency))
        if agency not in agencies.agent_keys():
            raise facts.FactsError(
                "The facts file rating_history has {!r}, which is not an agency the agent may "
                "give. Allowed: {}.".format(agency, ", ".join(agencies.agent_keys())))
        if not isinstance(rows, list):
            raise facts.FactsError("The facts file rating_history.{} must be a list of Rating "
                             "actions (an empty list if there are no older ones)."
                             .format(agency))
        def check_row(at_row):
            at, row = at_row
            where = "The facts file rating_history.{}[{}]".format(agency, at)
            if not isinstance(row, dict):
                raise facts.FactsError("{} must be an object: field name to field.".format(where))
            for name, field in row.items():
                _check_rating_field(agency, HISTORY_FIELDS, name, field,
                                    "{}.{}".format(where, name), run_day)
            if not _is_agent_found(row.get("rating_date")):
                raise facts.FactsError(
                    "{}.rating_date must be given with status agent_found: a Rating action with "
                    "no stated date cannot be placed on the timeline.".format(where))
            if _is_agent_found(row.get("action")):
                word = one_action_word(row["action"]["value"])
                if word is None:
                    raise facts.FactsError(
                        "{}.action: value {!r} must hold exactly one of: assigned, reaffirmed, "
                        "upgraded, downgraded, withdrawn, Issuer Not Cooperating.".format(
                            where, row["action"]["value"]))
                row["action"] = dict(row["action"], value=word)
            else:
                # The source (an agency's rating history table, say) states no action word: the
                # row stands on its stated Rating, and no action word is ever worked out for it.
                row.pop("action", None)
                if not _is_agent_found(row.get("rating")):
                    raise facts.FactsError(
                        "{} states neither an action word nor a Rating, so it cannot be placed "
                        "on the timeline. Give rating (the symbol as published) with status "
                        "agent_found, and action only when the source states one.".format(where))
            _check_history_rating(row, where)
            if row["rating_date"]["value"] > clock.last_day(run_day):
                raise facts.FactsError(
                    "{}.rating_date: {} is {}. Give the date of the action.".format(
                        where, row["rating_date"]["value"], clock.after_words(run_day)))

        facts.each(enumerate(rows), check_row)

    facts.each(raw.items(), check_agency)
    return raw

COMPANY_SEARCH = "https://connect.acuite.in/company-search?query="


def _empty(status, url=None, fetched_at=None):
    return {name: {"value": None, "source_url": url, "fetched_at": fetched_at, "status": status}
            for name in RATING_FIELDS}


def _page_urls(given, agency):
    """The press release addresses the agent gave for the agency, once each, in order."""
    urls = ((given or {}).get("rating_pages") or {}).get(agency)
    if urls is None:
        return []
    return list(dict.fromkeys([urls] if isinstance(urls, str) else urls))


def _collect_script(agency, isin, issuer_name, given, fetcher, run_day):
    """Read the agency's Rating from the press release page(s) the agent passed.

    Return (fields of the current Rating, notes, fields of every press release page that is an
    action on the timeline, warnings for the Reader). With several pages the current Rating is the ok page with the
    newest rating_date (a tie: the first given); if no page is ok, the first page decides, as
    with one page. A page that shows the Rating withdrawn or ended, dated the same day or later
    than every ok page, means no older page is stated as current. Such a page is an action of its
    own when its date is read.
    """
    urls = _page_urls(given, agency)
    if not urls:
        if agency == "acuite":
            fields, notes = _find_press_release(isin, issuer_name, fetcher)
            return fields, notes, [], []
        return _empty("not_checked"), [_infomerics_search_step(isin)], [], []
    reads = [_read_page(agency, url, isin, issuer_name, fetcher, len(urls) == 1, run_day)
             for url in urls]
    notes = [note for _, page_notes, _ in reads for note in page_notes]
    ok = [fields for fields, _, _ in reads if fields["rating"]["status"] == "ok"]
    current = reads[0][0]
    for fields in ok:
        if current["rating"]["status"] != "ok" or (
                fields["rating_date"]["value"] or "") > (current["rating_date"]["value"] or ""):
            current = fields
    ended = [(fields, action) for fields, _, action in reads if action is not None]
    dated = [(action["rating_date"]["value"], fields, action) for fields, action in ended
             if action.get("rating_date")]
    for fields, action in ended:
        if not action.get("rating_date") and ok:
            notes.append("The date of the {} page {} could not be read, so the {} Rating of the "
                         "other page(s) may not be current.".format(
                             agencies.note_name(agency), action["rationale_url"]["value"],
                             agencies.note_name(agency)))
    if ok and dated:
        newest_end = max(dated, key=lambda item: item[0])
        if newest_end[0] >= current["rating_date"]["value"]:
            current = newest_end[1]
            notes.append(
                "The {0} page {1} (dated {2}) shows the Rating withdrawn or ended, and it is "
                "not older than the {0} page {3}; so the older Rating is not stated as "
                "current.".format(agencies.note_name(agency), newest_end[2]["rationale_url"]["value"],
                                  newest_end[0], _newest_url(ok)))
    actions = ok + [action for _, action in ended if action.get("rating_date")]
    return current, notes, actions, _unread_warnings(agency, urls, reads, current)


def _unread_warnings(agency, urls, reads, current):
    """Warn when several pages were given and a page other than the current one gave no Rating.

    A page that shows the Rating withdrawn on a readable date older than the current one does not
    count: it is not newer. Any other page that is not ok may be a newer Rating.
    """
    if len(urls) < 2 or current["rating"]["status"] != "ok":
        return []
    unread = [url for url, (fields, _, action) in zip(urls, reads)
              if fields is not current and fields["rating"]["status"] != "ok"
              and not (action is not None and action.get("rating_date")
                       and action["rating_date"]["value"] < current["rating_date"]["value"])]
    if not unread:
        return []
    return ["The {0} Rating comes from the newest {0} press release that could be read. "
            "{1} could not be read or checked, so this Rating may not be the current one. "
            "Check the latest Rating on {0}'s website.".format(
                agencies.display_name(agency), ", ".join(unread))]


def _newest_url(ok_pages):
    """The address of the newest ok page."""
    return max(ok_pages, key=lambda f: f["rating_date"]["value"] or "")["rating"]["source_url"]


def _read_page(agency, page_url, isin, issuer_name, fetcher, alone, run_day):
    """Read one press release page. Return (fields, notes, ended).

    alone: it is the only page given. ended is None, or the action fields (action when the page
    says withdrawn, rating_date when its date is read, rationale_url) of a page that shows the
    Rating withdrawn, suspended or ended.
    """
    notes = []
    name = agencies.note_name(agency)
    result = fetcher.get(agency, page_url)
    if result.status != "ok":
        notes.append(
            "{0} page {1} was not read ({2}), so the {0} Rating is not checked.".format(
                name, page_url, result.reason) if alone else
            "{0} page {1} was not read ({2}); it is left out of the {0} rating history.".format(
                name, page_url, result.reason))
        return _empty("not_checked"), notes, None
    if agency == "acuite":
        parser, body = acuite, result.body.decode("utf-8", "replace")
    else:
        parser, body = infomerics, result.body
    fields = parser.parse_press_release(body, isin, result.url, result.fetched_at)
    if fields["rating"]["status"] == "not_found":
        company = parser.page_company(body)
        if (issuer_name["status"] == "agent_found" and company
                and resolve.name_words(company) == resolve.name_words(issuer_name["value"])):
            notes.append("The {0} page {1} has no row for {2}. Check that it is the latest "
                         "{0} press release for the Issuer.".format(name, result.url, isin))
        else:
            notes.append(
                "The {0} page {1} has no row for {2} and is for {3!r}; the Issuer is {4}. So it "
                "cannot show that {0} has no Rating for this Bond: the {0} Rating is not "
                "checked. Find the Issuer's latest {0} press release.".format(
                    name, result.url, isin, company,
                    repr(issuer_name["value"]) if issuer_name["status"] == "agent_found"
                    else "not yet known"))
            return _empty("not_checked"), notes, None
    if (fields["rating"]["status"] == "ok"
            and fields["rating_date"]["value"] > clock.last_day(run_day)):
        notes.append("The {} page {} is dated {}, which is {}, so it is not read: the "
                     "date may be wrong.".format(name, result.url, fields["rating_date"]["value"],
                                                 clock.after_words(run_day)))
        return _empty("error", result.url, result.fetched_at), notes, None
    ended = None
    if (fields["rating"]["status"] == "error" and agency == "infomerics"
            and infomerics.reports_ended(body, isin)):
        ended = _ended(agency, body, result, False, run_day)
        notes.append("The Infomerics page {} reports the instrument of {} as repaid or its Rating "
                     "is being withdrawn; it is not a current Rating, so it is not stated."
                     .format(result.url, isin))
    elif fields["rating"]["status"] == "error":
        cell = parser.rating_cell(body, isin)
        if cell is not None and any(word in cell.lower() for word in ("withdrawn", "suspended")):
            ended = _ended(agency, body, result, "withdrawn" in cell.lower(), run_day)
            notes.append("The {} page {} shows the Rating for {} as {}; it is not a current "
                         "Rating, so it is not stated.".format(
                             name, result.url, isin,
                             cell if len(cell) <= 120 else cell[:120] + "..."))
        else:
            notes.append("The {0} page {1} could not be read for {2} (layout or rating text "
                         "not recognised); the {0} Rating is not stated.".format(
                             name, result.url, isin))
    return fields, notes, ended


def _ended(agency, body, result, withdrawn, run_day):
    """The action fields of a page that shows the Rating withdrawn or ended (see _read_page)."""
    day = acuite.page_date(body, result.url) if agency == "acuite" else infomerics.page_date(body)
    given = {"rationale_url": result.url}
    if day and not day > clock.last_day(run_day):
        given["rating_date"] = day
    if withdrawn:
        given["action"] = "Withdrawn"
    return {name: {"value": value, "source_url": result.url, "fetched_at": result.fetched_at,
                   "status": "ok"} for name, value in given.items()}


def _infomerics_search_step(isin):
    """The scripts have no Infomerics search; its press releases are PDFs."""
    return (
        "Infomerics Rating not checked. Web-search \"{} Infomerics\" and pass the address of the "
        "newest press release PDF on infomerics.com as rating_pages.infomerics in the facts "
        "file; the script reads it. If you find older ones, pass ALL the press releases you "
        "find for this Bond as a list: the older ones make the rating history and the newest "
        "is the current Rating. A web search that finds nothing is not evidence of no "
        "Rating: leave Infomerics not_checked. Use not_found only after reading Infomerics' own "
        "pages: then pass ratings.infomerics with every field not_found (value null, "
        "source_url on infomerics.com, fetched_at).".format(isin))


def _company_names(body):
    """The company names in a company-search reply, or None if it is not the expected list."""
    try:
        companies = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not (isinstance(companies, list) and all(
            isinstance(c, dict) and isinstance(c.get("Company_Name"), str) for c in companies)):
        return None
    return [c["Company_Name"] for c in companies]


NEWEST_PAGE = (" Acuite keeps old press releases online: pass ALL the press releases you find "
               "for this Bond as a list in rating_pages.acuite; the script puts the older ones "
               "on the rating history and takes the newest as the current Rating.")


def _isin_search_step(isin):
    """Acuite's own search finds names only, but its press releases list ISINs."""
    return (" Also do a web search for {} Acuite: a press release that lists this ISIN may "
            "be found even when the name search misses it. A web search that finds nothing is "
            "not evidence of no Rating: leave Acuite not_checked. Use not_found only after "
            "reading an Acuite page that lists the Issuer's ratings and the Bond is absent."
            .format(isin))


def _find_press_release(isin, issuer_name, fetcher):
    if issuer_name["status"] != "agent_found":
        return _empty("not_checked"), []
    words = resolve.name_words(issuer_name["value"])
    if not words:
        return _empty("not_checked"), [
            "The Issuer name {!r} has no word to search Acuite with, so the Acuite Rating is "
            "not checked.{}".format(issuer_name["value"], _isin_search_step(isin))]
    url = COMPANY_SEARCH + urllib.parse.quote(" ".join(words), safe="")
    result = fetcher.get("acuite", url)
    if result.status != "ok":
        return _empty("not_checked"), [
            "The Acuite company search ({}) was not read ({}), so the Acuite Rating is not "
            "checked.{}".format(url, result.reason, _isin_search_step(isin))]
    names = _company_names(result.body)
    if names is None:
        return _empty("error", url, result.fetched_at), [
            "Acuite's company search gave an unexpected reply; the Acuite Rating is not "
            "stated.{}".format(_isin_search_step(isin))]
    if not names:
        # Not "not_found": the search may miss a name written another way (Pvt Ltd, a rename).
        return _empty("not_checked"), [
            "Acuite's company search found no company named {}. Check by web search "
            "(connect.acuite.in) whether Acuite rates the Issuer. If it does, pass its latest "
            "press release as rating_pages.acuite.{} If you read Acuite's pages and it has no "
            "Rating for this Issuer, pass ratings.acuite with every field not_found (value "
            "null, source_url on connect.acuite.in, fetched_at).{}".format(
                issuer_name["value"], NEWEST_PAGE, _isin_search_step(isin))]
    wanted = words
    for name in names:
        if resolve.name_words(name) == wanted:
            return _empty("not_checked"), [
                "Acuite rates {}. Find its latest press release on connect.acuite.in (pages "
                "look like https://connect.acuite.in/fcompany-details/<NAME>/<date>) by web "
                "search and pass the URL as rating_pages.acuite in the facts file; the script "
                "reads it.".format(name) + NEWEST_PAGE]
    return _empty("not_checked"), [
        "Acuite lists these companies for the name {!r}: {}. None has exactly the Issuer's name. "
        "Check whether one of them is the Issuer; if so, find its latest press release on "
        "connect.acuite.in by web search and pass the URL as rating_pages.acuite in the facts "
        "file.{}{}".format(issuer_name["value"], "; ".join(names), NEWEST_PAGE,
                          _isin_search_step(isin))]


def _agent_note(isin, missing):
    forms = "; ".join("{}: {}".format(name, VALUE_FORMS[name]) for name in RATING_FIELDS)
    return (
        "Ratings still not checked for: {}. For each, search the web for that agency's current "
        "Rating of {} (or of the Issuer's instrument that covers it). Read only pages open to "
        "everyone, found by normal web search, one page at a time; never bypass a CAPTCHA, login or "
        "block. Pass the results in the facts file under \"ratings\": {{agency: {{field name: "
        "field}}}}. Each field has status agent_found (with value, source_url on that agency's "
        "own website, fetched_at (the date you read it) and quote: a sentence or two, the exact words "
        "from the page with no paraphrase, at most 300 characters), not_found (value null, with source_url and fetched_at) "
        "or not_checked (all null). Give the Rating exactly as published. Use not_found only "
        "when you read the agency's page and it has no such Rating; a blocked or unreachable "
        "page is not_checked. Give each agency's strengths, weaknesses and key_figures only "
        "under its own name; never merge agencies. Field names and values: {}.".format(
            ", ".join(missing), isin, forms))


def collect_all(isin, issuer_name_field, given, fetcher, run_day):
    """Return ({agency: {field name: field}}, {agency: fields of each press release page that is
    an action}, notes for the agent, warnings for the Reader). run_day is the run day: a page
    dated after it (clock.last_day) is not read.

    Raises facts.FactsError when the facts file's rating_pages or ratings are not valid.
    """
    by_agent = check_ratings(given, run_day)
    result, pages, notes, warnings = {}, {}, [], []
    for agency in agencies.script_keys():
        if by_agent.get(agency):  # the agent read its pages and found no Rating (all not_found)
            result[agency] = {name: by_agent[agency][name] for name in RATING_FIELDS}
            continue
        result[agency], agency_notes, pages[agency], agency_warnings = _collect_script(
            agency, isin, issuer_name_field, given, fetcher, run_day)
        notes += agency_notes
        warnings += agency_warnings
    missing = []
    for agency in agencies.agent_keys():
        result[agency] = {name: by_agent.get(agency, {}).get(name, _empty("not_checked")[name])
                          for name in RATING_FIELDS}
        if all(field["status"] == "not_checked" for field in result[agency].values()):
            missing.append(agency)
    if missing:
        notes.append(_agent_note(isin, missing))
    return result, pages, notes, warnings


def collect(isin, issuer_name_field, given, fetcher, run_day):
    """Return ({agency: {field name: field}}, notes for the agent). See collect_all."""
    result, _, notes, _ = collect_all(isin, issuer_name_field, given, fetcher, run_day)
    return result, notes


STATED = ("ok", "agent_found")


def _age(fields, run_day):
    """The age (clock.AGES) of an agency's stated Rating on the run day, or None when no Rating
    is stated (its age does not matter). A Rating with no stated date is undated."""
    if (fields.get("rating") or {}).get("status") not in STATED:
        return None
    field = fields.get("rating_date") or {}
    return clock.age(field["value"] if field.get("status") in STATED else None, run_day)


def ages(ratings, run_day):
    """{agency: age} for each agency with a stated Rating: current, old (more than 12 months
    before the run day), undated (no stated rating_date) or future (after clock.last_day).
    rules.md rule 8 as data: the report reads these, never the warning words."""
    return {agency: _age(fields, run_day) for agency, fields in ratings.items()
            if _age(fields, run_day) is not None}


def old_rating_warnings(ratings, today):
    """Warnings for the Reader on each stated Rating whose age is a concern (rules.md rule 8).

    A Rating dated more than 12 calendar months before today (exactly 12 months is not older),
    a Rating with no stated date, and a Rating dated after today (likely a wrong date) are
    warned. today is the run day as a UTC date, like created_at; India is up to a day ahead.
    """
    warnings = []
    for agency, fields in ratings.items():
        name, age = agencies.display_name(agency), _age(fields, today)
        day = (fields.get("rating_date") or {}).get("value")
        if age == "undated":
            warnings.append("The {} Rating has no date, so its age is not known. Check the "
                            "agency's website for the date of this Rating.".format(name))
        elif age == "future":
            warnings.append("The {} Rating is dated {}, which is {}. The date may be "
                            "wrong: check it on the agency's website.".format(
                                name, day, clock.after_words(today)))
        elif age == "old":
            warnings.append(
                "The {} Rating is dated {}, more than 12 months ago. It may be out of date: "
                "check the agency's website for a newer Rating.".format(name, day))
    return warnings
