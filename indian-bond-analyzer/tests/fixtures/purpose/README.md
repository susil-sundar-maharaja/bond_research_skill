# Issue purpose fixtures

Five facts files (as passed to `run.py --found`), each with an `issue_purpose` key, one per test
ISIN. They are built from the matching file in `../found/`.

**All values, quotes and URLs are SYNTHETIC test data.** They are not facts about any real Bond
or Issuer and must never be shown to a Reader. The objects of the issue are worded like real offer
documents, but no real offer document was read; the URLs are made-up paths on BSE and NSE hosts.
The ISINs are used only because their check digits are valid and they give the Issuer types.

| File | Issuer type | What it shows |
| --- | --- | --- |
| `INE296A07RS9.json` | NBFC | onward lending, repayment of existing borrowings, general corporate purposes up to 25%; four issues over three years, all repaying borrowings |
| `INE733E07KI9.json` | PSU | a capex project; capex rose, so the stated purpose and the financials match; earlier issues not checked |
| `INE081A08314.json` | normal company | growth stated but capex flat and other debt falling; refinancing in most issues; 40% general corporate purposes; frequent issues with negative cash flow from operations |
| `INE115A07QA1.json` | HFC | onward lending; no earlier issues found |
| `INE062A08231.json` | bank | the offer document states no objects of the issue |
