"""Single entry: python3 scripts/run.py <ISIN> [--issuer NAME] [--found PATH] [--out PATH]
                                       [--report-dir DIR]

One command makes the data bundle and the report: the bundle is written to --out, the Markdown
report to DIR (default: reports, under the current directory) as <ISIN>_<YYYY-MM-DD>.md (scripts/report.py), and
the command prints "Report saved: <path>", a short summary for the Reader and, when facts are
still missing, "Notes for the agent" (what to look for next; never shown to the Reader).

--issuer is the issuer name the Reader gave; a different found name is a Name mismatch warning.
--found is a JSON file of Agent-found facts (see analyze/resolve.py), with optional Ratings
(see analyze/ratings.py and analyze/history.py): "rating_pages" (the Acuite and Infomerics press
release addresses, one or a list, which the script reads), "ratings" (what the agent read on the
other agencies' pages) and "rating_history" (their older Rating actions). Scripts never look up
an ISIN themselves (docs/adr/0001). The Trust signals (analyze/signals.py) are worked out from the
Ratings, the rating history and the default history, with optional "trust_signals" (unaccepted
ratings the agent read) in the facts file. "exchange_ratings" is the Rating NSE, BSE or NSDL shows
(analyze/exchange_ratings.py); "searches" records what the agent looked for: a facts file that
leaves a gap with no search recorded makes no report (exit 1, analyze/searches.py). A source that cannot be read is "not_checked"; it never
stops the run.

Exit codes: 0 ok, 1 --out/--found/--report-dir/contract/write error (also a report that cannot be
made or saved), 2 usage error, 3 preflight failed, 4 invalid or unsupported ISIN, 5 no Bond found
for the ISIN. Only exit 0 leaves a bundle and a report; any other exit leaves no new bundle and
no report (and a failed preflight makes no report folder either).

Must parse on old Pythons so the Reader sees the preflight message, not a
SyntaxError. Modules with modern syntax are imported only after preflight passes.
"""

import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REQUIREMENTS = os.path.join(os.path.dirname(HERE), "requirements.txt")
DEFAULT_OUT = "bundle.json"
DEFAULT_REPORT_DIR = "reports"
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_PREFLIGHT_FAILED = 3
EXIT_INVALID_ISIN = 4
EXIT_UNKNOWN_ISIN = 5


def _out_from_argv(argv):
    """Find --out before argparse runs, so a usage error can still clear a stale bundle."""
    if "-h" in argv or "--help" in argv:
        return None
    for i, arg in enumerate(argv):
        if arg == "--out":
            return argv[i + 1] if i + 1 < len(argv) else None
        if arg.startswith("--out="):
            return arg[len("--out="):]
    return DEFAULT_OUT


def _is_bundle_file(path):
    try:
        with open(path) as f:
            data = json.load(f)
    except (IOError, OSError, ValueError, RuntimeError):  # RecursionError is one
        return False
    return isinstance(data, dict) and all(k in data for k in ("isin", "created_at", "fields"))


def _clear_stale_bundle(out):
    """Remove an old bundle at out. Return an error message if out must not be touched."""
    if os.path.isdir(out):
        return "--out {} is a directory; give a file path".format(out)
    if os.path.lexists(out):
        if not _is_bundle_file(out):
            return "--out {} exists and is not a bundle; not overwriting".format(out)
        os.remove(out)  # a stale bundle must not look like this run's result
    return None


