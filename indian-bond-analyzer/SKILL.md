---
name: indian-bond-analyzer
description: Use when the Reader gives an Indian bond ISIN (for example INE... or IN0...) and wants to know how safe the Bond looks. Gathers Ratings, rating history, defaults, financials, news and the stated use of the money from public pages, then writes one source-backed Markdown report in plain English. It shows evidence only: no buy, sell or hold advice.
---

# Indian bond analyzer

Turn one ISIN into one report on how safe an Indian Bond looks, for a Reader who may know nothing about bonds. The scripts check, compute and write the report. You find facts on public pages and report only what you can show.

## The rules that never bend

- Never give buy, sell or hold advice, and never call a Bond a safe purchase. Show the evidence; the Reader decides.
- Never say, suggest or imply fraud, lying or bribery in your own voice. A named credible source (SEBI, a rating agency, an exchange, a credible outlet) may say it: then show its exact words as a quote with its link.
- Never guess. Every number and claim has a source address and a fetch date. A value you did not read is `not_checked`; a page you read that holds nothing is `not_found`. Never estimate, round or fill a gap.
- State only values you read yourself, with the exact words. Never edit a number in the report; the report is made by script, never by hand.
- A quote is one unbroken piece of the page, copied character for character: never shorten a quote with "..." and never retype a figure in it.
- Never write your own scraper or download pages with `curl`, `wget` or a script: read them with your web search, page reader or browser. Never send a made-up browser User-Agent, never call a site's hidden API and never read a site's JavaScript to find one. Only the skill's own scripts fetch pages by code.
- Try each page at most twice, then mark the fact `not_checked` and go on. Spend at most about 30 minutes finding facts, then run the report with what you have.
- Read public pages only, as a person would. Never bypass a CAPTCHA, login, block or certificate warning (ADR 0001). If a page asks for one, stop there and mark it `not_checked`.
- News comes only from a Credible outlet, an exchange, SEBI, RBI or a rating agency. No blogs, forums, social media or rumours.
- Use these terms as they are: Reader, Bond, Issuer, Issuer type, Rating, Rating history, Notch gap, Date gap, Default history, Payment-status disclosure, Trust signal, Risk band, Risk score, Agent-found, Data coverage, Name mismatch, Stated purpose, Purpose check, Cannot verify, Credible outlet, Not found, Not checked.

## Step 0: preflight (always first)

`run.py` runs the preflight itself: Python 3.12 or newer and the packages in `requirements.txt`. If it fails it exits 3, writes no bundle and no report, and prints what is missing.

- On exit 3, stop. Show the Reader the message. Work out their operating system and give the exact install command using the Python path in the message (not plain `python` or `python3`, which may be another Python). Run it only with the Reader's OK, then run `run.py` again.
- If the system Python blocks `pip` (an externally-managed environment) or `pip` is missing, make a virtual environment, install there, and run `run.py` with that Python.
- Produce no report until it passes. Never write a report by hand, and never give a partial one.

## Workflow

Run it from the skill folder: every command below assumes the current directory is the folder that holds this SKILL.md), so that `scripts/` and `reports/` are where the commands say. All files go in `reports/` (it is not tracked by git): the facts file, the bundle and the report.

1. Get the ISIN (and the Issuer name if the Reader gave one: pass it as `--issuer`). Do a first pass with no facts file:
   `python3 scripts/run.py <ISIN> [--issuer NAME] --out reports/first-pass/bundle.json --report-dir reports/first-pass`
   It checks the ISIN and prints "Notes for the agent": what is still to find and where. The first pass report has every section Not checked. It is not the result: never show it to the Reader. Delete `reports/first-pass` when you have read the notes. A Government ISIN (G-sec or State Development Loan) needs only the Bond facts and the News.
2. Find the facts, section by section (below). Read each public page once, find the exact words, and write them in the facts file with their address and the day you read them. Format and examples: `references/facts-file.md`. Where to look: `references/sources.md`.
3. Write `reports/facts.json` and run:
   `python3 scripts/run.py <ISIN> [--issuer NAME] --found reports/facts.json --out reports/bundle.json --report-dir reports`
