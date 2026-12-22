# Indian bond analyzer

An Agent Skill that takes an ISIN and produces one source-backed Markdown report on how safe an Indian bond looks, written for people who may know nothing about bonds. It gives no buy, sell or hold advice. Read [DISCLAIMER.md](DISCLAIMER.md).

**Status:** 1.0.0. The weights behind the Risk score are first guesses, tested on a small set of bonds.

## Why this exists

A bond is a loan you give to a company or a government. It pays interest and is meant to be repaid on a set date. The hard question for a new buyer is: will this borrower pay me back? The answer is spread over rating agency pages, exchange filings, offer documents and news, mostly written for experts.

This skill gathers that evidence for one bond, identified by its ISIN (the 12-character code every Indian bond has), and puts it in one report in plain English. Every value has a source link and the date it was read. It shows evidence; the decision stays with you.

## How it works

An "Agent Skill" is a folder of instructions and scripts that a coding agent reads and follows. The work is split in two:

- **The agent finds facts.** It reads public pages and writes down each value with its exact quote, source link and date.
- **Python scripts check and write.** They reject facts that are badly formed or come from sites that are not accepted, work out the comparisons and the score, and write the report. The agent does not write the report by hand.

One run goes like this:

1. **Setup check:** check Python, the packages and the agent's browser. If something is missing, the agent asks once, sets it up, or stops.
2. **First pass:** check the ISIN and list what has to be found.
3. **Research:** the agent reads the sources and fills in a facts file.
4. **Run:** the scripts check the facts, score them and write the report and a short summary.

## What the report shows

- **Ratings** from CRISIL, ICRA, CARE, India Ratings, Acuité and Infomerics, their history, and where the agencies differ. A "How to read a Rating" table explains the letters.
- **Trust signals:** facts worth a closer look, such as an agency switch, a sharp downgrade or a rating the company did not accept.
- **Warnings** the agencies state about weak points, quoted in their own words.
- **Financials** that suit the kind of company (a bank is measured differently from a factory).
- **Defaults, payment delays and exchange filings**, and evidence about group companies.
- **News** from credible outlets, shown as published.
- **The bond itself:** interest rate, maturity date, security, listing, issue size and what the money was raised for.
- **A risk summary:** a score, a band and a "check these yourself" list.

Each fact is one of three things: **stated** (with its source), **Not found** (the source was read and holds nothing) or **Not checked** (no value can be shown, with the reason: not searched, source unavailable, or searched with no usable fact found). Gaps are never filled by guessing.

## The risk score

The score runs from 0 to 100 and counts concern points: higher means more concern. The lowest long-term rating drives it; negative outlooks, stated warnings, default history, filings, group signals, news signals, trust signals and a few bond details add to it. Every point is listed with its reason. The bands are Low (under 20), Moderate (20 to 39), Elevated (40 to 59) and High (60 or more). With no readable rating, or too little data, the report says "Insufficient data" and gives no score. Government bonds get no credit score. The full table is in [risk-rubric.md](indian-bond-analyzer/references/risk-rubric.md).

## Rules it keeps

- No buy, sell or hold advice.
- No accusation of its own. If a regulator, agency, exchange or named outlet says something, its words are shown as a quote.
- No guessing or estimating.
- Public pages only. No bypassing CAPTCHAs, logins or blocks.

The complete rules are in [rules.md](rules.md), the vocabulary in [GLOSSARY.md](GLOSSARY.md) and the main design decisions in [docs/adr/](docs/adr/).

## How it was tested

- Built test-first: more than 1,600 automated tests, run on Python 3.12 and the latest Python on every push.
- Ten real bonds with a known story (five that defaulted, three strong ones, two borderline), each judged using only evidence from before the outcome. The skill raised concern on three of the five that defaulted, rated none of the strong ones High, and showed no number without a source.
- One bond run end to end in Claude Code, Codex and Antigravity.

## Limits, please read

