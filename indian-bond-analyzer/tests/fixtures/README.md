# Test fixtures

`found/*.json` are facts files in the shape passed to `run.py --found`, one per test ISIN.

**All values and quotes are SYNTHETIC test data.** They are not facts about any real Bond or
Issuer and must never be shown to a Reader. Source URLs are made-up paths on an NSDL
host (other websites are refused), every quote
starts with `SYNTHETIC:`, and `fetched_at` is an arbitrary past date. The ISINs are used only
because their check digits are valid.

`acuite/` holds real Acuite data: `icl_fincorp_2026-03-09.html` is an excerpt (heading, Key Rating
Drivers, Key Financials table and three annexure rows; its paragraphs are replaced by text marked
SYNTHETIC, the sub-headings and figures are real) of the public press release at
https://connect.acuite.in/fcompany-details/ICL_FINCORP_LIMITED/9th_Mar_26, fetched 2026-12-16
(reasons and financials 2026-12-17).
`company_search_icl_fincorp.json` and `company_search_empty.json` are real replies of
`https://connect.acuite.in/company-search?query=...` (fetched 2026-12-16). Tests edit the text of
the page inside the test for other Rating cells and layouts; those edits are marked SYNTHETIC.
`found/INE01CY077R3.json` is SYNTHETIC like the other facts files (it reuses the real ISIN so it
matches the Acuite page).

The `infomerics/` PDFs are not in git (they are Infomerics' documents); tests that need them
skip when they are absent. `infomerics/` holds real public Infomerics press releases (PDF, not synthetic), fetched
2026-12-17: `capri_global_2025-05-09.pdf` from
https://infomerics.com/admin/uploads/rev-pr-capri-global-capital-28feb2025.pdf (test ISIN
INE180C07072) and `trust_investment_2025-09-24.pdf` from
https://infomerics.com/admin/uploads/pr-Trust-Investment-24sep25.pdf (ISINs such as
INE723X07141), and
`embassy_developments_2025-09-09.pdf` from
https://infomerics.com/admin/uploads/pr-embassy-developments-9sep25.pdf (INE069I07454). Layouts they do not have are made in the tests by `tests/fakepdf.py`; those PDFs
are SYNTHETIC.

The Infomerics PDFs are cut to the pages the tests need (link annotations removed), checked to
parse the same as the full releases. Pages kept, of the original: Capri 1, 3-8, 12, 13 (of 15);
Embassy 1-6, 9 (of 19); Trust 1-4, 6, 23, 24 (of 44). Get the full release from its link above.

`defaults/*.json` are facts files for the defaults and servicing tests (ticket 10), one per test
ISIN, with the same SYNTHETIC rules. Their Issuers are made-up names (not the real Issuers of
those ISINs) and every default, delay and payment status is invented:
`INE296A07RS9` and `INE062A08231` defaulted Issuers (the second also has a CRISIL D Rating),
`INE081A08314` a payment delay with Payment-status disclosures, `INE733E07KI9` a clean Issuer
(nothing found), `INE115A07QA1` sources unreachable (Not checked).

`signals/*.json` are SYNTHETIC facts files for `tests/test_run_signals.py` (Ratings, rating history,
defaults and `trust_signals`, all invented; ISINs reused for their check digits). `INE296A07RS9`
makes four Trust signals fire, `INE733E07KI9` none, `INE115A07QA1` gives no `trust_signals`.
