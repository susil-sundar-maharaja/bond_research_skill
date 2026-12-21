# Where to look

The agent reads only public pages, found by normal web search or opened as a person would, one page at a time. It never bypasses a CAPTCHA, login, block or certificate warning, never crawls or mirrors a site, and quotes only short exact words with the link (ADR 0001, rules.md rule 5).

"Script" means `run.py` fetches the page itself, obeying robots.txt and the site's terms. "Agent" means only the agent reads it and gives the result in the facts file (`references/facts-file.md`). A page you could not read is `not_checked`, never `not_found`.

Twelve of these websites are tried on every run, or no report is made: SKILL.md, "Websites every run must try", has the list (`scripts/analyze/sites.py` checks it).

| Need | Source | Who reads it | Notes |
|---|---|---|---|
| Bond facts (issuer name, business, ownership, coupon, maturity, security, listing, issue size) | NSDL India Bond Info (`indiabondinfo.nsdl.com`, search by ISIN) | Agent | NSDL first: its home page search has no CAPTCHA (steps in SKILL.md, Bond facts). CDSL is not used: its search is behind a CAPTCHA. Fallback: NSE, BSE or a rating agency page about the ISIN. Never a bond-selling site. |
| Acuite Rating | Press release page on `connect.acuite.in` | Script reads the page the agent finds | Give the address as `rating_pages.acuite`. |
| Infomerics Rating | Press release PDF on `infomerics.com` | Script reads the PDF the agent finds | Give the address as `rating_pages.infomerics`. |
| CRISIL, ICRA, CARE, India Ratings | The agency's own rationale pages: `crisilratings.com` or `crisil.com`, `icra.in`, `careratings.com` or `careedge.in`, `indiaratings.co.in` | Agent | Their terms ban bots, so no script reads them. The agent reads one public page at a time. |
| Brickwork | `brickworkratings.com` | Agent | Not one of the Rating fields the report holds. If it is the only agency, say so to the Reader. |
| Rating shown for the ISIN (`exchange_ratings`) | The NSE or BSE page of the ISIN, and Credit Rating Details on NSDL India Bond Info | Agent | Shown apart, never scored. |
| Rating history | The agency's older rationales or rating history page | Agent (Acuite and Infomerics: the older press release addresses in `rating_pages`) | About 8 years of rationales are findable for the four big agencies. |
| Unaccepted ratings | CRISIL Regulatory disclosures, ICRA `RegulatoryDisclosure/NonAcceptedRating`, CARE `unaccepted-ratings`, Acuite `RegulatoryDisclosures/unaccepted_ratings` | Agent | India Ratings and Infomerics have no such public page. |
| Default history | BSE and NSE announcements, rating agency pages, NSDL bond pages, SEBI, every named news outlet of the Credible outlet list (as for News), no blog or forum pages | Agent | A Rating of D is added by the script from the Rating itself. |
| Payment-status disclosures | The Issuer's SEBI LODR Regulation 57 filings on `bseindia.com` or `nseindia.com` | Agent | Both exchanges are agent only. |
| Financials | The Issuer's rating rationale, or its results on `bseindia.com` or `nseindia.com` | Agent | Figures as stated, with unit. |
| Issue purpose | The offer document (prospectus, Key Information Document, placement memorandum) on `bseindia.com` or `nseindia.com`; if it cannot be read, the object of the issue on NSDL India Bond Info | Agent | Quote the objects of the issue only. |
| News | Credible outlets: Economic Times, Business Standard, Mint, BusinessLine, Financial Express, Reuters, The Hindu, Moneycontrol; NSE, BSE, SEBI, RBI; rating agency press releases | Agent search only | No script reads a news site. No blogs, forums, social media or rumours. |

## What "found" needs

Every Agent-found value needs: the page address on an accepted host, the date you read it (never a later day; a later one is refused), and the exact words (at most 300 characters). If two sources disagree, leave the field `not_checked` and carry on. If the Reader pastes page text unasked, you may use it, with the address and the date, and say in the quote that the Reader pasted it.

## When a source cannot be read

Say so in one line to the Reader and carry on with the rest. Record it under `searches` as `unavailable` with the error in `saw`, and look a second, different way. If that fails too, the report shows it as "Not checked (source unavailable)" and lists it under the things to check yourself. A missing source lowers Data coverage; it never becomes a guess.
