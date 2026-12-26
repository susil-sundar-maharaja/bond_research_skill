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
- Never write your own scraper or download pages with `curl`, `wget` or a script: read them with your web search, page reader or browser. Saving a document with the browser is allowed ("Saved documents"). Never send a made-up browser User-Agent, never call a site's hidden API and never read a site's JavaScript to find one. Only the skill's own scripts fetch pages by code.
- Try each page at most twice, then mark the fact `not_checked`, record the search as `unavailable` and go on. There is no time limit: finish every website and every topic, however long it takes, and never write a record in place of a look. Search every topic once before you go deep into one, and never stop while a topic has no search: the script makes no report from such a facts file.
- Read public pages only, as a person would. Never bypass a CAPTCHA, login, block or certificate warning (ADR 0001). If a page asks for one, stop there and mark it `not_checked`.
- News comes only from a Credible outlet, an exchange, SEBI, RBI or a rating agency. No blogs, forums, social media or rumours.
- Use these terms as they are: Reader, Bond, Issuer, Issuer type, Rating, Rating history, Notch gap, Date gap, Default history, Payment-status disclosure, Trust signal, Risk band, Risk score, Agent-found, Data coverage, Name mismatch, Stated purpose, Purpose check, Cannot verify, Credible outlet, Not found, Not checked, Exchange-shown Rating, Search record.

## Step 0: setup and preflight (always first)

The skill needs three things: Python 3.12 or newer, the packages in `requirements.txt`, and a browser you can use. Check all three before the first pass and before any search.

1. **Look at your own tools for a browser:** one that can open a page, type, click and take a screenshot. A web search tool is not a browser, and neither is a tool that only returns the text of a page. A script cannot see your tools, so be honest here. Do not search for anything yet.
2. **Run the setup check** (plain `python3`; `py` on Windows; do not look for other environments):
   `python3 <skill folder>/scripts/setup_skill.py --agent <antigravity, codex, claude-code or other> --browser <yes or no>`
   It changes nothing. It prints `Ready.` or one list of what is missing and what it would do.
3. **When it prints a list, ask once.** Show the Reader the whole list in plain English and ask for one OK. If it names something the script cannot install (Python, Node.js, Google Chrome), add to the same question how you would install it on their system (`references/browser-setup.md`). Do nothing before the OK, and nothing that was not on the list. If what is missing is a browser that must be turned on in the app's settings, or your agent cannot be set up at all, there is nothing to ask: tell the Reader what to turn on and stop.
4. **On the OK,** install those first, then run the same command with `--go` added (after installing Python, start it with the full path of the new Python). It does the steps on the list and leaves everything else as it is.

| Setup exit code | Meaning | What you do |
|---|---|---|
| 0 | Ready | Go on, and ask nothing |
| 1 | A step failed | Stop: say in plain words what is missing. No report |
| 2 | The command was wrong | Correct it and run it again |
| 3 | Something is missing, nothing was changed | Ask once (point 3) |
| 4 | Set up, but this chat has no browser tools | Stop: ask the Reader to open a new chat, and give the exact line to type there: `Use the indian-bond-analyzer skill: how safe does <ISIN> look?` If the browser is missing there too, they restart the app once. If it is still missing after that, say that the browser could not start. No report |

- If the Reader says no, or the setup fails: stop, say what is missing, and write no report. Never offer to go on without a browser, from pasted text, or from an old facts file.
- A browser that works but cannot open one website is not a setup failure: record that website as `unavailable` and go on.
- `run.py` checks Python and the packages again on every run and finds the skill's own environment (`.venvs/indian-bond-analyzer` in the Reader's home folder) by itself. On exit 3, go back to point 2.
- Produce no report until the preflight passes. Never write a report by hand, and never give a partial one.

## Workflow

Run it from the Reader's project root: the folder the agent was opened in (the current directory when you start). All files go in `reports/` there: the facts file, the bundle and the report. Never save them in the skill folder, where an update would delete them. In the commands below, `<skill folder>` is the full path of the folder that holds this SKILL.md (quote it if it has a space); `scripts/`, `references/` and `requirements.txt` are in it. Do not `cd` into it.

