"""Read the Rating of one ISIN from a saved Infomerics press release (PDF)."""

import datetime
import io
import re

import pypdf

from analyze.rating_fields import RATING_FIELDS

MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|"
          "December")
DATE_LINE = re.compile(r"({}) ([0-9]{{1,2}}), ?([0-9]{{4}})".format(MONTHS))
DAY_FIRST_LINE = re.compile(r"([0-9]{{1,2}}) ({}),? ([0-9]{{4}})".format(MONTHS))
# The company's name, with the short form that may follow it in brackets.
COMPANY = re.compile(r"(?P<name>.*\b(?:Limited|Ltd\.?|LLP|Corporation|Bank|Authority))"
                     r"(?: ?\([^()]*\))?")
FORMER_NAME = re.compile(r"(?i)^\(?(?:formerly|erstwhile)\b")
OVER_WORDS = re.compile(r"(?i)repaid|redeemed|withdr|matured|pre-paid|paid in full|paid off")
# How a note under the cover's ratings table begins: a mark, "Note", or its number.
NOTE_START = re.compile(r"\(?[#^$@*]|Note\b|\(?[0-9]{1,2}[).]? (?=[A-Z])")
# A line ending like this goes on in the next one.
WRAPS = re.compile(r"\b(?:been|have|has|was|were|is|are)$")
INSTRUMENT_TYPES = (
    re.compile(r"(?i)\bNCDs?\b|debentures?|\bbonds?\b"),
    re.compile(r"(?i)commercial paper|\bCPs?\b"),
    re.compile(r"(?i)term loans?|bank (?:facilit|loan)|cash credit|working capital|overdraft|"
               r"fund[- ]based"),
)
HEADER_LINES = 60  # the heading is at the top; Capri's has a disclaimer above it
# "with reference to the press release dated February 28, 2025" (or "28 February 2025")
ORIGINAL = re.compile(r"with reference to the press release dated (?:({0}) ([0-9]{{1,2}}), ?"
                      r"([0-9]{{4}})|([0-9]{{1,2}}) ({0}),? ([0-9]{{4}}))".format(MONTHS), re.I)
ANNEXURE = re.compile(r"^Annexure ?[-–]? ?([0-9]+) ?[:–-]", re.I)
TERM_SHEET = re.compile(r"(?i)^Synopsis of Term Sheet")
ISIN_SHAPE = r"I\s*N\s*E(?:\s*[A-Z0-9]){9}"
# The Rating cell of a row: symbol, optional (CE)/(SO), outlook, credit watch.
CELL = re.compile(
    r"IVR (?P<symbol>(?:AAA|AA|A|BBB|BB|B|C|D|A[1-4])[+-]?(?![A-Za-z0-9])"
    r"(?: ?\((?:CE|SO)\))?)"
    r"(?: ?/ ?(?P<outlook>Stable|Positive|Negative|Developing)\b)?"
    r"(?: ?/? ?(?P<watch>CW(?:DI|NI|PI)\b|(?:Credit|Rating) Watch with "
    r"(?:Developing|Negative|Positive) Implications\b))?")
# The symbol spelt out in brackets after the cell: "(IVR Double A with Positive outlook)".
SPELT = re.compile(
    r" ?\(IVR (?:(?:Single|Double|Triple) )?[ABCD]{1,3}(?: (?:Plus|Minus|One|Two|Three|Four))*"
    r"(?: with (?:Stable|Positive|Negative|Developing) [Oo]utlook)?\)")
# The only ways the next row of the table may begin. Anything else after a cell may belong to
# the cell ("Issuer Non-Cooperating", "Facility Withdrawn", a footnote mark).
ROW_START = re.compile(
    r"(?:Proposed ?)?(?:Non[- ]{0,2}(?:Convertible|Fund)|Long[- ]Term|Short[- ]Term|"
    r"Commercial Paper|Fund[- ]Based|Term Loan|Cash Credit|NCDs?\b|Subordinated|Unsecured|"
    r"Secured|Market[- ]Linked|Perpetual)")
# All that may stand between a row's ISIN and its cell: dates, rates, sizes and the listing
# status. It is matched with the spaces removed, because a narrow column splits words
# ("Decemb er"). Any other word means another row has begun.
COLUMNS = re.compile(
    r"(?i)(?:january|february|march|april|may|june|july|august|september|october|november|"
    r"december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec|p\.a\.|unlisted|listed|"
    r"perpetual|upto|up|to|st|nd|rd|th|zerocoupon|repo(?:rate)?linked|n\.a\.|na|[0-9]|[.,%/\-–])*")
