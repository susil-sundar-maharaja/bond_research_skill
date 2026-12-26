# Changelog

This project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- Group lists (`group_lists`): a rating agency's own list of the companies it consolidates or combines with the Issuer or its parent. Every company on it is shown as a group company, with the relation its row states ("Subsidiary of ..."), so none can be left out. Before, the Yeemak report showed one group company of nine. `run.py` makes no report until each agency that rates the Issuer, and each rated parent, has its list (or its page with none) and each group company has one search of all six agencies (`group_ratings`).
- Earlier Bonds (`earlier_bonds`): other Bonds the Issuer issued before this one, repaid or running, listed from NSDL India Bond Info, NSE and BSE debt pages, the offer document or a rating agency annexure, each with a payment record: `paid` (only from an NSE or BSE page), `late` or `missed` rows, or "Not found" or "Not checked". A late or missed payment must also be in the Default history on the same date. Shown in a table in section 5, with the words in section 10; never counted in the Risk score or Data coverage. `run.py` makes no report until the list is given (or searched) and each listed Bond with an ISIN has its payments, a page checked or a search naming its ISIN (topic `earlier_bonds`). Before, payments on the Issuer's other Bonds were never looked at Bond by Bond.
- Earlier Bonds, tighter: a late or missed payment quote that says the opposite ("no delay", "has not defaulted", "without delay", "not overdue") or a delay of a filing is refused; "paid after a delay" is late, never missed; a paid quote that says the payment is to come (will, shall, scheduled, payable, "is due") is refused; every quote must be about its own Bond (its ISIN in the quote, the page address or an `isin_quote`); an earlier Bond is issued before this one; a paid row more than a week after maturity is refused; a payment record page is never a site's front page; one Default history event serves one Bond's late or missed rows unless its words name all or none. The section 5 table is short (merged rows, short links), with a line saying what Paid, Late and Missed mean; fetch dates and quotes are in section 10.
- One issue size: when no Bond fact gives the issue size and the Stated purpose does, on NSDL, an exchange or a rating agency page, section 7 shows that size with its source, date and quote. Before, section 7 said "Not checked" while section 8 stated the size. A size given as a Bond fact with a value always wins; a `not_found` one gives way. A size read on a website Bond facts may not come from is not a Bond fact: section 7 says section 8 states it. The bundle contract refuses an issue size left unstated while the purpose's size is usable.
- Group checks, tighter: a group company whose own rating page was read for a list must have its Rating given (or a record that the page states none), so it never reads "no long-term Rating found"; the words of `group_parent_checked` must say who owns the Issuer and may not state a parent; a current row with an old name in brackets is no longer refused.
- `group_parent_checked`: with a stated Issuer Rating, `run.py` makes no report until a parent or holding company is among the group companies, or this page shows the Issuer is owned by people or a government. A group company's newest Rating of an agency is shown even when older than 12 months, marked, counting for no signal. Several searches together may cover the six agencies for a group company.
- A group Rating may give the earlier Rating its page states (`previous`): the report says "upgraded from", "downgraded from" or "outlook was". A Rating from a list of outstanding ratings may give `date_kind: "list"` and the list's month.

- "Rating shown by an exchange or depository": the Rating NSE or BSE shows for the ISIN, when the agency's own page does not hold the Bond. Shown apart with its quotes, never scored.
- Search record (`searches`): the report lists what was searched, and each "Not checked" gives its reason: no search recorded, source unavailable, or searched with no usable fact found.
- NSDL India Bond Info may be cited for the Rating shown for the ISIN and for the object of the issue. SKILL.md gives the steps of the NSDL search, which has no CAPTCHA and now comes first.
- `unit_quote`: a revenue, profit, debt or liquidity figure from a results table whose unit stands only in its heading ("INR in Lakhs") can be given, as filed and never converted.
- `run.py` makes no report from a facts file that leaves a topic with no fact and no search (exit 1).
- A table heading may use the short form "Amt. in Lakhs".
- `unit_quote` also for the capex, debt and operating cash flow figures of the Purpose checks, and an issue size stated in full rupees ("INR 65,00,00,000") is accepted.