1. Get the ISIN (and the Issuer name if the Reader gave one: pass it as `--issuer`). Do a first pass with no facts file:
   `python3 <skill folder>/scripts/run.py <ISIN> [--issuer NAME] --out reports/first-pass/bundle.json --report-dir reports/first-pass`
   It checks the ISIN and prints "Notes for the agent": what is still to find and where. The first pass report has every section Not checked. It is not the result: never show it to the Reader. Delete `reports/first-pass` when you have read the notes. A Government ISIN (G-sec or State Development Loan) needs only the Bond facts and the News.
2. Find the facts, section by section (below). Read each public page once, find the exact words, and write them in the facts file with their address and the day you read them. Format and examples: `references/facts-file.md`. Where to look: `references/sources.md`.
3. Write `reports/facts.json` and run:
   `python3 <skill folder>/scripts/run.py <ISIN> [--issuer NAME] --found reports/facts.json --out reports/bundle.json --report-dir reports`
4. Read the exit code (table below). On exit 1, the message lists every part of the facts file that is wrong, numbered, with any topic or website still missing: fix all of them, then run again. The "Notes for the agent" it prints say what is still missing; look for those. If it says "Not finished", no report was made: search each topic and try each website it names, then add the facts or the search record. The warnings "No search is recorded" and "These websites were not tried" must not be in a report you give the Reader.
5. When it exits 0, tell the Reader the report path and give the short summary it printed (not the notes). Mention each warning (Name mismatch, old data) in plain words. Then answer follow-up questions (below).

You may run `run.py` again with more facts; each run replaces the bundle and the report for that ISIN and day.

## Exit codes

| Code | Meaning | What you tell the Reader |
|---|---|---|
| 0 | Bundle and report written | The report path and the summary |
| 1 | The facts file, `--out`, `--report-dir`, or the report could not be used or saved | Fix the part the message names, or explain what could not be written; no report exists |
| 2 | Usage error | Fix the command |
| 3 | Preflight failed | Go back to Step 0; no report |
| 4 | The ISIN is invalid or not supported (equity, for example) | Say it is not a Bond ISIN the skill handles |
| 5 | No Bond found for the ISIN | Say no Bond was found; ask the Reader to check the ISIN |

Only exit 0 leaves a report. An older report file from an earlier run is not a result of this run.

## What to find, section by section

Every value is `agent_found` with `source_url`, `fetched_at` and `quote` (the exact words, at most 300 characters), or `not_found` (read it, nothing there) or `not_checked` (could not read it). `references/facts-file.md` has the shape of each.

### Websites every run must try

Do this first, yourself, before any other search and without being asked. Work down the list one website at a time and write each record the moment you have looked, not at the end. The script makes no report until every website was tried with proof, and the report shows the Reader how each went.

| Website | How to try it, and the words to record as `looked_at` |
|---|---|
| NSDL India Bond Info | In your browser, its own search (steps below): `<ISIN> on indiabondinfo.nsdl.com` |
| NSE, BSE | In your browser, the website's own search for the ISIN; read the credit rating on the Bond's page: `<ISIN> on nseindia.com`, `<ISIN> on bseindia.com` |
| Acuite, Infomerics, CRISIL, ICRA, CARE, India Ratings | A web search held to each agency's site: `site:acuite.in <Issuer name>`, `site:infomerics.com ...`, `site:crisilratings.com ...`, `site:icra.in ...`, `site:careratings.com ...`, `site:indiaratings.co.in ...`. Open what it finds. |
| Moneycontrol, Business Standard, Economic Times | A web search held to each: `site:moneycontrol.com <Issuer name>`, `site:business-standard.com ...`, `site:economictimes.indiatimes.com ...` |

