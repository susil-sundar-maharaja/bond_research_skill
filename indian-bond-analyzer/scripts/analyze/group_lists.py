"""Group lists (ticket 22 Part A; ADR 0007, amended 2026-12-26): a rating agency page's own list
of the companies it consolidates or combines with the company it rates. Every company on a
proved list is a Group company, made by the script (analyze/group.py), so the agent cannot
leave one out, and its relation is worked out from the list's own row.

The facts file gives "group_lists", a list of {source_url (a rating agency page), fetched_at,
heading (the list's heading, verbatim) or sentence (the sentence that names them, verbatim,
every name in it), rows: [{name, rationale (verbatim, or null)}]}. A page that holds no such
list is given with rows: [] and saw (exact words of the page, such as its title). The heading
or sentence must hold a consolidation or combining word (a floor, never proof) and state a
fact (quoted.statement_fault); a row whose rationale states a past relation is refused.

A list proves the group only when it names the Issuer (a row, a rationale or its sentence), or
is on a page of one of the Issuer's own Ratings, or names a parent already proved (one hop: a
list proved that way proves no other). Never from a shared name word (analyze/group_names.py).
From a proved list (relations): a row "Subsidiary of <the Issuer>" is a subsidiary; when the
Issuer's own row says "Subsidiary of X", X is its parent (and a Group company even when it has
no row); every other row is a group company.

asks(data) are the command line's gates (run.py, require_searches): each agency with a stated
Issuer Rating, and each rated parent or holding company, has its page here; each group company
looked up has one search record of all six agencies (topic group_ratings, searched).
"""

import collections
import re
import urllib.parse

import bundle
from analyze import agencies, facts, group_names, news, quoted, resolve, searches
from analyze.facts import FactsError

KEY = "group_lists"
TOPIC = "group_ratings"
LIST_KEYS = ("source_url", "fetched_at", "rows")
TEXTS = ("heading", "sentence")
SAW = "saw"
ROW_KEYS = ("name", "rationale")
FLOOR = (("consolidat", "combin"),)
MAX_LISTS, MAX_ROWS, MAX_NAME = 20, 40, 150
# A sentence that names a whole group is longer than a quote (bundle.MAX_QUOTE).
MAX_SENTENCE = 600
# A relation the words state as past is not the group now (ADR 0007).
PAST_WORDS = ("formerly", "former", "erstwhile", "ceased", "ceases", "earlier")
PAST = re.compile(r"\b(" + "|".join(PAST_WORDS) + r")\b")  # analyze/group.py reads it too
# A row's rationale states a past relation when it holds "ceased", or a past word right before a
# relation word ("former subsidiary", "earlier a part of the group") with no "now" after it. An old name in brackets
# ("(formerly Bar Ltd)") or "earlier advances" is no past relation: the row is there now.
_OLD_NAME = re.compile(r"(?i)\(\s*(?:formerly|erstwhile|earlier|previously)\b[^()]*\)")
_PAST_RELATION = re.compile(
    r"\b(?:(ceased|ceases|no longer|until|till|divested|disposed|exited|demerged|merged into|"
    r"sold by|stake sold|ex subsidiary)|(former|formerly|erstwhile|earlier|previously)\W+(?:(?:a|an|the|its|"
    r"part|member|of|wholly|owned|step|down|\d+)\W+)*(?:subsidiar|group|parent|holding|associate|"
    r"affiliate|sister|joint venture)\w*(?!.*\b(?:now|currently|presently)\b))\b")