ENDED_WORDS = re.compile(r"(?i)withdr|suspend|co[- ]?operat|\bINC\b|repaid|redeemed|matured|pre-paid|paid in full|paid off")


BULLETS = "\u2022\u27a2\u25aa\u25cf\u2023\uf0b7\uf0d8\uf0a7"
MAX_ITEM = 200  # characters, for every item of a list
MAX_HEADINGS = 15
MAX_FIGURE_ITEMS = 30


TABLE_TITLE = re.compile(r"Financials ?\((Consolidated|Standalone)\)")
UNIT = re.compile(r"(?i)^\(?((?:Rs\.?|INR|\u20b9)[^()]*(?:crore|lakh|million)s?)\)?$")
COLUMN = re.compile(r"\b[0-9]{2}[-.][0-9]{2}[-.][0-9]{4}\b|\bFY ?[0-9]{2,4}\b")
AUDIT = re.compile(r"(?i)^(?:\(?(?:un)?audited\)?|\(?provisional\)?| )+$")
FIGURE = re.compile(r"\(?-?[0-9][0-9,]*(?:\.[0-9]+)?\)?%?x?[#*@^$]*|-{1,2}|NA|N\.A\.")
UNIT_ON_TITLE = re.compile(r"(?i)\(((?:Rs\.?|INR|\u20b9)[^()]*(?:crore|lakh|million)s?)\)")
NOTE_LINES = 20
# A line without figures that only groups the rows under it.
GROUP = re.compile(r"(?i)(?:key )?(?:financial )?(?:ratio(?:[’'`]?s)?|profitability|leverage|"
                   r"coverage|capitali[sz]ation|asset quality|solvency)(?: ratios?)?:?")
# A label ending like this goes on in the next line.
UNFINISHED = re.compile(r"(?:[/&\-–]|\b(?:of|to|and|on))$")
# A line starting with one of these is past the table.
AFTER_TABLE = ("*", "#", "@", "^", "Financials", "Status", "Detailed", "Rating History",
               "Analytical", "Liquidity")


class _Line:
    """One line of text, and which of its characters are in a bold font."""

    def __init__(self, parts):
        self.text = "".join(text for text, _ in parts)
        marks = [(char, "Bold" in font) for text, font in parts for char in text
                 if not char.isspace()]
        self.bullet = bool(marks) and marks[0][0] in BULLETS
        if self.bullet:
            marks = marks[1:]
        lead = 0
        while lead < len(marks) and marks[lead][1]:
            lead += 1
        self.bold = bool(marks) and lead == len(marks)
        # A heading run into its paragraph: "Liquidity: the company ..."
        self.run_in = (0 < lead < len(marks)
                       and (self.bullet or marks[lead - 1][0] == ":"))


def _lines(data):
    """The document as lines, page by page, without each page's blank lines and page number."""
    lines = []
    for page in pypdf.PdfReader(io.BytesIO(data)).pages:
        parts = []

        def visit(text, _cm, _tm, font, _size):
            parts.append((text, str((font or {}).get("/BaseFont", ""))))

        page.extract_text(visitor_text=visit)
        on_page, current = [], []
        for text, font in parts + [("\n", "")]:
            for at, piece in enumerate(text.split("\n")):
                if at:
                    on_page.append(_Line(current))
                    current = []
                if piece:
                    current.append((piece, font))
        while on_page and (not on_page[0].text.strip() or on_page[0].text.strip().isdigit()):
            del on_page[0]
        lines.extend(on_page)
    return lines


def _squash(text):
    return " ".join(text.split())


def _field(value, status, url, fetched_at):
    return {"value": value, "source_url": url, "fetched_at": fetched_at, "status": status}


def _all(status, url, fetched_at):
    return {name: _field(None, status, url, fetched_at) for name in RATING_FIELDS}


def _iso(month, day, year):
    try:
        return datetime.datetime.strptime(
            "{} {} {}".format(month, day, year), "%B %d %Y").date().isoformat()
    except ValueError:
        return None


def _date(text):
    """The YYYY-MM-DD a whole line states, or None."""
    found = DATE_LINE.fullmatch(text)
    if found:
        return _iso(*found.groups())
    found = DAY_FIRST_LINE.fullmatch(text)
    if found:
        day, month, year = found.groups()
        return _iso(month, day, year)
    return None