def _write_atomically(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    handle, temp = tempfile.mkstemp(dir=directory, prefix=".bundle-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise


def main(argv, version_info=None, requirements_path=None, fetcher=None, today=None, as_of=None,
         require_searches=False):
    """Run the skill on argv. today pins the run day (tests). as_of (a date, for the eval
    harness only; no flag) is the evidence day of a run checked today about an earlier day
    (clock.evidence_day): every age and window counts to it, every fetch date to the run day. It
    may not be after the run day. require_searches (always on from the command line; off for tests
    and saved eval cases) refuses a facts file that leaves a gap with no search recorded
    (analyze/searches.py) or a website untried (analyze/sites.py), so a run cannot be ended half-way."""
    out_hint = _out_from_argv(argv)
    if out_hint:
        problem = _clear_stale_bundle(out_hint)
        if problem:
            sys.stderr.write(problem + "\n")
            return EXIT_ERROR

    parser = argparse.ArgumentParser(
        prog="run.py", description="Build a data bundle for one ISIN.", allow_abbrev=False
    )
    parser.add_argument("isin")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--issuer")
    parser.add_argument("--found")
    parser.add_argument("--report-dir", default=DEFAULT_REPORT_DIR)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else EXIT_USAGE

    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import preflight

    problems = preflight.check(
        version_info if version_info is not None else sys.version_info,
        requirements_path if requirements_path is not None else DEFAULT_REQUIREMENTS,
    )
    if problems:
        sys.stderr.write("Preflight failed. No report was produced.\n")
        for problem in problems:
            sys.stderr.write("- {}\n".format(problem))
        return EXIT_PREFLIGHT_FAILED

    import bundle
    import clock
    import datetime
    import report
    import sections
    from analyze import resolve, searches

    # One run clock: the UTC date, like created_at, so every date check in one run agrees on
    # the day (rules.md rule 8 counts a Rating's age to it); today lets tests pin it.
    run_day = today or datetime.datetime.now(datetime.timezone.utc).date()
    if as_of is not None and as_of.isoformat() > clock.last_day(run_day):
        sys.stderr.write("The evidence day {} is after the run day {}: give a day on or before "
                         "it.\n".format(as_of.isoformat(), run_day.isoformat()))
        return EXIT_USAGE
    run_day = clock.evidence_day(as_of, run_day)
    try:
        found = resolve.load_found(args.found) if args.found is not None else None
        isin, fields, warnings, notes, name_mismatch = resolve.resolve(args.isin, args.issuer,
                                                                       found, run_day)
        if fetcher is None:
            from fetch import Fetcher
            fetcher = Fetcher()
        context = sections.Context(found, fields, isin, run_day, fetcher)
        for section in sections.SECTIONS:
            made, more_notes, more_warnings = section.step(context)
            context.add(section, made)
            notes, warnings = notes + more_notes, warnings + more_warnings
    except resolve.FactsError as error:
        sys.stderr.write("{}\n".format(error))
        return EXIT_ERROR
    except resolve.InvalidIsin as error:
        sys.stderr.write("{}\n".format(error))
        return EXIT_INVALID_ISIN
    except resolve.UnknownIsin as error:
        sys.stderr.write("{}\n".format(error))
        return EXIT_UNKNOWN_ISIN

    envelope = bundle.new_bundle(isin)
    envelope.update(fields=fields, name_mismatch=name_mismatch, warnings=warnings, notes=notes)
    data = sections.assemble(envelope, context.sections)
    if require_searches and found is not None:
        topics = searches.missing(data["searches"], sections.parts(data),
                                  resolve.is_government(fields))
        if topics:
            sys.stderr.write("Not finished, so no report was made. {}\n".format(
                searches.the_ask(topics)))
        ask = report.websites_ask(data)
        if ask:
            sys.stderr.write("Not finished, so no report was made. {}\n".format(ask))
        if topics or ask:
            return EXIT_ERROR
    try:
        sections.validate(data)
        text, shown, name = report.render(data), report.summary(data), report.report_name(data)
    except (bundle.ContractError, report.ReportError) as error:
        sys.stderr.write("Could not write the report: {}\n".format(error))
        return EXIT_ERROR
    try:
        # Only now, with a good bundle and report in hand, are folders made (never earlier, so a
        # failed preflight or a usage error creates nothing).
        parent = os.path.dirname(os.path.abspath(args.out))
        if not os.path.isdir(parent):
            os.makedirs(parent)
        _write_atomically(args.out, data)
    except OSError as error:
        sys.stderr.write("Could not write bundle: {}\n".format(error))
        return EXIT_ERROR
    try:
        path = report.save(text, name, args.report_dir)
    except (OSError, report.ReportError) as error:
        os.remove(args.out)  # a failed run leaves no new bundle
        sys.stderr.write("Could not write the report: {}\n".format(error))
        return EXIT_ERROR
    sys.stdout.write("Report saved: {}\n\n{}\n".format(path, shown))
    # The first pass says at once which websites to try; later runs are refused until all were.
    told = data["notes"] + ([report.websites_ask(data)] if found is None else [])
    if told:
        sys.stdout.write("\nNotes for the agent (do not show these to the Reader):\n")
        for note in told:
            sys.stdout.write("- {}\n".format(note))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], require_searches=True))