# Words that may stand before "subsidiary of" in a row's rationale.
_SUBSIDIARY_LEAD = ("a", "an", "wholly", "owned", "step", "down")
# What may follow the name in "Subsidiary of X": a bracket ("(YPIPL)") or a share ("(51%)").
_TAIL = re.compile(r"(\s*(\([^()]*\)|\d+(\.\d+)?\s*%))+\s*$")
_END = re.compile(r"(?i)(?<!\bltd)(?<!\bpvt)(?<!\binc)(?<!\bco)\.\s*$")  # a sentence's stop
_BUNDLE_KEYS = set(LIST_KEYS) | {"status"}
# group_parent_checked: the page read that shows no parent or holding company (B1 of the
# review of ticket 22).
PARENT_KEY = "group_parent_checked"
PARENT_KEYS = ("status", "source_url", "fetched_at", "saw")
PARENT_RELATIONS = ("parent", "holding_company")
# Its words must say who owns the Issuer, or that it has no parent: a floor, never proof.
_OWNERS = re.compile(r"\b(?:promot|sharehold|own|held|holds|hold|holding|stake|equity|famil|"
                     r"government|public sector|controlled|founder|president|ministry|parent|subsidiar)\w*")
_ABOVE = r"(?:subsidiar\w* of|holding compan\w*|holdco|parent|wholly owned)\b"
_NO_PARENT = re.compile(r"\b(?:no|not|without|nor|neither)\W+(?:(?:a|an|the|any|have|has|"
                        r"identified|ultimate|or|wholly|owned|parent|holding|step|down)\W+)*?"
                        + _ABOVE)
_STATES_PARENT = re.compile(r"\b" + _ABOVE)
_COMPANY_HOLDS = re.compile(r"\b(?:limited|ltd|llp) holds\b")
_OWNED_BY = re.compile(r"\b(?:owned|held|promoted) by\b(.*)")


# --- checking what the agent gives -------------------------------------------------------------

def _text(value, where, limit, optional=False):
    if optional and value is None:
        return
    if not (isinstance(value, str) and value.strip()):
        raise FactsError("{} must be text{}.".format(where, " or null" if optional else ""))
    if len(value) > limit:
        raise FactsError("{} is longer than {} characters.".format(where, limit))
    if quoted.plain_words(value) is None:
        raise FactsError("{}: {}.".format(where, quoted.PLAIN_TEXT_FAULT))
    if bundle.is_shortened(value):
        raise FactsError("{} {}.".format(where, bundle.SHORTENED))


def _check_row(row, where, sentence):
    if not (isinstance(row, dict) and set(row) == set(ROW_KEYS)):
        raise FactsError("{} must be exactly {{name, rationale}}: the row's name and its "
                         "rationale for consolidation as the page states them (null when the "
                         "cell is blank).".format(where))
    _text(row["name"], where + ".name", MAX_NAME)
    name = group_names.core(group_names.published(row["name"]))
    if name is None or len(name.replace(" ", "")) < 2 or all(
            word in news.NOT_A_NAME for word in name.split()):
        raise FactsError("{}.name {!r} must be one company's name as the page gives it.".format(
            where, row["name"]))
    _text(row["rationale"], where + ".rationale", bundle.MAX_QUOTE, optional=True)
    if sentence and row["rationale"] is not None:
        raise FactsError("{}.rationale must be null: a sentence has no rationale column.".format(
            where))
    past = _PAST_RELATION.search(quoted.plain_words(
        _OLD_NAME.sub(" ", row["rationale"] or "")) or "")
    if past:
        raise FactsError("{}.rationale holds {!r}: a past relation is not the group now. This is "
                         "the only kind of row to leave out.".format(where, past.group()))