def _heading(lines):
    """(company, date of the rating action) from the top of the press release.

    The company is the bold heading. The date must be the very next line (titles and former
    names aside): a date written any other way, or elsewhere, is not read, so that a date
    further down the page is never taken for it.
    """
    company, date, revised = None, None, False
    for line in lines[:HEADER_LINES]:
        text = _squash(line.text)
        if "press release" in text.lower() and len(text) < 40:
            revised = revised or "revised" in text.lower()
        elif not text or FORMER_NAME.match(text):
            continue
        elif company is None:
            found = COMPANY.fullmatch(text) if line.bold else None
            company = found.group("name") if found else None
        elif date is None:
            date = _date(text)
            if date is None:
                return None, None
    if date is None:
        return None, None
    if not revised:
        return company, date
    original = ORIGINAL.search(_squash(" ".join(line.text for line in lines)))
    if not original:
        return company, None
    month, day, year, day2, month2, year2 = original.groups()
    return company, _iso(month or month2, day or day2, year or year2)


def _annexure(lines):
    """The table of Annexure 1, or None when it is not found from its heading to its end.

    It ends at the next annexure, or at a term sheet printed under the table.
    """
    start = None
    for at, line in enumerate(lines):
        text = line.text.strip()
        found = ANNEXURE.match(text)
        if start is None:
            if found and found.group(1) == "1":
                start = at
        elif TERM_SHEET.match(text) or (found and found.group(1) != "1"):
            table = "\n".join(line.text for line in lines[start:at])
            header = _squash(table).lower()
            return table if "isin" in header and "rating" in header else None
    return None


def _instrument(before):
    """The facility name: the words before the ISIN, after the previous row or the header."""
    ends = [found.end() for found in re.finditer(
        r"IVR\s+[A-Z0-9+-]+(?:\s*/\s*(?:Stable|Positive|Negative|Developing))?|Withdrawn\*?|"
        r"Outlook", before)]
    name = before[ends[-1]:] if ends else ""
    name = _squash(re.sub(r"(?<=[A-Za-z])-\s*\n\s*", "-", name))
    return name if 0 < len(name) <= 150 else None


def _footnotes(lines):
    """The statements on the cover pages (before the rationale) that an instrument is repaid or
    its Rating withdrawn: the notes, and unmarked lines that also name a type of instrument."""
    notes, unmarked, current, previous = [], [], None, ""
    for line in lines:
        text = _squash(line.text)
        if text.startswith(("Detailed Rationale", "Annexure 1:")):
            break
        if not text or text.startswith(("Details of", "Total")):
            current, previous = None, ""
        elif NOTE_START.match(text):
            current = len(notes)
            notes.append(text)
        elif current is not None:
            notes[current] += " " + text
        else:  # a sentence may be wrapped onto the next line
            wrapped = text[0].islower() or WRAPS.search(previous)
            joined = previous + " " + text if previous and wrapped else text
            if any(kind.search(joined) for kind in INSTRUMENT_TYPES):
                unmarked.append(joined)
            previous = text
    return [note for note in notes + unmarked if OVER_WORDS.search(note)]


def _ended(lines, isin, instruments):
    """True when a note says the ISIN's instrument is repaid or withdrawn.

    In doubt it is: only a note that names other types of instrument, and not the type of this
    row or its ISIN, is about something else. Amounts may be sums of several series, so they
    settle nothing.
    """
    for note in _footnotes(lines):
        named = {kind for kind in INSTRUMENT_TYPES if kind.search(note)}
        own = {kind for name in instruments for kind in INSTRUMENT_TYPES
               if kind.search(name or "")}
        if isin in note or not named or not own or named & own:
            return True
    return False


def page_date(data):
    """The date of the press release (YYYY-MM-DD), or None if it is not read."""
    try:
        return _heading(_lines(data))[1]
    except Exception:
        return None


def reports_ended(data, isin):
    """True when the release itself reports the ISIN's instrument repaid or being withdrawn."""
    try:
        lines = _lines(data)
        isin = isin.strip().upper()
        rows = _cells(_annexure(lines), isin)
        return bool(rows) and _ended(lines, isin, {name for _, _, name in rows})
    except Exception:
        return False


def _cells(annexure, isin):
    """The rows of isin in Annexure 1 as (cell match or None, cell text, instrument)."""
    spread = r"\s*".join(isin)
    rows = []
    for found in re.finditer(spread + r"(?![A-Z0-9])", annexure):
        rest = annexure[found.end():]
        following = re.search(ISIN_SHAPE, rest)
        table_after_isin = _squash(rest)
        rest = _squash(rest[:following.start()] if following else rest)
        cell, text = _rating_cell_of(rest, table_after_isin)
        rows.append((cell, text, _instrument(annexure[:found.start()])))
    return rows