1. **Two ways.** `site:` is a web search held to one website (if your tool takes a list of allowed websites, use that and record the same words). ` on ` is the website's own search in your browser. When a web search finds nothing or one way fails, record that, then use the other way: some search tools ignore `site:` and answer from other websites, or refuse Moneycontrol and Economic Times. The search box may be behind a magnifier icon. If a website's own search is broken or needs a sign-in, record `unavailable` with its error: never guess a search address. Only a page you read, or the website's own search finding nothing, closes a website in one step (NSDL has only its own search).
2. **Proof.** Every record needs `saw`: the exact words that came back. Copy the first result's title, the website's own "no results" line, or the error message. For a page you read, copy words that hold the Issuer's name or the ISIN. One record is for one website, with its own words: if two websites show the same line, add the search words or the page title shown beside it. Never write `saw` from memory and never record a look you did not take. The report shows the Reader these words.
3. **Open what you find.** `read` means you opened a page about this Bond or Issuer. `nothing_found` means the website answered and has nothing ("No Records", "No record found", or only other companies), also when you opened its page to see that. If a website's own search gives nothing, check that the search works with an ISIN or name you know it holds.
4. **Reading.** If the text reader shortens or rewrites a page, take the exact words from the browser. For a PDF or a zip, see "Saved documents" below. Quote the cells of a table row in the order shown, with single spaces (NSDL shows `AAA` and `Stable` in two cells: the rating is `AAA Stable`). NSE now opens at `nseindia.in`: cite the address you opened. Its home page sometimes fails: the filings are at `https://www.nseindia.com/companies-listing/corporate-filings-announcements` (choose Debt).
5. **News you read.** When a news website has pages about the Issuer from the last 12 months, give their headlines under `news`; a visit alone is not the News.
6. **The newest page.** For each agency that rates the Issuer, open its page for the company, not only the first search result, and use the latest press release: its figures and its Rating watch may have changed. A release about the Issuer's bank loans still gives newer Financials, though its Rating is not this Bond's. When NSDL or an exchange shows a Rating change newer than the release you read, look for that newer release and use it. If you cannot find it, tell the Reader its date in your closing message.

One general web search counts for no website, and a front page does not either. Use the whole Issuer name, or the ISIN. A website a fact is cited from needs no record (NSE and BSE do, unless the address holds the ISIN: a filing of the Issuer is not a lookup of the Bond). A Government bond needs only NSDL and the three news sites.

### Saved documents

Some filings, press releases and offer documents exist only as a PDF or a zip. If your browser shows one so that you can read it, read it there. Otherwise save it with the browser.

- Save a document only for a topic that is still open, and only from the websites this skill uses. Never save the same document twice: look at the list first.
- After each one, run `python3 <skill folder>/scripts/downloads.py <ISIN>`. It moves what the skill's own browser saved into `reports/downloads/<ISIN>/` of the project and lists every document there. If your browser saved it somewhere else, add the full path of that file at the end of the command; the file is copied and the original is left in place. Give only a PDF or zip that this run saved, never another file of the Reader: the copy is deleted after the report. Check that each document names this Issuer or ISIN before you use it. At the end, tell the Reader in one line which original files you left in their Downloads folder, so they can delete them.
- The browser that Step 0 sets up saves a PDF as soon as its address is opened, and its tool may then say `net::ERR_ABORTED`. That is not a failed page: run the command above and look at the list.
- Never ask the Reader about each file: the setup question says that public documents are saved there. If no setup was needed, say it once in a line.
- Read a PDF with a PDF text tool, or with the `pypdf` package through the Python that the setup check names. A scanned page has no text: read it as an image. Unpack a zip in the same folder.
- `source_url` is always the web address of the document, never the path of the saved file.
- When `run.py` has made the report from your facts file, it deletes that folder itself. If no report was made, the documents stay for the next try. Never delete or move any other file.

### Bond facts (`fields`)

Issuer name, business (bank, hfc, nbfc, other), ownership (government, private), coupon, maturity, security (secured or unsecured), listing (listed or unlisted) and issue size. Read them on NSDL India Bond Info, in the browser.

NSDL India Bond Info has no CAPTCHA: always look the Bond up there first, before any other site. Open `https://www.indiabondinfo.nsdl.com/`, keep "ISIN" in the search box on the home page, type the ISIN and press Search (the Data & Reports pages are not this search). Then open the tabs on the left one at a time, waiting for each to load: Issuer Details, Instrument details (security, seniority, issue size, object of the issue), Coupon Details, Credit Rating Details, Listing Details, Default Details. If the browser's text reader gives nothing (the page is in a frame), read it from a screenshot. No Bond has an address of its own there: cite `https://www.indiabondinfo.nsdl.com/`. Record the lookup under `searches` as `<ISIN> on indiabondinfo.nsdl.com`. Only when the search is rejected or the site does not open, record it as `unavailable` and go on.