def _check_list(raw, at, run_day):
    where = "The facts file {}[{}]".format(KEY, at)
    allowed = LIST_KEYS + TEXTS + (SAW,)
    if not isinstance(raw, dict):
        raise FactsError("{} must be an object: {}.".format(where, ", ".join(allowed)))
    for key in raw:
        if key not in allowed:
            raise FactsError("{} has {!r}. Allowed: {}.".format(where, key, ", ".join(allowed)))
    for key in LIST_KEYS:
        if key not in raw:
            raise FactsError("{}.{} is missing.".format(where, key))
    rows, texts = raw["rows"], [key for key in TEXTS if key in raw]
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise FactsError("{}.rows must be a list of at most {} rows.".format(where, MAX_ROWS))
    quote, values = bundle.NO_QUOTE, ()
    if not rows:
        if texts or SAW not in raw:
            raise FactsError("{}: a page that holds no list is given with rows: [] and saw (the "
                             "exact words of the page, such as its title), and no heading or "
                             "sentence.".format(where))
        quote = raw[SAW]
    else:
        if SAW in raw or len(texts) != 1:
            raise FactsError("{}: give exactly one of heading (the list's heading, verbatim) and "
                             "sentence (the sentence that names the companies, verbatim); saw "
                             "is only for a page with rows: [].".format(where))
        text = raw[texts[0]]
        _text(text, "{}.{}".format(where, texts[0]),
              MAX_SENTENCE if texts[0] == "sentence" else bundle.MAX_QUOTE)
        fault = quoted.event_fault("group list", text, FLOOR, "the consolidation")
        if fault:
            raise FactsError("{}.{}: {} (the list's own words that the agency consolidates or "
                             "combines these companies).".format(where, texts[0], fault))
        if texts[0] == "heading":
            quote = text
        else:
            values = (text,)
        facts.each(enumerate(rows), lambda item: _check_row(
            item[1], "{}.rows[{}]".format(where, item[0]), texts[0] == "sentence"))
        seen = []
        for n, row in enumerate(rows):
            form, kind = group_names.form(group_names.published(row["name"])), \
                group_names.kind(row["name"])
            if any(form == other and not group_names.clash(kind, of) for other, of in seen):
                raise FactsError("{}.rows[{}] gives {!r} twice. Give each company once.".format(
                    where, n, row["name"]))
            seen.append((form, kind))
        values += tuple(row["name"] for row in rows) + tuple(
            row["rationale"] for row in rows if row["rationale"])
    facts.check_source(KEY, where, "agent_found", raw["source_url"], raw["fetched_at"],
                       {"agent_found": facts.site(where, facts.AGENCIES)}, run_day, quote=quote,
                       values=values)
    return dict(raw, rows=[dict(row) for row in rows], status="agent_found")


def check(raw, run_day):
    """The facts file's "group_lists", checked (each list as given, with status agent_found).
    Raise FactsError with every fault."""
    if not isinstance(raw, list) or len(raw) > MAX_LISTS:
        raise FactsError('The facts file "{}" must be a list of at most {} pages.'.format(
            KEY, MAX_LISTS))
    return facts.each(enumerate(raw), lambda item: _check_list(item[1], item[0], run_day))


def _parent_words_fault(saw):
    """Why the words of group_parent_checked do not show an Issuer with no parent, or None."""
    words = quoted.plain_words(saw) or ""
    states = _STATES_PARENT.search(_NO_PARENT.sub(" no owner ", words))
    if states:
        return ("holds {!r}: words about a parent or holding company. Give that company under "
                "group_entities or group_lists instead, or quote the words that say who owns the "
                "Issuer".format(states.group()))
    by = _OWNED_BY.search(words)
    if _COMPANY_HOLDS.search(words) or (by and any(
            word in news.LEGAL_SUFFIXES for word in by.group(1).split())):
        return ("says a company owns the Issuer: give it under group_entities as its parent or "
                "holding company instead")
    if not (_NO_PARENT.search(words) or _OWNERS.search(words)):
        return ("must say who owns the Issuer (its promoters, a family, a government) or that it "
                "has no parent or holding company")
    return None