4. Read the exit code (table below). On exit 1, the message says which part of the facts file is wrong: fix that part and run again. The "Notes for the agent" it prints say what is still missing; look for those, or leave them `not_checked`.
5. When it exits 0, tell the Reader the report path and give the short summary it printed (not the notes). Mention each warning (Name mismatch, old data) in plain words. Then answer follow-up questions (below).

You may run `run.py` again with more facts; each run replaces the bundle and the report for that ISIN and day.

## Exit codes

| Code | Meaning | What you tell the Reader |
|---|---|---|
| 0 | Bundle and report written | The report path and the summary |
| 1 | The facts file, `--out`, `--report-dir`, or the report could not be used or saved | Fix the part the message names, or explain what could not be written; no report exists |
| 2 | Usage error | Fix the command |
| 3 | Preflight failed | The install message; no report |
| 4 | The ISIN is invalid or not supported (equity, for example) | Say it is not a Bond ISIN the skill handles |
| 5 | No Bond found for the ISIN | Say no Bond was found; ask the Reader to check the ISIN |

Only exit 0 leaves a report. An older report file from an earlier run is not a result of this run.

## What to find, section by section

Every value is `agent_found` with `source_url`, `fetched_at` and `quote` (the exact words, at most 300 characters), or `not_found` (read it, nothing there) or `not_checked` (could not read it). `references/facts-file.md` has the shape of each.

### Bond facts (`fields`)

Issuer name, business (bank, hfc, nbfc, other), ownership (government, private), coupon, maturity, security (secured or unsecured), listing (listed or unlisted) and issue size. Read them on NSDL India Bond Info or a CDSL website, in the browser. Never accept terms, cookie banners or sign-ins on the Reader's behalf: if a page asks for one, stop and ask the Reader to open it themselves, or leave the field `not_checked`. The CDSL bond search sits behind reCAPTCHA: never try to solve it; mark the facts `not_checked` and go on. If neither page opens, use an NSE, BSE or rating agency page about this ISIN. Never use a bond-selling site. `issue_size` is the total of all tranches of the ISIN (a Bond is often issued again under the same ISIN): give it only when one sentence or row of a page states that total, or the page shows the ISIN was issued once; never add tranches up yourself. Otherwise leave it `not_checked`. A news headline that itself holds "..." cannot be quoted: leave that item out, never edit it. The script works out the Issuer type from these facts; never give it yourself.

### Ratings

- Acuite and Infomerics: find the press release page (Acuite) or PDF (Infomerics) by web search and give its address under `rating_pages`. The script reads it. Give all the older press releases you find too: they make the Rating history.
- CRISIL, ICRA, CARE, India Ratings: read the agency's own public rationale page and give the Rating exactly as published (symbol, outlook, watch, date, instrument, rationale link, and the agency's strengths, weaknesses and key figures as short headings, never paragraphs). Never merge agencies or convert one agency's symbol to another's scale.
- Brickwork is not one of the agencies the report holds. If you find a Brickwork Rating, tell the Reader in a line; it is not in the report.
- If an agency has no Rating of this Bond and you read its page to be sure: `not_found` with that page. A search that finds nothing is `not_checked`.

### Rating history

For each agent agency, find older Rating actions (not the current one): each with `rating_date` and `action` (assigned, reaffirmed, upgraded, downgraded, withdrawn, Issuer Not Cooperating), plus rating and instrument if stated. Use an empty list only when you read the history and there are none.
The agency's rating history table counts: give each dated row, with `rating` (the symbol only) and no `action` when the table states none.

### Unaccepted ratings (Trust signals)

Read the public unaccepted-ratings page of CRISIL, ICRA, CARE and Acuite for this Issuer. Give each row under `trust_signals.unaccepted`, or `unaccepted_status` when you read them and found none. The other Trust signals are worked out by script.

### Warnings stated by the agencies (`stated_warnings`)

