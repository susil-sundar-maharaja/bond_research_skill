# Facts file

The facts file is the JSON file the agent writes and passes to `python3 <skill folder>/scripts/run.py <ISIN> --found facts.json`. It holds what the agent found. The scripts only check it and never look up an ISIN themselves (ADR 0001). Every example below is synthetic: the quotes start with `EXAMPLE:`, and the web addresses are made up on the right hosts. Never copy an example value into a real file.

A complete file is in `references/example-facts.json`. Each JSON block below is a part of the file, to be put at the top level beside `isin` and `fields`.

## Every field has the same shape

```json
{"value": "...", "source_url": "https://...", "fetched_at": "2026-12-15", "status": "agent_found", "quote": "the exact words from the page"}
```

- `status` is `agent_found`, `not_found` or `not_checked`. Nothing else.
- `agent_found`: needs `value`, `source_url` (a page on a host the section allows), `fetched_at` (the day you read the page, YYYY-MM-DD, never a later day: a `fetched_at` after today is refused for every fact, `not_found` ones too) and `quote` (the exact words from the page, no paraphrase, at most 300 characters). Quote only the words that matter, never a whole paragraph.
- `not_found`: `value` is `null`, with `source_url` and `fetched_at`. Use it only after you read the right page and it holds nothing on the thing. A page that has the thing is `agent_found`.
- `not_checked`: `value`, `source_url` and `fetched_at` are all `null`, and there is no `quote`. Use it for a page you could not read: blocked, a CAPTCHA, a login, unreachable, or a search that found nothing. Never write `not_found` for those. Record the search under `searches`: it gives the reason the report shows.
- Give a value as published. Never estimate, round, convert or merge.
- Never write buy, sell or hold advice or an accusation in a `value`. A credible source's own words go in the `quote`, attributed by its `source_url`.
- Public pages only. Never bypass a CAPTCHA, login, block or certificate warning (ADR 0001, rules.md rule 5).

## When the file is refused

`run.py` checks every section and lists all the problems it finds in one message, numbered: where, what is wrong and what to give (one problem for each fact). It exits 1 and makes no report. Fix all of them, then run again. A problem that only another one causes is not listed (a warning whose Rating is faulty, for example), so fixing one can show another. The topics with no fact and no search, and the websites not tried, are in the same message when the file is sound enough to work them out. A file that is not JSON, or not an object with `isin` and `fields`, is refused on its own.

## fields: the Bond facts

`"fields": {name: field}`. The names are `issuer_name` (text), `issuer_business` (`bank`, `hfc`, `nbfc` or `other`), `issuer_ownership` (`government` or `private`), `coupon` (text, for example `7.90% p.a.`), `maturity` (`YYYY-MM-DD` or `perpetual`), `security` (`secured` or `unsecured`), `listing` (`listed` or `unlisted`) and `issue_size` (text). Read them on NSDL India Bond Info; if it cannot be read, on an NSE, BSE or rating agency page about this ISIN. `not_found` only after reading NSDL or CDSL and finding nothing there. `issue_size` is the total of all tranches of the ISIN (a Bond is often issued again under the same ISIN): give it only when one sentence or row of a page states that total, or the page shows the ISIN was issued once; never add tranches up yourself. Otherwise leave it `not_checked`. A news headline that itself holds "..." cannot be quoted: leave that item out, never edit it. A quote is one unbroken piece of the page, copied character for character: never shorten a quote with "..." and never retype a figure in it. For a Government ISIN (a G-sec or State Development Loan) the business and ownership are not needed. The script works out the Issuer type from these facts; the agent never gives it.

```json
{
  "fields": {
    "issuer_name": {
      "value": "Bajaj Finance Limited",
      "source_url": "https://www.indiabondinfo.nsdl.com/bonds/INE296A07RS9",
      "fetched_at": "2026-11-30",
      "status": "agent_found",
      "quote": "EXAMPLE: issuer name is Bajaj Finance Limited"
    }
  }
}
```

## rating_pages: Acuite and Infomerics

Acuite and Infomerics are read by script. Give the web address of the press release page (Acuite) or PDF (Infomerics) you found by web search; one address or a list. With several, the newest is the current Rating and the older ones make the Rating history. Never give `ratings.acuite` or `ratings.infomerics` beside it. If the agency has no Rating of this Bond, give `ratings.<agency>` with every field `not_found` (a page on `connect.acuite.in` or `infomerics.com`).

```json
{
  "rating_pages": {
    "acuite": "https://connect.acuite.in/fcompany-details/EXAMPLE_FINANCE_LIMITED/9th_Mar_26",
    "infomerics": [
      "https://www.infomerics.com/admin/uploads/example-new.pdf",
      "https://www.infomerics.com/admin/uploads/example-old.pdf"
    ]
  }
}
```

## ratings: CRISIL, ICRA, CARE and India Ratings

Read by the agent from the agency's own public page (host: `crisilratings.com` or `crisil.com`, `icra.in`, `careratings.com` or `careedge.in`, `indiaratings.co.in`). Keys are `crisil`, `icra`, `care`, `indiaratings`. Field names: `rating` (the symbol exactly as published, for example `CRISIL AA+`), `as_published` (the whole rating text), `outlook` (Stable, Positive, Negative or Developing, as published), `watch` (as published, if any), `rating_date` (`YYYY-MM-DD`), `instrument` (as published), `rationale_url`, and the lists `strengths`, `weaknesses` and `key_figures` (1 to 15 short headings of at most 200 characters, as published; never paragraphs, and only under the agency's own name). Give the Rating for this Bond's instrument. Never merge agencies and never convert one agency's symbol to another's scale.