def check_parent(raw, run_day, issuer_forms, hosts):
    """The facts file's group_parent_checked: {status not_found, source_url (one of hosts),
    fetched_at, saw (the page's exact words, naming the Issuer)}, checked; returned without its
    status. issuer_forms are the Issuer's name forms ({"issuer": ...})."""
    where = "The facts file " + PARENT_KEY
    if not isinstance(raw, dict) or set(raw) != set(PARENT_KEYS):
        odd = sorted(set(raw) - set(PARENT_KEYS)) if isinstance(raw, dict) else []
        raise FactsError("{} must be exactly {{{}}}{}: the page that shows the Issuer has no "
                         "parent or holding company.".format(
                             where, ", ".join(PARENT_KEYS),
                             " (not {})".format(", ".join(odd)) if odd else ""))
    if raw["status"] != "not_found":
        raise FactsError("{}.status must be not_found, got {!r}.".format(where, raw["status"]))
    _text(raw[SAW], where + "." + SAW, bundle.MAX_QUOTE)
    if not group_names.names_company(raw[SAW], "issuer", issuer_forms):
        raise FactsError("{}.saw must be words of that page that name the Issuer (its name or "
                         "a short name), such as the sentence on its promoters.".format(where))
    fault = _parent_words_fault(raw[SAW])
    if fault:
        raise FactsError("{}.saw {}.".format(where, fault))
    facts.check_source(PARENT_KEY, where, "not_found", raw["source_url"], raw["fetched_at"],
                       {"not_found": facts.site(where, hosts)}, run_day)
    return {key: raw[key] for key in PARENT_KEYS if key != "status"}


def as_given(lists):
    """The bundle's lists as the facts file gave them, so the same checks can read them again."""
    return [{key: value for key, value in one.items() if key != "status"} for one in lists]


def shape_fault(lists):
    """Why the bundle's lists are not lists as checked (a sentence), or None."""
    if not isinstance(lists, list):
        return "must be a list"
    for one in lists:
        if not (isinstance(one, dict) and _BUNDLE_KEYS <= set(one)
                and set(one) - _BUNDLE_KEYS <= set(TEXTS) | {SAW}
                and one.get("status") == "agent_found"):
            return "must be the lists as checked: {}, heading, sentence or saw, status".format(
                ", ".join(LIST_KEYS))
    return None


# --- which company each row is --------------------------------------------------------------

def quotes(lists):
    """The texts of the lists whose bracketed abbreviations count (group_names.forms)."""
    for one in lists:
        for key in TEXTS:
            if one.get(key):
                yield one[key]
        for row in one["rows"]:
            if row["rationale"]:
                yield row["rationale"]


Target = collections.namedtuple("Target", "name form legal")


def _target(rationale):
    """The X a rationale "Subsidiary of X" names (with "a", "wholly owned" or "step down"
    before it; a bracket or a share after X is cut), as Target(name, form, legal), or None.
    legal: X is one full legal name (one legal ending, at its end: "Larsen and Toubro
    Limited", never "Foo Ltd and Bar Ltd"). X with a comma or ";" (held-by text) is None."""
    parts = (quoted.plain_words(rationale or "") or "").split()
    while parts and parts[0] in _SUBSIDIARY_LEAD:
        parts = parts[1:]
    if len(parts) < 3 or not parts[0].startswith("subsidiar") or parts[1] != "of":
        return None
    found = re.search(r"(?i)\bof\s+(.*\S)", rationale)
    name = _TAIL.sub("", _END.sub("", found.group(1))) if found else ""
    form = group_names.form(name)
    if not form or re.search(r"[,;:]", name):
        return None
    words = group_names.tokens(name)
    end = len(words)
    while end and words[end - 1] in news.LEGAL_SUFFIXES:
        end -= 1
    legal = end < len(words) and not any(word in news.LEGAL_SUFFIXES for word in words[:end])
    return Target(name, form, legal)


Table = collections.namedtuple("Table", "keys cores shown forms index")


def _key_of(form, forms):
    """The company (key) whose forms hold this form, or None."""
    return next((key for key, found in forms.items() if form in found), None)