# What may close the table under its last row: a total, then a note.
CLOSING = re.compile(r"(?:Total ?:? ?(?:Rs\.? ?)?[0-9][0-9,]*(?:\.[0-9]+)?(?: crores?)?)?"
                     r" ?(?P<note>Note ?:.*)?")


def _next_row_follows(after):
    """True when after (the table's text past a cell) is empty or the next row of the table."""
    closing = CLOSING.fullmatch(after)
    if closing:  # empty, a total, or a note that does not end the Rating
        return not ENDED_WORDS.search(closing.group("note") or "")
    if not ROW_START.match(after):
        return False
    isin = re.search(ISIN_SHAPE, after)
    cell = re.search(r"\bIVR\b|Withdrawn|Suspended", after)
    if isin and (not cell or isin.start() < cell.start()):
        return not ENDED_WORDS.search(after[:isin.start()])
    if not cell:
        return False
    # A row with no ISIN has a figure or a dash in its columns before its own cell.
    head = after[:cell.start()]
    return bool(re.search(r"[0-9]|(?<!\S)-{1,2}(?!\S)", head)) and not ENDED_WORDS.search(head)


def _rating_cell_of(rest, table_after_isin):
    """(match or None, cell text) for the row whose text after its ISIN is rest.

    The match is None when the cell is not a current, recognised Rating: it must follow the
    row's size or listing status, and only the next row of the table may follow it.
    """
    start = re.search(r"\bIVR\b|Withdrawn|Suspended", rest, re.I)
    if not start or not COLUMNS.fullmatch("".join(rest[:start.start()].split())):
        return None, None  # no cell of this row's own
    words = rest[:start.start()].split()
    cell = CELL.match(table_after_isin, start.start())
    if cell:
        end = cell.end()
        spelt = SPELT.match(table_after_isin, end)
        end = spelt.end() if spelt else end
        if (words and re.fullmatch(r"(?i)listed|unlisted|[0-9][0-9,]*(\.[0-9]+)?", words[-1])
                and _next_row_follows(table_after_isin[end:].strip())):
            return cell, _squash(table_after_isin[cell.start():cell.end()])
    after = table_after_isin[start.start():]
    following = ROW_START.search(after)
    return None, _squash(after[:following.start()] if following else after) or None


def _headings(lines, start, end):
    """(status, value): the bold sub-headings between the two section headings."""
    first = next((at for at, line in enumerate(lines)
                  if line.text.strip().startswith(start)), None)
    if first is None:
        return "not_found", None
    blocks, open_block = [], False
    for line in lines[first + 1:]:
        text = _squash(line.text)
        if text.startswith(end):
            break
        if line.run_in:
            return "error", None
        if not line.bold:
            open_block = False
            continue
        if open_block and not line.bullet:
            blocks[-1] += " " + text
        else:
            blocks.append(text.lstrip(BULLETS + " "))
        open_block = True
    else:
        return "error", None  # the section has no end, so it cannot be bounded
    headings = [block.rstrip(": ") for block in blocks]
    # A paragraph in bold, or the tail of a heading cut off from its start, is not a heading.
    if not 0 < len(headings) <= MAX_HEADINGS or any(
            not heading or len(heading) > MAX_ITEM or heading[0].islower()
            for heading in headings):
        return "error", None
    return "ok", headings


def _unfinished(label):
    return bool(UNFINISHED.search(label)) or label.count("(") > label.count(")")


def _consolidated_approach(lines):
    return any(re.match(r"(?i)Analytical Approach ?:? ?Consolidated", _squash(line.text))
               for line in lines)


def _says_not_comparable(after):
    """True when the notes under a table say its columns cannot be compared."""
    notes = []
    for line in after[:NOTE_LINES]:
        text = _squash(line.text)
        if text.startswith(("Financials", "Status")):
            break
        notes.append(text)
    return "not comparable" in " ".join(notes).lower()


