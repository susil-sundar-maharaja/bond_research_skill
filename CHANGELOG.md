# Changelog

This project uses [semantic versioning](https://semver.org/).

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