def _known(target, made):
    """The company (key) a Target names when it is one already known: its row form, or a form
    of it (an abbreviation a quote states); else None."""
    key = made.index.get(group_names.row_form(target.name))
    return key if key is not None else _key_of(target.form, made.forms)


def table(lists, entities, names, issuer_kind=None):
    """Which company each row is (keys: {(list, row): key}, "issuer" for the Issuer's own row),
    the list companies' forms and names as shown (without a bracketed aside), the name forms
    of every company, and index: {row form: key}. entities are the agent's items (a row of the
    same row form is that item); names(cores, quotes) gives the forms of the Issuer, the items
    and these companies (group._names, which refuses an item that is the Issuer); issuer_kind
    the kind of the Issuer's legal ending (group_names.kind). An Issuer row's "Subsidiary of X"
    makes X a company even when no row names it, when X is one full legal name."""
    index = {}
    for at, one in enumerate(entities):
        if one:
            index.setdefault(group_names.row_form(one["name"]), at)
    issuer = names({}, list(quotes(lists)))["issuer"]
    keys, cores, shown = {}, {}, {}

    def add(name):
        form = group_names.row_form(name)
        if form not in index:
            index[form] = "list " + " ".join(form)
            cores[index[form]], shown[index[form]] = form, group_names.published(name)
        return index[form]

    for l, one in enumerate(lists):
        for r, row in enumerate(one["rows"]):
            name = row["name"]
            mine = group_names.form(group_names.published(name)) in issuer and not \
                group_names.clash(group_names.kind(name), issuer_kind)
            keys[(l, r)] = "issuer" if mine else add(name)
    made = Table(keys, cores, shown, names(cores, list(quotes(lists))), index)
    targets = [_target(lists[l]["rows"][r]["rationale"])
               for (l, r), key in keys.items() if key == "issuer"]
    unknown = [one for one in targets if one and one.legal and _known(one, made) is None]
    for one in unknown:
        add(one.name)
    if unknown:
        made = made._replace(forms=names(cores, list(quotes(lists))))
    return made


# --- which lists prove the group, and the relations they state ---------------------------------

def _heads(one, key, forms):
    """True when a list's heading or sentence names the company (key)."""
    return any(group_names.names_company(one[text], key, forms)
               for text in TEXTS if one.get(text))


