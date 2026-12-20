# Indian bond analyzer

An Agent Skill that takes an ISIN and produces one source-backed Markdown report on how safe an Indian bond looks, written for people who may know nothing about bonds. It gives no buy, sell or hold advice. Read [DISCLAIMER.md](DISCLAIMER.md).

**Status:** 1.0.0. The weights behind the Risk score are first guesses, tested on a small set of bonds.

## Requirements

Python 3.12 or newer, and the packages in [indian-bond-analyzer/requirements.txt](indian-bond-analyzer/requirements.txt). The skill checks both before every run and stops with no report if either is missing.

The agent also needs to be able to search the web and read public pages, ideally in its own browser. Facts it cannot read are shown as "Not checked".

## Install

Get a copy of this repository:

```bash
git clone https://github.com/susil-sundar-maharaja/bond_research_skill.git
```

Open a terminal in its root folder and run the steps for your agent. Keep the folder name `indian-bond-analyzer`. The commands are for Linux and macOS; on Windows, copy the `indian-bond-analyzer` folder into the same place under your user folder.

Then install the Python packages with the same Python the agent will use:

```bash
python3 -m pip install -r indian-bond-analyzer/requirements.txt
```

Check `python3 --version` first: some systems, macOS included, ship an older one. On Windows use `py -m pip install -r indian-bond-analyzer/requirements.txt`.

If your system blocks `pip` (an "externally managed environment"), use a virtual environment, and tell your agent to run the skill with its Python:

```bash
python3 -m venv ~/.venvs/indian-bond-analyzer
```

```bash
~/.venvs/indian-bond-analyzer/bin/python -m pip install -r indian-bond-analyzer/requirements.txt
```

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

Running `cp -r` again over an old copy leaves removed files behind. First move the `reports/` folder out of the installed skill if you want to keep your reports, delete the installed `indian-bond-analyzer` folder, then copy the new one.

## Usage

Ask your agent about a bond by its ISIN, for example:

> Use the indian-bond-analyzer skill: how safe does INE296A07RS9 look?

The report is written to the `reports/` folder inside the skill folder, and the agent gives you a short summary.

## Layout

- `indian-bond-analyzer/`: the skill (scripts, references, tests, evals).

## License

[PolyForm Noncommercial 1.0.0](LICENSE). Free for noncommercial use; commercial use needs the author's permission. This is source-available, not OSI open source. Any copy must come with the license terms (or their URL) and the lines in [NOTICE](NOTICE).