```json
{
  "ratings": {
    "crisil": {
      "rating": {
        "value": "CRISIL AA-",
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: CRISIL AA-"
      },
      "rating_date": {
        "value": "2026-06-01",
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: 2026-06-01"
      },
      "instrument": {
        "value": "Non-convertible debentures",
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Non-convertible debentures"
      },
      "outlook": {
        "value": "Stable",
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Outlook: Stable"
      },
      "rationale_url": {
        "value": "https://www.crisilratings.com/en/rationale/example-now.html",
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Rating Rationale"
      },
      "strengths": {
        "value": [
          "Strong capitalisation",
          "Diversified borrowing profile"
        ],
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Strengths: Strong capitalisation; Diversified borrowing profile"
      },
      "weaknesses": {
        "value": [
          "Moderate asset quality"
        ],
        "source_url": "https://www.crisilratings.com/en/rationale/example-now.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Weakness: Moderate asset quality"
      }
    },
    "icra": {
      "rating": {
        "value": "[ICRA]A",
        "source_url": "https://www.icra.in/Rationale/example-now",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: [ICRA]A"
      },
      "rating_date": {
        "value": "2026-07-01",
        "source_url": "https://www.icra.in/Rationale/example-now",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: 2026-07-01"
      },
      "instrument": {
        "value": "Non-convertible debentures",
        "source_url": "https://www.icra.in/Rationale/example-now",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Non-convertible debentures"
      }
    }
  }
}
```

When `acuite` or `infomerics` has no Rating of this Bond, `ratings.<agency>` gives every one of these ten fields as `not_found`, each with the page you read and the day; one left out is refused:

```json
{
  "ratings": {
    "acuite": {
      "rating": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "as_published": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "outlook": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "watch": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "rating_date": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "instrument": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "rationale_url": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "strengths": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "weaknesses": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"},
      "key_figures": {"value": null, "status": "not_found", "source_url": "https://connect.acuite.in/example-company", "fetched_at": "2026-12-15"}
    }
  }
}
```

## rating_history: older Rating actions

`"rating_history": {agency: [row, ...]}`, an empty list when there are none. A row is a dict of fields, and needs `rating_date`. Give `action` (assigned, reaffirmed, upgraded, downgraded, withdrawn or Issuer Not Cooperating, as published) when the source states one; it must hold exactly one of those words. Add `rating` (an action such as withdrawn may have none), `instrument` and `rationale_url` if stated. Give older actions, not the current Rating. The script works out the change between actions on the same instrument.

The agency's own rating history table (CRISIL "Rating History for last 3 Years", India Ratings "Rating History") counts: give each dated row. Such a table states a date and the Rating but no action word, so leave `action` out (or give it `not_found` or `not_checked`); the row then needs `rating` as `agent_found`. Give only the symbol in `rating` (`CRISIL BBB+`, not `CRISIL BBB+/Watch Negative`): the outlook or watch words stay in the quote. A row with neither an action word nor a Rating is refused. The report shows such an action as not stated; the script never works out an action word from the change.

```json
{
  "rating_history": {
    "crisil": [
      {
        "rating": {
          "value": "CRISIL AAA",
          "source_url": "https://www.crisilratings.com/en/rationale/example-old.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: CRISIL AAA"
        },
        "rating_date": {
          "value": "2025-09-01",
          "source_url": "https://www.crisilratings.com/en/rationale/example-old.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: 2025-09-01"
        },
        "instrument": {
          "value": "Non-convertible debentures",
          "source_url": "https://www.crisilratings.com/en/rationale/example-old.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: Non-convertible debentures"
        },
        "action": {
          "value": "assigned",
          "source_url": "https://www.crisilratings.com/en/rationale/example-old.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: assigned"
        }
      },
      {
        "rating": {
          "value": "CRISIL AA+",
          "source_url": "https://www.crisilratings.com/en/rationale/example-history-table.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: 02-03-26 CRISIL AA+/Stable"
        },
        "rating_date": {
          "value": "2026-03-02",
          "source_url": "https://www.crisilratings.com/en/rationale/example-history-table.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: 02-03-26 CRISIL AA+/Stable"
        },
        "instrument": {
          "value": "Non-convertible debentures",
          "source_url": "https://www.crisilratings.com/en/rationale/example-history-table.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: Non-convertible debentures"
        }
      }
    ],
    "icra": []
  }
}
```

## trust_signals: unaccepted ratings

Only CRISIL (Regulatory disclosures), ICRA (RegulatoryDisclosure/NonAcceptedRating), CARE (unaccepted-ratings) and Acuite (RegulatoryDisclosures/unaccepted_ratings) publish such a list. Read the agency's own page for this Issuer. Give each row under `unaccepted` with `rating_date`, `agency` (`crisil`, `icra`, `care` or `acuite`) and `description` (short, as published), all `agent_found`:

```json
{
  "trust_signals": {
    "unaccepted": [
      {
        "rating_date": {
          "value": "2025-08-12",
          "source_url": "https://www.crisilratings.com/en/regulatory-disclosures/example-unaccepted.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: 2025-08-12"
        },
        "agency": {
          "value": "crisil",
          "source_url": "https://www.crisilratings.com/en/regulatory-disclosures/example-unaccepted.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: crisil"
        },
        "description": {
          "value": "Rating not accepted by the Issuer",
          "source_url": "https://www.crisilratings.com/en/regulatory-disclosures/example-unaccepted.html",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: Rating not accepted by the Issuer"
        }
      }
    ]
  }
}
```

