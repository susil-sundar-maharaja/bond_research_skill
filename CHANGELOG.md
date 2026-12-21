# Changelog

This project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- "Rating shown by an exchange or depository": the Rating NSE or BSE shows for the ISIN, when the agency's own page does not hold the Bond. Shown apart with its quotes, never scored.
- Search record (`searches`): the report lists what was searched, and each "Not checked" gives its reason: no search recorded, source unavailable, or searched with no usable fact found.
- NSDL India Bond Info may be cited for the Rating shown for the ISIN and for the object of the issue. SKILL.md gives the steps of the NSDL search, which has no CAPTCHA and now comes first.
- `unit_quote`: a revenue, profit, debt or liquidity figure from a results table whose unit stands only in its heading ("INR in Lakhs") can be given, as filed and never converted.
- `run.py` makes no report from a facts file that leaves a topic with no fact and no search (exit 1).

- Websites checked: `run.py` makes no report until NSDL, NSE, BSE, the six rating agencies, Moneycontrol, Business Standard and Economic Times were each tried for this Bond, and the report shows how each one went. Each try must quote what the website showed (`saw`), and a web search that finds nothing must be followed by a visit. The same proof is needed for every topic with a gap; filings are looked for on both exchanges. The 30-minute limit is gone. Before, one general search could close a topic with a website never opened.

### Removed

- CDSL as a source: its bond search is behind a CAPTCHA.

### Fixed

- NSE pages at `nseindia.in`, where NSE now sends visitors, are accepted like `nseindia.com`.
- An agency page that does not hold the Bond no longer reads "no Rating exists for this Bond".

### Changed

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