- Websites checked: `run.py` makes no report until NSDL, NSE, BSE, the six rating agencies, Moneycontrol, Business Standard and Economic Times were each tried for this Bond, and the report shows how each one went. Each try must quote what the website showed (`saw`), and a web search that finds nothing must be followed by a visit. The same proof is needed for every topic with a gap; filings are looked for on both exchanges. The 30-minute limit is gone. Before, one general search could close a topic with a website never opened.

- One setup question: Step 0 checks Python, the packages and the agent's browser before any search, shows one list and asks once (`scripts/setup_skill.py`). It can give Antigravity, and Codex or Claude Code in a terminal, a browser of their own: a pinned `chrome-devtools-mcp` with a separate Chrome profile. Later runs ask nothing.
- Documents that exist only as files are saved in `reports/downloads/<ISIN>/` of the project (`scripts/downloads.py`), without a question for each file, and deleted once the report is made.

### Removed

- CDSL as a source: its bond search is behind a CAPTCHA.

### Fixed

- `run.py` lists every problem of a facts file in one numbered message, with the topics and websites still missing. Before, it stopped at the first one, and each fix only uncovered the next.
- A refused figure no longer advises `unit_quote` where that key is not allowed.
- `run.py` finds the skill's own virtual environment (`~/.venvs/indian-bond-analyzer`) by itself. Before, an agent that started it with the system Python was told that packages were missing, though they were installed there, and asked to install them again.
- NSE pages at `nseindia.in`, where NSE now sends visitors, are accepted like `nseindia.com`.
- An agency page that does not hold the Bond no longer reads "no Rating exists for this Bond".

### Changed

- Section 5 shows each group company in one short line (relation, Ratings with date and change, or "no Rating found"); a warning gets its own line. The relation words, the lists and the quotes are in section 10. Up to 15 group companies are looked up (was 10); the rest are named in one line as not looked up.
- Group lists, after review: a bracketed aside after a row's name ("(Issuer)") is not part of it; "Subsidiary of X" makes a parent only when X is one company (a full legal name or a known name); a list linked only by rows "Subsidiary of <the Issuer>" gives those rows alone; an LLP and a company of the same name are two; lists that disagree on a direction give a group company (it crashed); an empty `group_entities` beside lists adds nothing. "no Rating found" now reads "no long-term Rating found at the six agencies".
- An abbreviation in brackets may end with ";" ("(YPIPL; ...)"), and a ";" inside brackets no longer ends a clause of a relation quote.

- No browser now means no report. Before, the run went on and showed the browser-only facts as Not checked.
- A document another browser saved elsewhere (for example in `~/Downloads`) is copied into `reports/downloads/<ISIN>/`, never moved or deleted; the agent tells the Reader which originals were left, so the Reader can delete them.
- Reports, the facts file and the bundle are saved in `reports/` in the project folder the agent was opened in, not inside the installed skill folder.

## [1.0.0] - 2026-12-20

First release.

### Added

- Agent Skill `indian-bond-analyzer`: takes an ISIN and writes one source-backed Markdown report, with a short summary. No buy, sell or hold advice.
- Preflight: Python 3.12 or newer and the pinned packages, or no report.
- Ratings from six agencies (CRISIL, ICRA, CARE, India Ratings, Acuité, Infomerics), Rating history and comparison, and Trust signals.
- Default history and Payment-status disclosures, exchange and regulator filings, group companies, warnings stated by the agencies.
- Financials by Issuer type, Issue purpose check, and news from Credible outlets.
- Data coverage, Risk score and Risk band with a breakdown, and a "How to read a Rating" block.
- Evals with golden bonds, a pass bar, and a hand-run live-source check.
- Polite fetcher that obeys robots.txt; license, notice and disclaimer.