def relations(lists, made, own, parents=(), pages=None):
    """{key: [(relation, list, row)]} from the proved lists, made by table(); own the page keys
    of the Issuer's own Ratings; parents the agent's companies already proved to be the
    Issuer's parent or holding company; pages {key: page keys of that company's Ratings}.

    A list proves all its rows when it is on a page of the Issuer's own Ratings, has the
    Issuer's own row, or its heading or sentence names the Issuer; else (one hop) when it has
    a parent's row, its heading or sentence names a parent, or it is on a page of a parent's
    Rating. A list that only has rows "Subsidiary of <the Issuer>" (or of a parent) proves those
    rows alone: a rationale that merely names a company proves nothing. Only an Issuer row
    makes a parent (one hop: a hop list makes none). "Subsidiary of <the Issuer>" is a
    subsidiary, every other row a group company. Raise FactsError for each list that proves
    nothing, and for a sentence that does not name every row."""
    keys, forms, pages = made.keys, made.forms, pages or {}
    problems = facts.Problems()

    def target(rationale):
        found = _target(rationale)
        return _known(found, made) if found else None

    def mode(l, one, anchors, page):
        rows = range(len(one["rows"]))
        if page or any(keys[(l, r)] in anchors for r in rows) or any(
                _heads(one, key, forms) for key in anchors):
            return "all"
        return "rows" if any(target(row["rationale"]) in anchors for row in one["rows"]) \
            else None

    proved = {l: mode(l, one, {"issuer"}, group_names.is_own(one["source_url"], own))
              for l, one in enumerate(lists) if one["rows"]}
    found = collections.defaultdict(list)
    parents = set(parents)
    for l in [l for l, how in proved.items() if how]:
        for r, row in enumerate(lists[l]["rows"]):
            if keys[(l, r)] == "issuer":
                parent = target(row["rationale"])
                if parent not in (None, "issuer"):
                    found[parent].append(("parent", l, r))
                    parents.add(parent)
    near = set().union(*[pages.get(key, set()) for key in parents])
    for l, how in list(proved.items()):
        one = lists[l]
        anchors = {"issuer"}
        if not how:
            anchors = parents
            how = proved[l] = mode(l, one, parents, group_names.is_own(one["source_url"], near))
        if not how:
            problems.found.append(
                "The facts file {}[{}] does not show these companies are in the Issuer's group: "
                "it is not on a page of the Issuer's own Ratings, and neither a row, its "
                "heading or sentence, nor a row \"Subsidiary of\" names the Issuer or its "
                "parent (a shared name word is no link; a rationale that only mentions the "
                "Issuer proves nothing). Give the list of the Issuer's own rationale, or of "
                "its parent's, or leave it out.".format(KEY, l))
            continue
        for r, row in enumerate(one["rows"]):
            key, above = keys[(l, r)], target(row["rationale"])
            if key == "issuer" or (how == "rows" and above not in anchors):
                continue
            found[key].append(("subsidiary" if above == "issuer" else "group_company", l, r))
        if one.get("sentence"):
            for r, row in enumerate(one["rows"]):
                if not group_names.names_company(one["sentence"], keys[(l, r)], forms):
                    problems.found.append(
                        "The facts file {}[{}].rows[{}].name {!r} is not in the sentence: give "
                        "only the companies the sentence names, by the name it gives them (or "
                        "a name whose abbreviation a quote states in brackets).".format(
                            KEY, l, r, row["name"]))
    problems.finish()
    return dict(found)


# --- the companies the lists make ---------------------------------------------------------------

ITEMS_KEY = "group_entities"
# The order of the companies the lists make: the parent first.
_RANK = {"parent": 0, "holding_company": 0, "subsidiary": 1, "sister": 2, "group_company": 2}


def _refs(rows):
    return sorted([l, r] for _, l, r in set(rows))


def merge(entities, found, made, lists, limit):
    """(entities, more): the agent's items with a relation quote (as checked, in the order
    given), then each company of the lists (found, from relations) with the relation its rows
    state (a direction when the lists agree on one, else group company), the Ratings and
    warnings an item without a relation quote adds, and the rows that name it (listed), the
    parent first; at most limit in all, more holds the names past it. Raise FactsError for an
    item without a relation quote that no list names, or past the limit with Ratings."""
    out, rest = [], []
    for at, one in enumerate(entities):
        if one["relation_quote"]:
            out.append(dict(one, listed=_refs(found.get(at, []))))
        elif at not in found:
            raise FactsError(
                "The facts file {}[{}] {!r} has no relation_quote, and no list in {} that shows "
                "the group names it. Give relation, relation_quote, relation_source_url and "
                "fetched_at, or the list that names it.".format(ITEMS_KEY, at, one["name"], KEY))
    for key, rows in found.items():
        if isinstance(key, int) and entities[key]["relation_quote"]:
            continue
        rows = sorted(rows, key=lambda row: row[1:])
        specific = {relation for relation, _, _ in rows} - {"group_company"}
        relation = specific.pop() if len(specific) == 1 else "group_company"
        page = lists[next((l for kind, l, _ in rows if kind == relation), rows[0][1])]
        base = entities[key] if isinstance(key, int) else {
            "name": made.shown[key], "ratings": [], "warnings": []}
        rest.append({"name": base["name"], "relation": relation, "relation_quote": None,
                     "relation_source_url": page["source_url"], "fetched_at": page["fetched_at"],
                     "via": None, "entity_quote": None, "status": "agent_found",
                     "ratings": base["ratings"], "warnings": base["warnings"],
                     "listed": _refs(rows)})
    rest.sort(key=lambda one: (_RANK[one["relation"]], one["listed"][0]))
    room = limit - len(out)
    for one in rest[room:]:
        if one["ratings"] or one["warnings"]:
            raise FactsError(
                "The facts file {}: {!r} is past the first {} companies, which are the ones "
                "looked up: its Ratings and warnings are not shown. Leave them out.".format(
                    ITEMS_KEY, one["name"], limit))
    return out + rest[:room], [one["name"] for one in rest[room:]]