For each agency with a current Rating, read the rationale of that Rating (its rationale link, or the page the Rating was read on) and quote, word for word, each sentence of its weakness or challenge text (for example under "Weaknesses" or "Credit challenges") that states one of these weaknesses of the Issuer itself as a present or past fact: covenant breach, refinancing risk, liquidity stress, asset quality stress or capital weakness. Never quote from "Rating sensitivities" (upward or downward factors) or any sentence with if, could, would, may, might, should, unless or any, or with a negation (no, not, nil, without, never, none, absence, nobody, cannot, neither, nor, zero, a contraction such as "didn't", free of); never a strength, market context or an annexure table; never an older rationale; and never paraphrase. The script checks the words each category needs and refuses the rest, but the words are only a floor: a sentence that holds them and is not a weakness of the Issuer must not be given. Give an empty list only when you read every current rationale and none states such a weakness. The report shows each quote as the agency's own words, never judged.

### Default history and Payment-status disclosures

Look on BSE and NSE announcements, rating agency pages and credible outlets for recorded defaults and payment delays (date, kind: default or payment_delay, short description). Look for the Issuer's SEBI LODR Regulation 57 payment-status filings on BSE or NSE (due date, status as filed). Give rows, or the matching `..._status` marker when you read the page and found none. A Rating of D is added by the script. Never describe cause or blame.

### Exchange and regulator filings (`issuer_filings`)

Search the Issuer's corporate announcements on NSE and BSE of the last 12 months, and SEBI and RBI orders about the Issuer, on public pages. Give each filing that is one of these: a covenant breach (such as an intimation of breach of covenant under Regulation 51), a change to debt terms (an extension, revision, restructuring, rollover or deferral of maturity, terms, redemption or repayment), an auditor event (resignation, or a qualified, modified, adverse or disclaimer opinion), an insolvency proceeding (an NCLT or IBC petition or application filed or admitted) or a regulator action (an RBI or SEBI penalty, order, restriction, moratorium, direction, show cause notice or divergence). Quote the filing's subject line, or one sentence of it, verbatim, with its filing date; never summarise or judge it. A delay or default in payment goes in the Default history or payment status (`defaults`), never here. A quote that names a non-payment in other words (non-payment, not paid, overdue, unpaid, failure to pay) is refused the same way. When one filing states both a payment delay and a covenant breach, give the delay in the Default history and give the breach here only from a sentence of the filing that states it without those words; never reword a quote to drop them. The same words as for the stated warnings are refused (conditions, rating sensitivities, negations). The script checks the words each category needs and refuses the rest; the words are only a floor, so give only filings about the Issuer itself. If you searched and found none, give an empty list with `issuer_filings_checked` (the page you searched); if you could not search, leave it out.

### Group companies (`group_entities`)

Some Issuers show their trouble first through a group company: a sister company's late payment, a parent's rating cut, a subsidiary's rationale naming refinancing risk at the Issuer. Look in the Issuer's rating rationales (text on the group, the parent, support, the shareholding or the holding company) and in its offer document for its parent, holding company, subsidiaries and sister or group companies. For each one, quote verbatim one sentence, on a rating agency, NSE, BSE, SEBI or RBI page, that names both the Issuer and that company and joins them with the relation word in one clause, such as "X is a wholly owned subsidiary of Y", "Y is the parent of X", "its holding company, Y" or "X and Y are group companies", with nothing but small words, a year or a bracketed aside between the first name and the relation word, and the relation as it stands now (never "formerly" or "erstwhile"). The relation you give must match the sentence's direction: subsidiary when the company is the Issuer's child, parent or holding_company when the Issuer is its child, sister or group_company for words with no direction (sister, group company, affiliate). A name counts as its legal name or an abbreviation a quote states in brackets right after it ("IL&FS Financial Services Ltd. (IFIN)"). Never infer a relation from a shared name: two companies called "Acme" are not a group until a page says so. Two exceptions, both still quoted: a sentence of the company's own rating rationale (list that Rating too) may name only the Issuer ("at the holding companies, X"), when that page names the company: give `entity_quote`, its heading or a sentence with its full name, or a Rating quote that names it; and a sister or group company may be related through a parent you list (give `via`), quoting a sentence that states it is a subsidiary or group company of that parent, one hop only. Never list the Issuer under a short name or abbreviation. A relation is a standing fact, so its page may be of any date. Then, from that company's own pages, give its long-term Ratings as published and its warnings: a payment delay or default, refinancing risk, liquidity stress, a covenant breach, an insolvency proceeding or a rating cut, each quoted verbatim with its date; only the 12 months to the run day, at most 10 companies and 5 warnings each. The guards of the stated warnings apply (no condition, rating sensitivity or negation). A payment delay or rating cut that names the Issuer is its own record: give it in `defaults` or the Ratings, not here. Never list the Issuer itself. The script works out the group signals; the report says the evidence is about other companies. If you searched and found none, give an empty list with `group_entities_checked` (the page you searched); if you could not search, leave it out.

