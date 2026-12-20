# News fixtures

Five facts files (as passed to `run.py --found`), each with a `news` key, one per test ISIN. They
are built from the matching file in `../found/`.

**All headlines, quotes and URLs are SYNTHETIC test data.** They are not news about any real Bond
or Issuer and must never be shown to a Reader. No page was read. The ISINs are used only because
their check digits are valid and they give the Issuer types. The run day is 2026-12-17.

| File | Issuer type | What it shows |
| --- | --- | --- |
| `INE296A07RS9.json` | NBFC | one item in each of the four categories; a blog and a Reddit post are dropped |
| `INE733E07KI9.json` | PSU | the same story from two outlets and the same page with a tracking address: merged |
| `INE081A08314.json` | normal company | searched, nothing found: No reliable news found, with the page checked |
| `INE115A07QA1.json` | HFC | every item is from X, Telegram, a lookalike address or an unlisted site: all dropped |
| `INE062A08231.json` | bank | a credible outlet's exact headline that uses the word fraud is kept; an item older than 12 months is dropped |