Never accept terms, cookie banners or sign-ins on the Reader's behalf: if a page asks for one, stop and ask the Reader to open it themselves, or leave the field `not_checked`. Do not use CDSL: its bond search sits behind a CAPTCHA, so it is no source here. If NSDL does not open, use an NSE, BSE or rating agency page about this ISIN. Never use a bond-selling site. `issue_size` is the total of all tranches of the ISIN (a Bond is often issued again under the same ISIN): give it only when one sentence or row of a page states that total, or the page shows the ISIN was issued once; never add tranches up yourself. Otherwise leave it `not_checked`. A news headline that itself holds "..." cannot be quoted: leave that item out, never edit it. The script works out the Issuer type from these facts; never give it yourself.

### Ratings

- Acuite and Infomerics: find the press release page (Acuite) or PDF (Infomerics) by web search and give its address under `rating_pages`. The script reads it. Give all the older press releases you find too: they make the Rating history.
- CRISIL, ICRA, CARE, India Ratings: read the agency's own public rationale page and give the Rating exactly as published (symbol, outlook, watch, date, instrument, rationale link, and the agency's strengths, weaknesses and key figures as short headings, never paragraphs). Never merge agencies or convert one agency's symbol to another's scale.
- Brickwork is not one of the agencies the report holds. If you find a Brickwork Rating, tell the Reader in a line; it is not in the report.
- Exchange-shown Rating (`exchange_ratings`): always open the NSE or BSE page of this ISIN too, and its Credit Rating Details on NSDL (cite `https://www.indiabondinfo.nsdl.com/`). They often show the credit rating and the agency, also when the agency's latest press release is older than the Bond or does not name its ISIN. Give it as shown, with the words that hold the agency and the Rating and the words that hold the ISIN. The report shows it apart from the agencies' own Ratings and never scores it. Never put it under `ratings`, and never tell the Reader that a Bond is unrated when an exchange shows a Rating.
- A press release that does not name this ISIN is about another Bond or a bank loan of the Issuer: never take its Rating for this Bond.
- If an agency has no Rating of this Bond and you read its page to be sure: `not_found` with that page. A search that finds nothing is `not_checked`.

### Search record (`searches`)

Record each search you make: the topic, the exact search words or the page address, the day, and how it ended (`read`, `nothing_found` or `unavailable`). The topics are the Bond facts, each of the six agencies, the stated warnings, the default history, the payment status, the filings, the group companies, the financials, the issue purpose and the news, and `group_ratings`, one search of all six agencies for each group company. A topic with no fact and no search stops the report. Every record needs `saw`, the exact words that came back; without it the topic stays open. A look that failed (`unavailable`) needs a second, different look. The payment status, the filings and the issue purpose are looked for on the exchanges: a page read on NSE or BSE, or a look on both (`<Issuer name> on nseindia.com`, `<Issuer name> on bseindia.com`). Record only what you really did: the report lists every search for the Reader. "Not searched" is not a record: go and look.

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

Search the Issuer's corporate announcements on NSE and BSE of the last 12 months (go through every page of the list, not only the first; read the subject lines, then open the ones that fit), and SEBI and RBI orders about the Issuer, on public pages. Give each filing that is one of these: a covenant breach (such as an intimation of breach of covenant under Regulation 51), a change to debt terms (an extension, revision, restructuring, rollover or deferral of maturity, terms, redemption or repayment), an auditor event (resignation, or a qualified, modified, adverse or disclaimer opinion), an insolvency proceeding (an NCLT or IBC petition or application filed or admitted) or a regulator action (an RBI or SEBI penalty, order, restriction, moratorium, direction, show cause notice or divergence). Quote the filing's subject line, or one sentence of it, verbatim, with its filing date; never summarise or judge it. A delay or default in payment goes in the Default history or payment status (`defaults`), never here. A quote that names a non-payment in other words (non-payment, not paid, overdue, unpaid, failure to pay) is refused the same way. When one filing states both a payment delay and a covenant breach, give the delay in the Default history and give the breach here only from a sentence of the filing that states it without those words; never reword a quote to drop them. The same words as for the stated warnings are refused (conditions, rating sensitivities, negations). The script checks the words each category needs and refuses the rest; the words are only a floor, so give only filings about the Issuer itself. If you searched and found none, give an empty list with `issuer_filings_checked` (the page you searched); if you could not search, leave it out.

### Group companies (`group_entities`, `group_lists`, `group_parent_checked`)

Some Issuers show their trouble first through a group company: a sister company's late payment, a parent's rating cut, a subsidiary's rationale naming refinancing risk at the Issuer. Find every one, step by step:

1. **The agencies' lists.** Open the Issuer's own rating rationale on each agency that rates it (the page its Rating was read on). Find its list of the companies it consolidates or combines: an annexure such as "List of entities consolidated", or a sentence such as "has combined the business and financial risk profile of A, B and C". Give it under `group_lists`, verbatim: the heading (or the sentence) and every row, each with its name and its rationale ("Subsidiary of ...", or null when blank). Never leave out a row. A rationale with no such list is given with `rows: []` and `saw`, the page's own words (its title).
2. **The parent.** Read the Issuer's rationale on its analytical approach, the support it assumes, its promoters and its shareholding. When it names a parent or holding company, open the parent's own rating rationale and give its list the same way, and the Rating that page states: it often names the whole group. When the Issuer is owned by people or a government, with no company above it, give `group_parent_checked` with the words of that page. The report is not made until one of the two is given.
3. The script makes every company on these lists a group company by itself, with the relation its row states, and reads a row's name without a bracketed aside at its end ("(Issuer)"). A list counts only when it names the Issuer, is on the Issuer's own rating page, or names a parent already shown (one hop); a list linked only by rows "Subsidiary of <the Issuer>" gives those rows alone. Never infer a relation from a shared name: two companies called "Acme" are not a group until a page says so.
4. **Ratings of each company.** For each group company, make one web search of all six agencies, `<company> site:acuite.in OR site:infomerics.com OR site:crisilratings.com OR site:icra.in OR site:careratings.com OR site:indiaratings.co.in` (or, where the search has no OR, several searches or `<company> on <website>` lookups that together cover the six), and record each in `searches` under topic `group_ratings` with `saw`. Give what you find as an item `{name, ratings, warnings}` in `group_entities` (no relation needed for a listed company): long-term Ratings as published on that agency's site, each with its date, and, when the same page states it, `previous`, the last different Rating before it. India Ratings' "List of Outstanding Ratings" gives no action date: give `date_kind: "list"` and the list's date. Give each agency's newest Rating even when it is older than 12 months: the report marks it and does not count it. Never read a group company's Rating from the Issuer's own rating page.
5. **Warnings**, from that company's own pages: a payment delay or default, refinancing risk, liquidity stress, a covenant breach, an insolvency proceeding or a rating cut, each quoted verbatim with its date, only in the 12 months to the run day; at most 15 companies are looked up and 5 warnings each. No condition, rating sensitivity or negation. A payment delay or rating cut that names the Issuer is its own record: give it in `defaults` or the Ratings.
6. **A company on no list** (found in the rationale's text or the offer document): give an item with `relation` and one sentence verbatim, on a rating agency, NSE, BSE, SEBI or RBI page, that names both the Issuer and that company and joins them with the relation word in one clause ("X is a wholly owned subsidiary of Y", "Y is the parent of X", "its holding company, Y", "X and Y are group companies"), with the relation as it stands now (never "formerly"). The relation must match the sentence's direction: `subsidiary` when the company is the Issuer's child, `parent` or `holding_company` when the Issuer is its child, `sister` or `group_company` otherwise. A name counts as its legal name or an abbreviation a quote states in brackets right after it ("IL&FS Financial Services Ltd. (IFIN)"). A sentence of the company's own rationale may name only the Issuer when you also give that Rating and `entity_quote`; a sister may be related through a listed parent (`via`), one hop only. Such an item wins on the relation.

Never list the Issuer itself, also not under a short name. The script works out the relations, the change of each Rating and the group signals; the report says the evidence is about other companies. If you searched and found none, give an empty `group_entities` with `group_entities_checked` (the page you searched); if you could not search, leave it out.

### Earlier Bonds (`earlier_bonds`)

Other Bonds the Issuer issued before this one, repaid or running, and how each was paid. Find every one, step by step:

1. **Where the Bonds are listed.** NSDL India Bond Info (on its home page choose "Company" in the search list, type as much of the Issuer's name as the box takes, wait a few seconds, click in the box and press Enter, pick the Issuer from the list that opens and press Search: the page then lists every ISIN of the Issuer; never use "Advance Search", which asks for a CAPTCHA; if the list shows an error, press Refresh, try once more later in the run, then use the other sources); the Issuer's NSE and BSE debt pages; the offer document's list of outstanding debentures; and a rating agency's annexure that lists ISINs. Give each Bond with its `isin` (null when the source gives none), `issue_date`, `maturity_date`, the page and the exact words that show it. At most 20; give `earlier_bonds_complete` as false when the source holds more. If the Issuer has none, give an empty list with `earlier_bonds_checked` (the page you checked).
2. **Payments of every earlier Bond.** The Issuer's SEBI LODR Regulation 57 filings on NSE and BSE show whether each interest or principal payment was made. Check EVERY earlier Bond's payments, one by one, never a few: search each ISIN there. Give each payment as a row under that Bond's `payments`: `paid` (only from an NSE or BSE page, and not more than a week after the Bond matured: later is `late`), `late` or `missed`, with its date and the exact words. Quote the sentence that says it happened: "no delay", "not defaulted" or a delay of a filing is refused, and "paid after a delay" is `late`, never `missed`. The words must be about that Bond: the quote (or the page address) holds its ISIN, else add `isin_quote`, the words of the same page that hold it. A listing quote holds the Bond's own ISIN too. When the page shows no payment record, give `payments_checked` (the page you read). A Bond with neither reads Not checked, and `run.py` wants a search record naming its ISIN under topic `earlier_bonds`.
3. **A late or missed payment is also a default or a payment delay**: add it to `defaults.events` on the same date, or the file is refused. The Risk score counts it there, once. The earlier Bonds themselves are not counted in the Risk score or Data coverage.
4. Never say a Bond was "paid properly" or judge a record: a missing payment record does not show that a payment was made or missed. The report shows each Bond in one table row in section 5, with the words in section 10.

### Financials

Read the Issuer's rating rationale or its results on BSE or NSE. The figures depend on the Issuer type:

- normal company or PSU: revenue, profit, debt, gearing, debt to equity, interest cover, liquidity
- NBFC or HFC: GNPA and capital adequacy
- bank: GNPA, CRAR and NIM
- Government: none (credit analysis does not apply)

Results filed on BSE or NSE often state the unit only in the table's heading ("INR in Lakhs"). Give the number as it stands in the table and the heading's words as `unit_quote`; never convert it. Take the number from the column of the period you give.

Give each as the source states it, with unit and period. A figure for another date has its own `period_end`. Figures older than 12 months get an old-data warning from the script.

### Issue purpose (Stated purpose)

Find the offer document (prospectus, Key Information Document or placement memorandum) on BSE or NSE. Read the objects of the issue. Give each object as an exact quote with its share if the document states one. Quote only items that say what the money is for, never restriction clauses ("shall not be used for ..."). Also give the Issuer's earlier issues with their dates and objects, and capex, total debt and operating cash flow for the periods before and after the issue (each as stated, never estimated). Each needs its unit; when only the heading of its table states it, give the number as it stands there and the heading's words as that figure's `unit_quote`, and never convert it. An issue size or a share takes no `unit_quote`; an issue size the document states in full rupees ("INR 65,00,00,000") is given as written. If you cannot read the offer document, use the "Object of the issue" in NSDL's Instrument details, with its allotment date as `issue_date` and no `issue_size` or `share`; the report names it as NSDL's record. A blank there is `not_checked`, never `not_found`. The issue size you give in `this_issue` also fills the Bond fact issue size when you gave none or gave `not_found` (section 7 then shows it with its source and quote); one you gave under `fields` with a value always wins. When this_issue was read on a website Bond facts may not come from, it is not taken as a Bond fact: section 7 says section 8 states it. If the document states no objects, give `this_issue` as `not_found` with its address; the report then says the Stated purpose is missing.

### News

Search Moneycontrol, Business Standard and Economic Times one by one (see "Websites every run must try"), then the wider web, for news about the Issuer and this ISIN from the last 12 months, about 10 items at most. Only a Credible outlet, an exchange, SEBI, RBI or a rating agency. Each item: category (results, rating_action, legal_or_default, issue_related), outlet, date, address, fetch date and the exact headline. Never summarise or judge a headline. If you searched and found nothing, give `not_found` with a credible page you checked; if you could not search, leave it out.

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
- `references/browser-setup.md`: what the setup does in each agent, and what to do when it fails.
- `references/sources.md`: where to look, and which pages the script or only you may read.
- `references/report.md`: what each report section holds and how statuses are worded.
- `references/risk-rubric.md`: how the Risk score, Risk band and Data coverage are worked out.
- `DISCLAIMER.md`: the disclaimer the report ends with.