# --- the gates of the command line ---------------------------------------------------------------

def search_words(name):
    """The looked_at of the one search of all six agencies for a group company's Ratings."""
    return "{} {}".format(" ".join(name.split()), " OR ".join(
        "site:" + agencies.domains(key)[0] for key in agencies.all_keys()))


def searched(items, name):
    """How the search of all six agencies for this company's Ratings ended: "searched" (each
    agency in a record that read a page or found nothing), "unavailable" (each in a record, but
    some only in ones that could not be read), or None when the six are not all in records
    with what they showed (saw). Several records may cover the six together: web searches
    held to agency sites ("site:") and lookups in an agency's own search ("<name> on
    <website>")."""
    want, results = {0: {group_names.form(name)}}, collections.defaultdict(set)
    for one in items:
        if one.get("topic") != TOPIC or not one.get(searches.SAW):
            continue
        web, visited, words = searches.split(one["looked_at"])
        if not group_names.names_company(words, 0, want):
            continue
        for key in agencies.all_keys():
            if any(facts.on_sites(url, agencies.domains(key)) for url in web + visited):
                results[key].add(one["result"])
    if len(results) < len(agencies.all_keys()):
        return None
    return "unavailable" if any(found == {"unavailable"} for found in results.values()) \
        else "searched"


def _issuer_forms(data):
    entry = data["fields"].get("issuer_name") or {}
    name = group_names.form(entry.get("value")) if entry.get("status") in bundle.HAS_VALUE \
        else None
    if name is None:
        return None
    short = [one.get("name") for one in (data.get("news") or {}).get("names", [])
             if isinstance(one, dict)]
    return {"issuer": {name} | {f for f in map(group_names.form, short) if f}}


def _covers(one, agency, pages, forms):
    """True when a list is on this agency's page of the Issuer's own Rating (the page a field
    of it was read on, or its rationale_url), or is a page of that agency with no list whose
    words (saw) name the Issuer."""
    if not facts.on_sites(one["source_url"], agencies.domains(agency)):
        return False
    return group_names.is_own(one["source_url"], pages) or (
        not one["rows"] and group_names.names_company(one[SAW], "issuer", forms))


def is_page_of(url, name):
    """True when a page's address is named after this company alone, as CRISIL names its rating
    rationales ("YeemakPrivateLimited_September 17_ 2026_RR_405267.html"): the name's words, any
    legal ending, then no other letter. A longer name is another company."""
    found = group_names.form(group_names.published(name))
    last = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    return bool(found) and re.match(
        re.escape("".join(found)) + "(?:" + "|".join(sorted(news.LEGAL_SUFFIXES)) + ")*(?![a-z])",
        last.lower()) is not None


def _own_page_unread(one, lists, items):
    """The page of the lists that is this company's own rating page, when it has no Rating given
    and no record (topic group_ratings, that address, saw) says the page holds none; or None."""
    if one["ratings"]:
        return None
    settled = {group_names.page_key(item["looked_at"].strip()) for item in items
               if item.get("topic") == TOPIC and item.get(searches.SAW)
               and searches.is_page(item["looked_at"].strip())}
    return next((page["source_url"] for page in lists
                 if is_page_of(page["source_url"], one["name"])
                 and group_names.page_key(page["source_url"]) not in settled), None)


