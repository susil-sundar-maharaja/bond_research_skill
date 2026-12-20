"""Read the Rating of one ISIN from a saved Acuite press release page."""

import datetime
import html.parser
import re

from analyze.rating_fields import RATING_FIELDS

OUTLOOKS = ("stable", "positive", "negative", "developing")
# The reasons: the same limits as for Infomerics.
# A column of the financials table is a financial year or a date.
PERIOD = re.compile(r"(?i)FY ?[0-9]{2}|[0-9]{1,2}[-./][0-9]{1,2}[-./][0-9]{2,4}|"
                    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
                    r"(?: [0-9]{1,2},)?[-' ]{0,2}[0-9]{2}")
MAX_ITEM = 200
MAX_HEADINGS = 15
MAX_FIGURE_ITEMS = 30
FIGURE = re.compile(r"\(?-?[0-9][0-9,]*(?:\.[0-9]+)?\)?%?x?[#*@^$]*|-{1,2}|NA|N\.A\.")


class _Tables(html.parser.HTMLParser):
    """Collect every table as rows of cell texts, and all the page text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []   # each: list of rows; each row: list of cell texts
        self.chunks = []   # the page's text, one entry per piece of text, in order
        self._row = None
        self._cell = None
        self._skip = 0     # inside <script> or <style>

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        if self._cell is not None and tag in ("br", "p", "div"):
            self._cell.append(" ")  # words either side of a line break are separate words
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
            self.tables[-1].append(self._row)
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(_squash("".join(self._cell)))
            self._cell = None
        elif tag == "tr":
            self._row = None

    def handle_data(self, data):
        if self._skip:
            return
        if _squash(data):
            self.chunks.append(_squash(data))
        if self._cell is not None:
            self._cell.append(data)


def _squash(text):
    return " ".join(text.split())


def _field(value, status, url, fetched_at):
    return {"value": value, "source_url": url, "fetched_at": fetched_at, "status": status}


class _Cells(html.parser.HTMLParser):
    """Every table cell in page order, as lines of text, each character marked bold or not.

    A cell that is not closed (Acuite's pages have broken closing tags) ends at the next cell,
    row or table.
    """

    BREAKS = ("br", "p", "div", "li", "ul", "ol")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells = []   # each: {"table": n, "row": n, "lines": [[(text, bold)]]}
        self.tables = 0
        self.text = []    # all the page's text, in cells or not
        self._open = []   # one [table number, row number, open cell or None] per open table
        self._bold = 0
        self._skip = 0

    def _end_bold(self):
        """Forget open bold tags, marking the cell in which one was never closed."""
        if self._bold and self._open and self._open[-1][2] is not None:
            self._open[-1][2]["unclosed"] = True
        self._bold = 0

    def _close_cell(self):
        self._end_bold()
        if self._open:
            self._open[-1][2] = None

    def close(self):
        super().close()
        self._end_bold()

    def _break(self):
        if self._open and self._open[-1][2] is not None:
            self._open[-1][2]["lines"].append([])

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "table":
            self._end_bold()
            self.tables += 1
            self._open.append([self.tables, 0, None])
        elif tag == "tr" and self._open:
            self._close_cell()
            self._open[-1][1] += 1
        elif tag in ("td", "th") and self._open:
            self._close_cell()
            table = self._open[-1]
            table[2] = {"table": table[0], "row": table[1], "lines": [[]]}
            self.cells.append(table[2])
        elif tag in ("strong", "b"):
            self._bold += 1
        elif tag in self.BREAKS:
            self._break()

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag == "table" and self._open:
            self._end_bold()
            self._open.pop()
        elif tag in ("td", "th", "tr"):
            self._close_cell()
        elif tag in ("strong", "b") and self._bold:
            self._bold -= 1
        elif tag in self.BREAKS:
            self._break()

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)
        if not self._skip and self._open and self._open[-1][2] is not None:
            # A soft hyphen is invisible.
            self._open[-1][2]["lines"][-1].append((data.replace("\u00ad", ""), self._bold > 0))


def _cell_text(cell):
    return _squash(" ".join("".join(text for text, _ in line) for line in cell["lines"]))


def _headings(cells, title, page_text):
    """(status, value): the bold sub-headings in the cell under the "Strength" or "Weakness"
    row of the Key Rating Drivers."""
    at = next((at for at, cell in enumerate(cells)
               if _cell_text(cell).lower() in (title, title + "s", title + "es")), None)
    if at is None:  # the page names it, so it may be there in a layout not known
        named = re.search(r"\b{}|key rating drivers".format(title), page_text, re.I)
        return ("error", None) if named else ("not_found", None)
    if at + 1 >= len(cells) or cells[at + 1].get("unclosed"):
        return "error", None
    headings = []
    for line in cells[at + 1]["lines"]:
        marks = [bold for text, bold in line for char in text if not char.isspace()]
        if not marks or not marks[0]:
            continue  # a paragraph; bold words inside it are not a heading
        if not all(marks):
            return "error", None  # a heading run into its paragraph
        headings.append(_squash("".join(text for text, _ in line)).rstrip(": "))
    if not 0 < len(headings) <= MAX_HEADINGS or any(
            not heading or len(heading) > MAX_ITEM or heading[0].islower()
            for heading in headings):
        return "error", None
    return "ok", headings


def _key_figures(cells, page_text):
    """(status, value): the first table under a "Key Financials" title, one row per item."""
    at = next((at for at, cell in enumerate(cells)
               if _cell_text(cell).lower().startswith("key financials")), None)
    if at is None:
        return ("error", None) if "key financials" in page_text.lower() else ("not_found", None)
    rows = {}
    table = None
    for cell in cells[at + 1:]:
        text = _cell_text(cell)
        if table is None and text.lower() == "particulars" and cell["table"] != cells[at]["table"]:
            table = cell["table"]
        if cell["table"] == table:
            rows.setdefault(cell["row"], []).append(text)
    rows = list(rows.values())
    if len(rows) < 2 or len(rows[0]) < 3 or rows[0][1].lower() != "unit":
        return "error", None
    header = rows[0]
    if not all(header) or not all(PERIOD.search(name) for name in header[2:]) or any(len(row) != len(header) or not row[0] or not row[1]
                              or not all(FIGURE.fullmatch(figure) for figure in row[2:])
                              for row in rows[1:]):
        return "error", None
    items = ["{}, {}".format(_cell_text(cells[at]), " | ".join(header))]
    items += [" | ".join(row) for row in rows[1:]]
    if len(items) > MAX_FIGURE_ITEMS or any(len(item) > MAX_ITEM for item in items):
        return "error", None
    return "ok", items


def _reasons(html_text, page_url, fetched_at):
    parser = _Cells()
    parser.feed(html_text)
    parser.close()
    page_text = _squash(" ".join(parser.text))
    read = {"strengths": _headings(parser.cells, "strength", page_text),
            "weaknesses": _headings(parser.cells, "weakness", page_text),
            "key_figures": _key_figures(parser.cells, page_text)}
    return {name: _field(value, status, page_url, fetched_at)
            for name, (status, value) in read.items()}


def _all(status, url, fetched_at):
    return {name: _field(None, status, url, fetched_at) for name in RATING_FIELDS}


def _pick(parts, wanted):
    for part in parts:
        if wanted(part.lower()):
            return part
    return None


DATE = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|"
                  r"November|December) ([0-9]{1,2}), ([0-9]{4})\b")
# Acuite symbols: long term AAA to D with + or -, short term A1 to A4 with +; a suffix such
# as (CE) or (SO) is allowed.
SYMBOL = re.compile(r"ACUITE\s+(AAA|AA|A|BBB|BB|B|C|D|A[1-4])[+-]?(\s*\([A-Z]+\))?", re.I)
# The date in the address of a press release: .../ICL_FINCORP_LIMITED/9th_Mar_26
URL_DATE = re.compile(r"/([0-9]{1,2})(?:st|nd|rd|th)_([A-Za-z]{3})_([0-9]{2})(?=[/?#]|$)")


def _heading(chunks):
    """(date text, company) read after the "Press Release" heading, or (None, None)."""
    for at, chunk in enumerate(chunks):
        if chunk.lower() == "press release":
            for later in range(at + 1, len(chunks)):
                found = DATE.search(chunks[later])
                if found:
                    company = chunks[later + 1] if later + 1 < len(chunks) else None
                    return found.groups(), company
            break
    return None, None


def _iso(groups):
    try:
        return datetime.datetime.strptime(" ".join(groups), "%B %d %Y").date().isoformat()
    except ValueError:
        return None


def _address_date(url):
    """The date token in the page address as YYYY-MM-DD, "" if none, None if not a date."""
    found = URL_DATE.search(url)
    if not found:
        return ""
    try:
        return datetime.datetime.strptime(" ".join(found.groups()), "%d %b %y").date().isoformat()
    except ValueError:
        return None


def _read(html_text):
    parser = _Tables()
    parser.feed(html_text)
    parser.close()
    return parser


def page_company(html_text):
    """The company the press release is about (the name under its date), or None."""
    try:
        return _heading(_read(html_text).chunks)[1]
    except Exception:
        return None


def page_date(html_text, page_url):
    """The date of the press release (YYYY-MM-DD) when the page and its address agree, else None."""
    try:
        groups, _ = _heading(_read(html_text).chunks)
        date = _iso(groups) if groups else None
        address = _address_date(page_url)
        return date if date and address is not None and address in ("", date) else None
    except Exception:
        return None


def _isin_rows(parser, isin):
    """Pick the annexure rows of isin. Return (state, rows); rows are (header, row) pairs.

    state is "no_table", "misaligned" (a row of the ISIN does not line up with its header),
    "none" (table read, ISIN not in it) or "rows".
    """
    rows, seen_table = [], False
    for table in parser.tables:
        header = [cell.lower() for cell in table[0]] if table else []
        if "isin" in header and "rating" in header and "facilities" in header:
            seen_table = True
            for row in table[1:]:
                if isin in [cell.strip().upper() for cell in row]:
                    if len(row) != len(header):
                        return "misaligned", []
                    if row[header.index("isin")].strip().upper() == isin:
                        rows.append((header, row))
    if not seen_table:
        return "no_table", []
    return ("rows" if rows else "none"), rows


def _single_row(rows):
    """The one (header, row) the rows agree on (same Rating and Facilities), else None."""
    read = {(row[header.index("rating")], row[header.index("facilities")])
            for header, row in rows}
    return rows[0] if len(read) == 1 else None


def rating_cell(html_text, isin):
    """The Rating cell text (spaces collapsed) of the row parse_press_release reads, or None."""
    try:
        state, rows = _isin_rows(_read(html_text), isin.strip().upper())
        chosen = _single_row(rows) if state == "rows" else None
        return chosen[1][chosen[0].index("rating")] if chosen else None
    except Exception:
        return None


def parse_press_release(html_text, isin, page_url, fetched_at):
    """Return {field name: field} for the Rating of isin on this Acuite press release page.

    ok when the ISIN is in the annexure table; not_found when the table is read and the ISIN is
    not in it; error when the layout is not recognised. Never raises for bad HTML.
    """
    isin = isin.strip().upper()
    try:
        parser = _read(html_text)
        groups, _ = _heading(parser.chunks)
        date = _iso(groups) if groups else None
        address = _address_date(page_url)
        if date is None or address is None or (address and address != date):
            return _all("error", page_url, fetched_at)
        state, rows = _isin_rows(parser, isin)
        if state in ("no_table", "misaligned"):
            return _all("error", page_url, fetched_at)
        if state == "none":
            return _all("not_found", page_url, fetched_at)
        chosen = _single_row(rows)
        if chosen is None:
            return _all("error", page_url, fetched_at)
        header, row = chosen
        symbol = row[header.index("rating")].split("|")[0].strip()
        later = " ".join(row[header.index("rating")].split("|")[1:]).lower()
        if (not SYMBOL.fullmatch(symbol)
                or "withdrawn" in later or "suspended" in later):  # never look live
            return _all("error", page_url, fetched_at)
        return dict(_from_row(row, header, date, page_url, fetched_at),
                    **_reasons(html_text, page_url, fetched_at))
    except Exception:  # bad HTML must never stop the run
        return _all("error", page_url, fetched_at)


def _from_row(row, header, date, page_url, fetched_at):
    as_published = row[header.index("rating")]
    parts = [part.strip() for part in as_published.split("|")]
    values = {
        "rating": parts[0],
        "as_published": as_published,
        "outlook": _pick(parts[1:], lambda part: part in OUTLOOKS),
        "watch": _pick(parts[1:], lambda part: "watch" in part),
        "rating_date": date,
        "instrument": row[header.index("facilities")] or None,
        "rationale_url": page_url,
    }
    return {name: _field(value, "ok" if value else "not_found", page_url, fetched_at)
            for name, value in values.items()}