- **A Low band is not a guarantee.** Several of the defaulted test bonds were rated investment grade just before they got into trouble.
- **The score weights are first guesses**, tried on only ten bonds.
- **Agent-read values can be wrong.** The scripts cannot compare most quotes with the original page. In one test run an agent altered a figure inside a quote and gave the first part of an issue size as the whole. The instructions were tightened afterwards. Open the source links for anything that matters to you.
- **Results differ between agents and days**, because each can read different pages. Look at "Data coverage" first.
- The author is not a SEBI-registered advisor.

## Requirements

Python 3.12 or newer, and the packages in [indian-bond-analyzer/requirements.txt](indian-bond-analyzer/requirements.txt). The agent also needs a web search and a browser it can use: NSDL, NSE and BSE are read there.

You do not have to prepare any of this. The skill checks it before every run. If something is missing, the agent shows you one list, asks you once, and sets it up; later runs ask nothing. If you say no, or the setup fails, there is no report.

- The Codex and Claude Code desktop apps have a browser of their own.
- Antigravity, and Codex or Claude Code in a terminal, may have none. The setup then adds a small helper (`chrome-devtools-mcp`, a fixed version) with its own Chrome profile, apart from your own Chrome. This needs Google Chrome and Node.js on your computer. Afterwards you open a new chat and type the same line again.

[browser-setup.md](indian-bond-analyzer/references/browser-setup.md) lists what is made, where, and how to undo it. Documents that exist only as files are saved in `reports/downloads/` in your project and deleted once the report is made.

## Install

Get a copy of this repository:

```bash
git clone https://github.com/susil-sundar-maharaja/bond_research_skill.git
```

Open a terminal in its root folder and run the steps for your agent. Keep the folder name `indian-bond-analyzer`. The commands are for Linux and macOS; on Windows, copy the `indian-bond-analyzer` folder into the same place under your user folder.

That is all: on the first run the agent offers to set up the rest. To install the Python packages yourself instead, use the skill's own virtual environment. Check `python3 --version` first: some systems, macOS included, ship an older one. Use exactly this folder: the skill finds it by itself on every run, in every project and agent.

```bash
python3 -m venv ~/.venvs/indian-bond-analyzer
```

```bash
~/.venvs/indian-bond-analyzer/bin/python -m pip install -r indian-bond-analyzer/requirements.txt
```

On Windows (PowerShell): `py -m venv "$HOME\.venvs\indian-bond-analyzer"`, then `& "$HOME\.venvs\indian-bond-analyzer\Scripts\python.exe" -m pip install -r indian-bond-analyzer/requirements.txt`.

### Claude Code

```bash
mkdir -p ~/.claude/skills && cp -r indian-bond-analyzer ~/.claude/skills/
```

### Codex

```bash
mkdir -p ~/.agents/skills && cp -r indian-bond-analyzer ~/.agents/skills/
```

### Antigravity

```bash
mkdir -p ~/.gemini/config/skills && cp -r indian-bond-analyzer ~/.gemini/config/skills/
```

Antigravity needs its own copy in its folder above; restart it after copying.

### Updating

Running `cp -r` again over an old copy leaves removed files behind. If you used version 1.0.0, first move its `reports/` folder out of the installed skill to keep your reports (later versions save them in your project folder). Then delete the installed `indian-bond-analyzer` folder and copy the new one.

## Usage

Ask your agent about a bond by its ISIN, for example:

> Use the indian-bond-analyzer skill: how safe does INE296A07RS9 look?

The report is written to a `reports/` folder in the project folder you opened your agent in, and the agent gives you a short summary.

## Layout

- `indian-bond-analyzer/`: the skill (scripts, references, tests, evals).

## License

[PolyForm Noncommercial 1.0.0](LICENSE). Free for noncommercial use; commercial use needs the author's permission. This is source-available, not OSI open source. Any copy must come with the license terms (or their URL) and the lines in [NOTICE](NOTICE).