def asks(data):
    """What the agent must still do for the group (run.py, require_searches), naming each
    agency, parent and company; [] when nothing. data is the bundle so far."""
    forms = _issuer_forms(data)
    if forms is None or resolve.is_government(data["fields"]):
        return []
    section, out = data["group_entities"], []
    lists = section["lists"]
    left, rated = [], False
    for agency, fields in (data["ratings"] or {}).items():
        field = (fields or {}).get("rating") if isinstance(fields, dict) else None
        if not (isinstance(field, dict) and field.get("status") in bundle.HAS_VALUE):
            continue
        rated = True
        pages = group_names.own_pages({agency: fields})
        if not any(_covers(one, agency, pages, forms) for one in lists):
            left.append(agencies.display_name(agency))
    pages = {group_names.page_key(one["source_url"]) for one in lists}
    parents = ["{} (<{}>)".format(one["name"], one["ratings"][0]["source_url"])
               for one in section["entities"]
               if one["relation"] in ("parent", "holding_company") and one["ratings"]
               and not pages & {group_names.page_key(row["source_url"])
                                for row in one["ratings"]}]
    if left or parents:
        out.append(
            "Group lists not given{}{}. Read each of these rationales (for the Issuer's own, the "
            "page its Rating was read on, or its rationale_url) and give, under \"{}\", its "
            "list of the companies the agency consolidates or combines: {{source_url, "
            "fetched_at, heading (the list's heading, verbatim) or sentence (the sentence that "
            "names them, verbatim), rows: every row as {{name, rationale (verbatim, or "
            "null)}}}}; or the page with rows: [] and saw (its exact words, such as its title) "
            "when it holds no such list. Never leave out a row: every company on the list is "
            "shown.".format(
                " for the Issuer's own rating rationale on " + ", ".join(left) if left else "",
                "{}for the rating rationale of the parent {}".format(
                    "; and " if left else " ", "; ".join(parents)) if parents else "",
                KEY))
    if rated and section.get("parent_checked") is None and not any(
            one["relation"] in PARENT_RELATIONS for one in section["entities"]):
        out.append(
            "Parent or holding company not decided. Read the Issuer's rating rationale: its "
            "analytical approach (consolidated or standalone), the support it assumes, and its "
            "text on the promoters and the shareholding. If they name a parent or holding "
            "company, give it: in \"group_entities\" with the sentence that states it, or the "
            "row of a list in \"{}\" where the Issuer is \"Subsidiary of\" it. If the Issuer "
            "is owned by people (its promoters) or a government, with no company above it, "
            "give \"{}\": {{status: not_found, source_url (a rating agency, NSE, BSE, SEBI "
            "or RBI page), fetched_at, saw (the exact words of that page that name the Issuer "
            "and its owners)}}.".format(KEY, PARENT_KEY))
    unread = [(one["name"], _own_page_unread(one, lists, data["searches"]))
              for one in section["entities"]]
    unread = ["{} (<{}>)".format(name, url) for name, url in unread if url]
    if unread:
        out.append(
            "Ratings not given for companies whose own rating page you read for \"{}\": {}. Give "
            "the long-term Rating that page states under \"group_entities\" as {{name, "
            "ratings}}. If the page states no long-term Rating, record it under \"searches\": "
            "topic {}, looked_at that address, result nothing_found, and saw (the exact words "
            "of the page).".format(KEY, "; ".join(unread), TOPIC))
    unsearched = [one["name"] for one in section["entities"]
                  if searched(data["searches"], one["name"]) is None]
    if unsearched:
        out.append(
            "Ratings of these group companies not searched: {}. For each, search all six "
            "rating agencies at once and record it under \"searches\" with topic {}, looked_at "
            "exactly as shown in brackets, its result and saw (the exact words that came back); "
            "give each long-term Rating found under group_entities as {{name, ratings}}.".format(
                "; ".join('{} ("{}")'.format(name, search_words(name)) for name in unsearched),
                TOPIC))
    return out