If you read the pages and found none, give `unaccepted_status` instead of an empty list:

```json
{
  "trust_signals": {
    "unaccepted_status": {
      "value": null,
      "source_url": "https://www.crisilratings.com/en/regulatory-disclosures/example-unaccepted.html",
      "fetched_at": "2026-12-15",
      "status": "not_found"
    }
  }
}
```

All other Trust signals are worked out by script from the Ratings, the Rating history and the default history.

## stated_warnings: warnings stated by the agencies

A weakness a rating agency states in its own words in the rationale of its **current** Rating (ADR 0003). A list of items, each `agency` (one of `acuite`, `infomerics`, `crisil`, `icra`, `care`, `indiaratings`), `category`, `quote` (the exact words, one line, at most 300 characters), `source_url` and `fetched_at`. `source_url` must be that agency's current rationale: its `rationale_url`, or the page its Rating was read on when no `rationale_url` is given; a quote from any other page (an older rationale, a press release of another Rating) is refused. Give the agency's Rating too. An empty list means you read every current rationale and none states such a weakness; leave the key out when you did not read them (the report says Not checked).

`category` is one of these, and the quote must hold the listed words (case does not matter):

| category | The quote must hold |
|---|---|
| `covenant_breach` | "covenant" and "breach" |
| `refinancing_risk` | "refinanc" and one of risk, pressure, challeng, difficult, unable, repayment |
| `liquidity_stress` | "liquidity" and one of stretched, weak, tight, stress, pressure, constrained |
| `asset_quality_stress` | "asset quality" and one of deteriorat, weak, stress, impact, slippage |
| `capital_weakness` | "capital" (not only inside "working capital") and one of below, weaken, erosion, shortfall, decline, deteriorat |

A quote holding a condition or a rating sensitivity as a whole word (if, could, would, may as a word of its own but not the month followed by a year such as "as of May 2025", might, should, unless, any, sensitivity, sensitivities, upward factor(s), downward factor(s)) is refused: quote only a present or past statement of fact. A quote holding a negation as a whole word (no, not, nil, without, never, none, absence, nobody, cannot, neither, nor, zero, a contraction such as "didn't", or the phrase "free of") is refused too, so "no covenant breach was reported" cannot pass: quote only a sentence that states the weakness itself. The quote must be plain text (accents are fine; other scripts, look-alike letters, line breaks and control characters are not). The words are a floor, not proof: quote only a sentence that states a weakness of the Issuer itself, never a strength, market context or an annexure table.

```json
{
  "ratings": {
    "icra": {
      "rating": {
        "value": "[ICRA]BBB-",
        "source_url": "https://www.icra.in/Rationale/ShowRationaleReport?Id=example",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: [ICRA]BBB- (Negative)"
      },
      "instrument": {
        "value": "Non-convertible debentures",
        "source_url": "https://www.icra.in/Rationale/ShowRationaleReport?Id=example",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: Non-convertible debentures"
      },
      "rating_date": {
        "value": "2026-06-18",
        "source_url": "https://www.icra.in/Rationale/ShowRationaleReport?Id=example",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: June 18, 2026"
      }
    }
  },
  "stated_warnings": [
    {
      "agency": "icra",
      "category": "covenant_breach",
      "quote": "EXAMPLE: ICRA notes that the company was in breach of financial covenants for part of its total debt",
      "source_url": "https://www.icra.in/Rationale/ShowRationaleReport?Id=example",
      "fetched_at": "2026-12-16"
    }
  ]
}
```

## defaults: default history and Payment-status disclosures

`events` rows: `event_date` (`YYYY-MM-DD`), `kind` (`default` or `payment_delay`) and `description` (short, as published). Sources: BSE or NSE announcements, rating agency pages, NSDL's bond pages (`indiabondinfo.nsdl.com`), SEBI, and every named news outlet of the Credible outlet list in `references/sources.md` (the same outlets News may cite; RBI is not a source for this). A blog, forum or community page of an outlet is refused. A Rating of D is added by the script from the Rating itself; never write it as an event. `payment_status` rows: `due_date` and `status` (short text as filed, for example paid on time), from the Issuer's SEBI LODR Regulation 57 filings on `bseindia.com` or `nseindia.com`. Every row field is `agent_found` with its own source and quote.

```json
{
  "defaults": {
    "events": [
      {
        "event_date": {
          "value": "2024-04-01",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-one-a.pdf",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: interest due 2024-04-01 not paid"
        },
        "kind": {
          "value": "default",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-one-a.pdf",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: interest due 2024-04-01 not paid"
        },
        "description": {
          "value": "Interest payment on a debenture not made on the due date",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-one-a.pdf",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: interest due 2024-04-01 not paid"
        }
      }
    ],
    "payment_status": [
      {
        "due_date": {
          "value": "2024-04-01",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-one-c.pdf",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: Reg 57: interest not paid on due date"
        },
        "status": {
          "value": "not paid",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-one-c.pdf",
          "fetched_at": "2026-12-15",
          "status": "agent_found",
          "quote": "EXAMPLE: Reg 57: interest not paid on due date"
        }
      }
    ]
  }
}
```

If you checked and found none, give `history_status` or `payment_status_status` (not_found with the page you checked, or not_checked with nothing) instead of an empty list. Never give both rows and a `not_found` marker for the same group.

