# Changelog

This project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added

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