### Financials

Read the Issuer's rating rationale or its results on BSE or NSE. The figures depend on the Issuer type:

- normal company or PSU: revenue, profit, debt, gearing, debt to equity, interest cover, liquidity
- NBFC or HFC: GNPA and capital adequacy
- bank: GNPA, CRAR and NIM
- Government: none (credit analysis does not apply)

Give each as the source states it, with unit and period. A figure for another date has its own `period_end`. Figures older than 12 months get an old-data warning from the script.

### Issue purpose (Stated purpose)

Find the offer document (prospectus, Key Information Document or placement memorandum) on BSE or NSE. Read the objects of the issue. Give each object as an exact quote with its share if the document states one. Quote only items that say what the money is for, never restriction clauses ("shall not be used for ..."). Also give the Issuer's earlier issues with their dates and objects, and capex, total debt and operating cash flow for the periods before and after the issue (each as stated, never estimated). If the document states no objects, give `this_issue` as `not_found` with its address; the report then says the Stated purpose is missing.

### News

Search the web for news about the Issuer and this ISIN from the last 12 months, about 10 items at most. Only a Credible outlet, an exchange, SEBI, RBI or a rating agency. Each item: category (results, rating_action, legal_or_default, issue_related), outlet, date, address, fetch date and the exact headline. Never summarise or judge a headline. If you searched and found nothing, give `not_found` with a credible page you checked; if you could not search, leave it out.

An item may also give a `signal` (`references/facts-file.md` lists them and their words: payment trouble, legal or lender action, funding stress, management or auditor exit, regulator action, a rating cut by an agency outside the six). Give one only when the exact headline itself states that event as a reported fact and names the Issuer: its name, or a short name you give in `news_names` with a quote of a credible page showing it is this Issuer. Never give a signal for news about a sector, a parent or a group company; for a headline with a word of wrongdoing (fraud, scam, raid, probe, arrest, ED, CBI, money laundering, diversion of funds, evergreening, a tax search), which is shown as news with no signal; for a forecast, a condition or a question; or for a Rating cut by one of the six agencies (it is in the Ratings already). Never paraphrase or reword a headline so it holds the words: quote the exact headline or give no signal. The script checks the words and refuses the rest; a signal is counted from the words of the headline, not a judgement of the news.

## Giving the result

Show the Reader the summary and the report path. Do not retell the report. Keep it in plain English: short sentences, no jargon without a one-line explanation. If the Risk band is "Insufficient data" or "Not applicable", say that, and why. Say what could not be checked. Always say it is not advice. Remind the Reader that Ratings and financials change, and that they can run this check again on the Bond about every three months.

Never describe the report as a recommendation, and never say what the Reader should do with the Bond. The report's "Before you buy, check these" list holds things to check, nothing more.

## Follow-up questions

Answer only from the report and the bundle. Quote the line and its source link. If the answer is not there, say so; do not use memory or guess. You may run `run.py` again with more facts if the Reader asks you to look further.

## Translation

If the Reader asks for another language, translate the prose of the report and the summary. Keep Rating symbols, ISINs, numbers, URLs and exact quotes as published. A quote may get a translation beside it, marked as a translation; the original stays. Translate only: add no claims, no advice and no new numbers. The English report file stays the record; give the translation in chat or beside it, never in its place. Never change its facts, and keep "Agent-found", "Not found" and "Not checked" clear in the new language.

## Reference files

- `references/facts-file.md`: the facts file, section by section, with examples.
- `references/example-facts.json`: a complete example facts file (made-up values).
- `references/sources.md`: where to look, and which pages the script or only you may read.
- `references/report.md`: what each report section holds and how statuses are worded.
- `references/risk-rubric.md`: how the Risk score, Risk band and Data coverage are worked out.
- `DISCLAIMER.md`: the disclaimer the report ends with.