```json
{
  "defaults": {
    "history_status": {
      "value": null,
      "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-checked.html",
      "fetched_at": "2026-12-15",
      "status": "not_found"
    },
    "payment_status_status": {
      "value": null,
      "source_url": null,
      "fetched_at": null,
      "status": "not_checked"
    }
  }
}
```

## issuer_filings: exchange and regulator filings

What the Issuer filed on NSE or BSE (its corporate announcements), and SEBI or RBI orders about it, in the last 12 months (ADR 0004). A list of items, each `category`, `quote` (the filing's exact subject line, or one sentence of it, verbatim, one line, at most 300 characters; never a summary), `date` (the filing date, `YYYY-MM-DD`), `source_url` and `fetched_at`. `source_url` must be a page of `nseindia.com`, `bseindia.com`, `sebi.gov.in` or `rbi.org.in` (a subdomain such as `nsearchives.nseindia.com` counts); any other page is refused. A `date` after today, or more than 12 months before today (the same window as News), is refused with a message saying so. At most 20 items; the same quote on the same date is one filing, given once, under one category. Leave the key out when you could not search (the report says Not checked).

`category` is one of these, and the quote must hold the listed words (case does not matter; each word may be the start of a longer one, so "extend" counts in "extended"):

| category | The quote must hold |
|---|---|
| `covenant_breach` | "covenant" and "breach" |
| `debt_terms_change` | one of extension, extend, revision, revise, restructur, rollover, roll over, defer, and one of maturity, terms, redemption, repayment, debenture, NCD |
| `auditor_event` | "auditor" and one of resign, qualif, modified, adverse, disclaimer |
| `insolvency` | one of insolvency, NCLT, IBC, and one of petition, application, admitted, filed, initiat |
| `regulatory_action` | one of RBI, SEBI, Reserve Bank, and one of penalty, order, restriction, moratorium, direction, show cause, divergence |

A quote about a delay or default in payment (holding "delay" or "default") is refused: give it in `defaults` (the Default history or the Payment-status disclosures), so it is not counted twice. The same guards as `stated_warnings` apply: no condition or rating-sensitivity word (if, could, would, may except as the month before a year, might, should, unless, any, sensitivity, upward or downward factor), no negation (no, not, nil, without, never, none, absence, nobody, cannot, neither, nor, zero, a contraction such as "didn't", free of), and plain one-line text. An "Intimation of breach of covenant" under SEBI LODR Regulation 51 is accepted ("intimation" is not a negation). The words are a floor, not proof: give only a filing about the Issuer itself.

```json
{
  "issuer_filings": [
    {
      "category": "covenant_breach",
      "quote": "EXAMPLE: Intimation of Breach of Covenant in respect of Non-Convertible Debentures under Regulation 51",
      "date": "2026-03-10",
      "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/example-covenant.pdf",
      "fetched_at": "2026-12-16"
    },
    {
      "category": "debt_terms_change",
      "quote": "EXAMPLE: Board approval of proposed revisions to the terms of the debentures, including extension of the maturity",
      "date": "2026-06-21",
      "source_url": "https://nsearchives.nseindia.com/corporate/example-terms.pdf",
      "fetched_at": "2026-12-16"
    }
  ]
}
```

## issuer_filings_checked: the page searched, when none is found

If you searched and found no such filing, give an empty `issuer_filings` list and `issuer_filings_checked`: `status` `not_found`, with the NSE, BSE, SEBI or RBI page you searched and the day you read it (as News gives `not_found`). Give it only with an empty list; with filings listed it is refused.

```json
{
  "issuer_filings": [],
  "issuer_filings_checked": {
    "status": "not_found",
    "source_url": "https://www.bseindia.com/corporates/ann.html?scrip=example",
    "fetched_at": "2026-12-16"
  }
}
```

## group_entities: group companies

Other companies of the Issuer's group, each with a quote that states the relation, and their own Ratings and warnings (change 4, ADR 0007). A list of at most 10 entities, each:

- `name`: the company's name as published (never the Issuer itself, also not under one of its `news_names` or an abbreviation a quote states for it; a name of only generic words such as "Holdings Limited" is refused).
- `relation`: `parent`, `subsidiary`, `sister`, `holding_company` or `group_company`.
- `via` (optional): for a `sister` or `group_company` only, the name of a `parent` or `holding_company` listed here whose own quote names the Issuer. This company's quote must state that it is a subsidiary or a group company of that parent. One hop only.
- `relation_quote`: one sentence verbatim (at most 300 characters, plain one-line text) that names the Issuer and this company and joins them with a relation word in one clause (a ";" ends a clause). The word (subsidiar, parent, holding compan, holdco, promoter; with no direction: sister, group compan, group entit, affiliate, associate compan, fellow subsidiar) stands after the first name with only filler between them (is, was, a, the, its, wholly owned, step down, incorporated, in, as, a legal ending, a number such as a year, or a bracketed aside such as "(IFIN)"), and the second name follows it, after "of" or right after it: "X is a wholly owned subsidiary of Y", "Y is the parent of X", "X, its holding company, Y", "X and Y are group companies". `relation` must match that direction: `subsidiary` when this company is the Issuer's child, `parent` or `holding_company` when the Issuer is its child, `sister` or `group_company` for a word with no direction. A name is its legal name (the ending such as Limited may be left out; "&" and "and" are the same; a shorter name inside a longer one does not count) or an abbreviation that a quote of this list states in brackets right after that name, as "IL&FS Financial Services Ltd. (IFIN)". With `via`, it names this company and that parent instead of the Issuer. A quote on the page of one of this company's own listed Ratings (its own rationale) may leave this company unnamed, as "at the holding companies, X", only when that page names it: in `entity_quote` or in the quote of a Rating read there. No condition, negation or past relation (formerly, former, erstwhile, ceased, earlier). A relation is never inferred from a shared name.
- `entity_quote` (optional): the heading of the relation page, or a sentence of it, verbatim, holding this company's full name (it may also state its abbreviation in brackets). Shown in the report.
- `relation_source_url`: a page of a rating agency, `nseindia.com`, `bseindia.com`, `sebi.gov.in` or `rbi.org.in` (an offer document is on an exchange or SEBI). It has no date window (a relation is a standing fact); `fetched_at` is the day you read it. Pages are compared without scheme, "www.", a trailing "/", fragment or tracking parameters.
- `ratings` (optional, at most 10): long-term Ratings of this company as published, each `agency` (one of the six), `rating` (one long-term symbol), `outlook_or_watch` (as published, or null), `rating_date`, `instrument`, `source_url` (that agency's site, never a page of the Issuer's own Rating: one with all its query parameters, such as the same page with "?x=1", is the same page), `fetched_at`, `quote` (holding the rating, and the outlook or watch when given).
- `warnings` (optional, at most 5): each `category`, `quote`, `date`, `source_url` (a rating agency, NSE or BSE), `fetched_at`.

Every `rating_date` and warning `date` is within the 12 months to today and not after it. A warning's quote holds the words of its category (each at the start of a word) and passes the guards of `stated_warnings` (no condition, rating sensitivity or negation; plain one-line text):

| category | The quote must hold |
|---|---|
| `payment_delay` | one of delay, default, non payment, overdue, unpaid, failure to pay, failed to pay, missed, and one of payment, interest, repay, redemption, debt, loan, NCD, debenture, bond, commercial paper, coupon, dues, principal, servic, obligation |
| `refinancing_risk` | "refinanc" and one of risk, pressure, challeng, difficult, unable, repayment |
| `liquidity_stress` | "liquidity" and one of stretched, weak, tight, stress, pressure, constrained |
| `covenant_breach` | "covenant" and "breach" |
| `insolvency` | one of insolvency, NCLT, IBC, CIRP, and one of petition, application, admitted, filed, initiat |
| `rating_cut` | one of downgrad, cut, lower, and "rating" |

A group company's payment delay is taken here; a payment delay or rating cut that names the Issuer is refused (the Issuer's own goes in `defaults` or its Ratings). Another warning that names the Issuer (by its name, short names or abbreviation) is shown as "About the Issuer, stated in a group company's source"; when the Issuer's own stated warnings or filings already count that category, it is counted once, there. The script works out the group signals (a default-grade Rating or a payment delay, a cut of two or more notches by one agency on one instrument or a rating cut warning, a negative outlook or watch on the newest Rating, a stress warning); you never give them. Leave the key out when you could not search (the report says Not checked).