def _key_figures(lines):
    """(status, value): the first financials table, one "label | figure | figure" per row."""
    tables = [(at, found.group(1)) for at, found in
              ((at, TABLE_TITLE.match(line.text.strip())) for at, line in enumerate(lines))
              if found]
    if not tables:
        return "not_found", None
    if _consolidated_approach(lines):
        tables.sort(key=lambda table: table[1] != "Consolidated")
    start, basis = tables[0]
    found = UNIT_ON_TITLE.search(lines[start].text)
    unit, columns, audit, rows, label = found.group(1) if found else None, [], "", [], ""
    for end, line in enumerate(lines[start + 1:], start + 1):
        text = _squash(line.text)
        if not text:
            continue
        if text.startswith(AFTER_TABLE) or len(text) > 100:
            break
        if not columns:
            found = UNIT.match(text)
            unit = found.group(1) if found else unit
            columns = COLUMN.findall(text)
            continue
        if AUDIT.match(text):
            audit = " ".join(text.replace("(", " ").replace(")", " ").split())
            continue
        words = text.split()
        count = 0
        while count < len(words) and FIGURE.fullmatch(words[-1 - count]):
            count += 1
        if count == 0:  # a group heading such as "Ratios", or the start of a long label
            if label:
                return "error", None
            label = "" if GROUP.fullmatch(text) else text
            continue
        name = " ".join(words[:-count])
        if label:
            if not (_unfinished(label) or name.startswith("(") or name[:1].islower()
                    or not name):
                return "error", None  # it may or may not be part of this label
            name = (label + " " + name).strip()
        # A lone digit among the figures is likelier the end of a label: "Stage 3".
        if (count != len(columns) or not name[:1].isupper() or _unfinished(name)
                or name.count("(") != name.count(")") or name.count("[") != name.count("]")
                or re.fullmatch("[0-9]", words[-count])):
            return "error", None
        rows.append(" | ".join([name] + words[-count:]))
        label = ""
    if label or not unit or not rows:
        return "error", None
    first = "Financials ({}), {}, as on {}".format(basis, unit, " | ".join(columns))
    if any(word.lower() != "audited" for word in audit.split()):
        first += ", " + audit
    if _says_not_comparable(lines[end:]):
        first += ", the release says the columns are not comparable"
    items = [first] + rows
    if len(items) > MAX_FIGURE_ITEMS or any(len(item) > MAX_ITEM for item in items):
        return "error", None
    return "ok", items


def _reasons(lines):
    return {
        "strengths": _headings(lines, "Key Rating Strengths", "Key Rating Weaknesses"),
        "weaknesses": _headings(lines, "Key Rating Weaknesses", "Analytical Approach"),
        "key_figures": _key_figures(lines),
    }


def page_company(data):
    """The company the press release is about (the name above its date), or None."""
    try:
        return _heading(_lines(data))[0]
    except Exception:
        return None


def rating_cell(data, isin):
    """The Rating cell text of the row parse_press_release reads, or None."""
    try:
        annexure = _annexure(_lines(data))
        texts = {text for _, text, _ in _cells(annexure, isin.strip().upper())}
        return texts.pop() if len(texts) == 1 else None
    except Exception:
        return None


def parse_press_release(data, isin, page_url, fetched_at):
    """Return {field name: field} for the Rating of isin on this press release PDF.

    ok when the ISIN is in the Annexure 1 table; not_found when the table is read and the ISIN
    is not in it; error when the layout or the Rating cell is not recognised. Never raises for
    bad bytes.
    """
    isin = isin.strip().upper()
    try:
        lines = _lines(data)
        _, date = _heading(lines)
        annexure = _annexure(lines)
        if date is None or annexure is None:
            return _all("error", page_url, fetched_at)
        rows = _cells(annexure, isin)
        if not rows:
            return _all("not_found", page_url, fetched_at)
        read = {(text, instrument) for _, text, instrument in rows}
        cell, text, instrument = rows[0]
        if cell is None or len(read) != 1:
            return _all("error", page_url, fetched_at)
        values = {
            "rating": "IVR " + cell.group("symbol"), "as_published": text,
            "outlook": cell.group("outlook"), "watch": cell.group("watch"),
            "rating_date": date, "instrument": instrument, "rationale_url": page_url,
        }
        fields = _all("not_found", page_url, fetched_at)
        if _ended(lines, isin, {name for _, _, name in rows}):  # not a current Rating
            fields = _all("error", page_url, fetched_at)
            values = {}
        for name, value in values.items():
            if value:
                fields[name] = _field(value, "ok", page_url, fetched_at)
        for name, (status, value) in _reasons(lines).items():
            fields[name] = _field(value, status, page_url, fetched_at)
        return fields
    except Exception:  # a bad file must never stop the run
        return _all("error", page_url, fetched_at)