```json
{
  "group_entities": [
    {
      "name": "Example Parent Holdings Limited",
      "relation": "parent",
      "relation_quote": "EXAMPLE: Bajaj Finance Limited is a subsidiary of Example Parent Holdings Limited",
      "relation_source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example.html",
      "fetched_at": "2026-12-16",
      "ratings": [
        {
          "agency": "crisil",
          "rating": "CRISIL BB",
          "outlook_or_watch": "Negative",
          "rating_date": "2026-07-18",
          "instrument": "Non-convertible debentures",
          "source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example-parent.html",
          "fetched_at": "2026-12-16",
          "quote": "EXAMPLE: CRISIL BB/Negative assigned to the Non-convertible debentures"
        }
      ],
      "warnings": [
        {
          "category": "payment_delay",
          "quote": "EXAMPLE: one day delay in redemption of commercial paper",
          "date": "2026-06-28",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/example-parent.pdf",
          "fetched_at": "2026-12-16"
        }
      ]
    },
    {
      "name": "Example Roads Limited",
      "relation": "sister",
      "via": "Example Parent Holdings Limited",
      "relation_quote": "EXAMPLE: Example Roads Limited is a subsidiary of Example Parent Holdings Limited",
      "relation_source_url": "https://www.icra.in/Rationale/example-roads",
      "fetched_at": "2026-12-16"
    }
  ]
}
```

## group_entities_checked: the page searched, when none is found

If you searched and found no group company with a quoted relation, give an empty `group_entities` list and `group_entities_checked`: `status` `not_found`, with the rating agency, NSE, BSE, SEBI or RBI page you searched and the day you read it. Give it only with an empty list.

```json
{
  "group_entities": [],
  "group_entities_checked": {
    "status": "not_found",
    "source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example.html",
    "fetched_at": "2026-12-16"
  }
}
```

## financials: figures by Issuer type

`"financials": {"period_end": "YYYY-MM-DD", "period_label": "FY26", "metrics": {name: field}}`. Read the figures from the Issuer's rating rationale or its results filed on BSE or NSE. The names depend on the Issuer type the script works out from the Bond facts:

- normal company or PSU: `revenue`, `profit`, `debt`, `gearing`, `debt_to_equity`, `interest_cover`, `liquidity`
- NBFC or HFC: `gnpa`, `capital_adequacy`
- bank: `gnpa`, `crar`, `nim`
- Government: none

Give each value as the source states it, with its unit. A figure for another date has its own `period_end` (and an optional `note` of the tags consolidated, standalone, audited, unaudited, restated, group or a financial year such as FY26, separated by commas). A figure that does not exist is `not_found` with the page you checked; never estimate.

A results table often states its unit only in its heading. For `revenue`, `profit`, `debt` and `liquidity`, give the number as it stands in the table and the heading's exact words, from the same page and the same table, as `unit_quote`: `"value": "8,08,699.22", "unit_quote": "INR in Lakhs"`. It must name one unit in rupees (thousand, lakh, million, crore or billion), nothing else. Leave it out when the number has its own unit. Never convert the number. Quote the table's row, and take the number from the column of the `period_end` you give (a quarter's column and a full year's column stand side by side).

```json
{
  "financials": {
    "period_end": "2026-03-31",
    "period_label": "FY26",
    "metrics": {
      "gnpa": {
        "value": "2.5%",
        "source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: gross NPA of 2.5%"
      },
      "capital_adequacy": {
        "value": "21.4%",
        "source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: capital adequacy ratio of 21.4%"
      }
    }
  }
}
```

```json
{
  "financials": {
    "period_end": "2026-03-31",
    "period_label": "FY26",
    "metrics": {
      "gnpa": {
        "value": "2.5%",
        "source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example.html",
        "fetched_at": "2026-12-15",
        "status": "agent_found",
        "quote": "EXAMPLE: gross NPA of 2.5%"
      },
      "capital_adequacy": {
        "value": null,
        "source_url": "https://www.crisilratings.com/en/home/our-business/ratings/rationale/example.html",
        "fetched_at": "2026-12-15",
        "status": "not_found"
      }
    }
  }
}
```

## issue_purpose: the objects of the issue

Find the offer document (prospectus, Key Information Document or placement memorandum) on `bseindia.com` or `nseindia.com`. `this_issue`: `status`, `source_url`, `fetched_at`, `issue_date` (`YYYY-MM-DD`), `issue_size` (`{value, quote}`) and `objects`: each object of the issue as an exact quote with its `share` if the document states one. Quote only items that say what the money is for, never the restriction clauses, and give every object in the document's own words. `earlier_issues`: the Issuer's earlier issues, each with `issue_date` and `objects` (or `not_found` with the page you checked). `figures`: `capex`, `debt` and `operating_cash_flow`, each a list of figures (`value`, `source_url`, `fetched_at`, `quote`, `period_end`) for the periods before and after the issue. For a lender (NBFC, HFC, bank) the capex and cash flow checks do not apply.

A figure and a share must be in their quote: the number with its sign, and its unit right after it. `"share": "75%"` passes with a quote that says "75% of the issue" or "75 per cent of the issue", not with one that says only "75" or "three quarters". A money figure needs a unit (`Cr`, `lakh`, `million`, `billion`). When only the heading of its table states the unit, give the number as it stands in the table and the heading's exact words, from the same page and table, as that figure's `unit_quote`, with the same rules as in `financials` below: `capex`, `debt` and `operating_cash_flow` take it; `issue_size` and `share` do not. Never convert the number. An `issue_size` the document states in full rupees ("INR 65,00,00,000") is given as written: `Rs`, `INR` or the rupee sign right before the number, in the value and in the quote, no unit, and at least 1,00,00,000 (one crore). The quote may spell the amount out in words ("Rupees Sixty Five Crore only") but may name no other unit anywhere ("Rs in lakhs", "'000"): quote just the words that state the amount. If you cannot read the offer document, `this_issue` may quote the "Object of the issue" on NSDL India Bond Info (`https://www.indiabondinfo.nsdl.com/`), with the allotment date as `issue_date` and no `issue_size` or `share`; the report names it as NSDL's record. If the offer document states no objects, give `this_issue` as `not_found` with its address (never NSDL's: a blank there is `not_checked`).

```json
{
  "issue_purpose": {
    "this_issue": {
      "status": "agent_found",
      "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-nbfc-kid-2026.pdf",
      "fetched_at": "2026-12-15",
      "issue_date": "2026-02-12",
      "objects": [
        {
          "quote": "EXAMPLE: Onward lending, financing activities and repayment of existing borrowings of the Company, to the extent of 75% of the issue",
          "share": "75%"
        },
        {
          "quote": "EXAMPLE: General corporate purposes, up to 25% of the issue",
          "share": "25%"
        }
      ],
      "issue_size": {
        "value": "Rs 1,000 Cr",
        "quote": "EXAMPLE: Base issue of Rs 1,000 Cr with no green shoe"
      }
    },
    "earlier_issues": {
      "status": "agent_found",
      "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-nbfc-earlier.html",
      "fetched_at": "2026-12-15",
      "issues": [
        {
          "status": "agent_found",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-nbfc-kid-2023.pdf",
          "fetched_at": "2026-12-15",
          "issue_date": "2023-03-10",
          "objects": [
            {
              "quote": "EXAMPLE: Repayment and prepayment of existing borrowings of the Company"
            }
          ]
        },
        {
          "status": "agent_found",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-nbfc-kid-2024.pdf",
          "fetched_at": "2026-12-15",
          "issue_date": "2024-04-15",
          "objects": [
            {
              "quote": "EXAMPLE: Repayment and prepayment of existing borrowings of the Company"
            }
          ]
        },
        {
          "status": "agent_found",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-nbfc-kid-2025.pdf",
          "fetched_at": "2026-12-15",
          "issue_date": "2025-05-20",
          "objects": [
            {
              "quote": "EXAMPLE: Repayment and prepayment of existing borrowings of the Company, and onward lending"
            }
          ]
        }
      ]
    },
    "figures": {
      "debt": [
        {
          "status": "agent_found",
          "value": "8,08,699.22",
          "unit_quote": "INR in Lakhs",
          "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachHis/example-results.pdf",
          "fetched_at": "2026-12-15",
          "quote": "EXAMPLE: Total borrowings 8,08,699.22",
          "period_end": "2026-03-31"
        }
      ]
    }
  }
}
```

## news

Agent search only (no script reads a news site). Credible outlets only: Economic Times, Business Standard, Mint, BusinessLine, Financial Express, Reuters, The Hindu, Moneycontrol, NSE, BSE, SEBI, RBI and the rating agencies. The last 12 months, about 10 items at most. Each item: `category` (`results`, `rating_action`, `legal_or_default` or `issue_related`), `outlet` (as named in that list), `date`, `source_url`, `fetched_at` and `quote` (the exact headline, never a summary). Blogs, forums, social media and unlisted sites are dropped by the script. Every item is checked first (its `fetched_at`, never after today, its address and its headline), so a faulty item is refused even when its page would have been dropped. If you searched and found nothing, give `status` `not_found` with a credible page you checked.

An item may also give `signal` (change 5, ADR 0006), one of a closed list, when its exact headline states one of these events in these words (each word at the start of a word, any case; the words are a floor, never proof):

- `payment_trouble`: one of delay, default, miss, non-payment, overdue, unpaid, plus one of payment, interest, repay, redemption, debt, loan, NCD, debenture, bond, commercial paper (or CP), coupon, dues.
- `legal_or_lender_action`: one of insolvency, NCLT, winding up, IBC, acceleration, recall, DRT, attach, plus one of petition, plea, admits or admitted, files or filed, notice, lenders, bank, order.
- `funding_stress`: one of liquidity crunch, cash crunch, fund crunch, struggles, fails to raise, unable to raise, stake sale to repay, asset sale to repay, rescue, bailout.
- `management_or_auditor_exit`: one of auditor, CEO, MD, managing director, chairman, CFO, plus one of resign, quits, steps down, exit, curtail.
- `regulatory_action`: one of RBI, SEBI, Reserve Bank, plus one of penalty, curb, bars, ban, restrict, moratorium, divergence, supersede, order, fine.
- `rating_cut_elsewhere`: one of downgrade, cuts, lowers, plus rating or ratings, by an agency outside the six the skill reads, named in the headline (Moody's, S&P, Fitch, Brickwork). A cut by CRISIL, ICRA, CARE Ratings, India Ratings, Acuité or Infomerics is refused: it is already in the Ratings.

The headline must also name the Issuer: its name without the legal ending (Limited, Ltd, Private ...), as whole words, or a short name given in `news_names` (below), and not as part of another entity's name or tied to one ("Acme Finance Securities", "Acme Finance's arm", "subsidiary of Acme Finance" carry no signal: news about a group company is not the Issuer's). It must not hold a word of wrongdoing (fraud, scam, raid, probe, arrest, ED, CBI, money laundering, diversion of funds, evergreening, a tax search and the like), a forecast or condition (may, could, likely, fears, concerns, set to, plans to, if, would, any), a negation (no, not, never ...), a question mark, or a word that reverses the event (dismisses, rejects, repays, withdraws ...). A headline that fails is refused with its signal, with a message saying why; give it without `signal` and it is shown as news, as before, with no points. Never reword a headline to make it pass.

```json
{
  "news": {
    "status": "agent_found",
    "source_url": null,
    "fetched_at": null,
    "items": [
      {
        "category": "results",
        "outlet": "Business Standard",
        "date": "2026-11-12",
        "source_url": "https://www.business-standard.com/finance/news/example-nbfc-q2-results-1",
        "fetched_at": "2026-12-16",
        "quote": "EXAMPLE: Synthetic NBFC reports quarterly results"
      },
      {
        "category": "rating_action",
        "outlet": "CRISIL",
        "date": "2026-09-05",
        "source_url": "https://www.crisilratings.com/en/home/our-analysis/example-nbfc-rationale.html",
        "fetched_at": "2026-12-16",
        "quote": "EXAMPLE: Rating reaffirmed on non-convertible debentures"
      },
      {
        "category": "legal_or_default",
        "outlet": "BSE",
        "date": "2026-07-21",
        "source_url": "https://www.bseindia.com/xml-data/corpfiling/example-nbfc-disclosure.pdf",
        "fetched_at": "2026-12-16",
        "quote": "EXAMPLE: Disclosure of an order received from a court"
      }
    ]
  }
}
```

```json
{
  "news": {
    "status": "not_found",
    "source_url": "https://www.business-standard.com/search?q=example-finance",
    "fetched_at": "2026-12-16",
    "items": []
  }
}
```

## news_names: short names of the Issuer in headlines

Optional, only with `news` items (status `agent_found`): the short names a headline may use for the Issuer, at most 5, each `name` (2 to 40 characters, at most 4 words, never a word such as Bank, Finance, Capital, India, Group, RBI or an agency name alone), `quote` (words of a credible page holding both the short name and the Issuer's name, showing it is this Issuer), `source_url` (a page of a Credible outlet, an exchange, SEBI, RBI or a rating agency) and `fetched_at`. It is used only to see that a headline with a `signal` names the Issuer; the report lists each short name with its quote and link. Never give the name of a group company, a parent or a sector: their news carries no signal.

In this example `fields` shows only the Issuer name the headlines are read against (a made-up Issuer); a real facts file gives every field.

```json
{
  "fields": {
    "issuer_name": {"value": "Example Finance Limited", "source_url": "https://www.nseindia.com/get-quotes/equity?symbol=EXAMPLE", "fetched_at": "2026-12-16", "status": "agent_found", "quote": "EXAMPLE: Example Finance Limited"}
  },
  "news": {
    "status": "agent_found",
    "source_url": null,
    "fetched_at": null,
    "items": [
      {
        "category": "legal_or_default",
        "outlet": "Business Standard",
        "date": "2026-11-20",
        "source_url": "https://www.business-standard.com/finance/news/example-finance-rbi-penalty-1",
        "fetched_at": "2026-12-16",
        "quote": "EXAMPLE: RBI imposes penalty on Example Finance",
        "signal": "regulatory_action"
      },
      {
        "category": "rating_action",
        "outlet": "Reuters",
        "date": "2026-10-02",
        "source_url": "https://www.reuters.com/business/finance/example-exfin-rating-1",
        "fetched_at": "2026-12-16",
        "quote": "EXAMPLE: Fitch downgrades ExFin ratings",
        "signal": "rating_cut_elsewhere"
      }
    ]
  },
  "news_names": [
    {
      "name": "ExFin",
      "quote": "EXAMPLE: Example Finance Limited (ExFin) is a non-bank lender",
      "source_url": "https://www.business-standard.com/topic/example-finance",
      "fetched_at": "2026-12-16"
    }
  ]
}
```


## exchange_ratings: the Rating an exchange or depository shows

The Rating the NSE or BSE page of this ISIN shows, or its Credit Rating Details on NSDL India Bond Info. Give it whenever the page shows one, also beside the agency's own Rating. A list of rows, each with exactly these keys: `agency` (`acuite`, `infomerics`, `crisil`, `icra`, `care` or `indiaratings`), `rating` (the long-term Rating as the page shows it, for example `A/Stable`, at most 60 characters; a short-term one, A1 to A4, is refused), `source_url` (a page on `nseindia.com`, `bseindia.com` or `indiabondinfo.nsdl.com`, not a blog or forum page), `fetched_at`, `quote` (one unbroken piece of the page that holds this agency's name close to the whole Rating, and names no other agency) and `isin_quote` (words of the same page that show this ISIN). One row for each agency and page. The report shows it under "Rating shown by an exchange or depository"; it is not scored, not compared and does not change Data coverage, because it is not read from the agency's own page. A PDF on the exchange's site is a filing the Issuer made, and the report says so. When two pages show different Ratings, give both: the report says that they differ and that only the agency's page can settle it. Still look for the agency's own page.

```json
{
  "exchange_ratings": [
    {
      "agency": "acuite",
      "rating": "A/Stable",
      "source_url": "https://www.nseindia.com/get-quotes/bonds?symbol=EXAMPLE&series=N0",
      "fetched_at": "2026-12-16",
      "quote": "EXAMPLE: Credit Rating Acuite Rating A/Stable",
      "isin_quote": "EXAMPLE: Example NBFC Limited (INE296A07RS9)"
    }
  ]
}
```

## searches: what was looked for

The Search record. A list of items, each with these keys (`saw` is needed for every record that is to count): `topic`, `looked_at` (the exact search words, or the address of the page opened; at most 300 characters), `searched_at` (YYYY-MM-DD) and `result`:

- `read`: you read a page on the topic.
- `nothing_found`: the search gave no page you could use.
- `unavailable`: the page could not be read (blocked, a CAPTCHA, a login, unreachable).

`saw` is the exact words that came back (3 to 300 characters, for a page read with the Issuer's name or the ISIN): the first result's title, the website's own "no results" line, or the error. Without it neither a website nor a topic counts as looked for. A website that finds nothing or fails one way (`site:` web search, or ` on ` its own search) must be tried the other way too, unless its own search found nothing. Do not give the same words for two websites: add the search words or the page title shown beside them. `payment_status`, `issuer_filings` and `issue_purpose` need a page read on NSE or BSE, or a look on both.

The topics are `bond_facts`, `acuite`, `infomerics`, `crisil`, `icra`, `care`, `indiaratings`, `stated_warnings`, `default_history`, `payment_status`, `issuer_filings`, `group_entities`, `financials`, `issue_purpose` and `news`. A topic may have several items; the gap then reads "source unavailable" only when every one with its `saw` was `unavailable`. An address under `rating_pages` is recorded by the script: `read` when the page was read, also when no Rating of this Bond came out of it.

A topic with a gap (a fact that is `not_checked` or left out) must have at least one item, or `run.py` makes no report (exit 1) and names the topic. `stated_warnings` needs none while no current agency Rating is given. A Government bond needs only `bond_facts` and `news`. Every website on the list in SKILL.md ("Websites every run must try") needs a try as well, or no report is made: `<ISIN> on <website>` for a lookup in the website's own search, `site:<website> <Issuer name>` for a web search held to it, with any topic that fits. A website a fact is cited from needs none (NSE and BSE do, unless the address holds the ISIN). A general search counts for its topic but for no website. Record only searches you really made: the report lists all of them, and each gap shows its reason from them ("no search recorded", "a search is noted, but not what it showed", "source unavailable" or "searched, no usable fact found").

```json
{
  "searches": [
    {
      "topic": "care",
      "looked_at": "site:careratings.com Example NBFC Limited",
      "searched_at": "2026-12-16",
      "result": "nothing_found",
      "saw": "No results found for this search"
    },
    {
      "topic": "issue_purpose",
      "looked_at": "https://www.nseindia.com/example-information-document",
      "searched_at": "2026-12-16",
      "result": "unavailable"
    }
  ]
}
```
