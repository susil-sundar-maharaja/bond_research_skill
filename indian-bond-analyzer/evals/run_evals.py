"""Run the golden cases offline and score them.

    python evals/run_evals.py [--cases DIR] [--results DIR] [--only ID ...]

For each case: run.py (in this process) with the case's facts file, an offline fetcher that
serves only the case's saved pages (any other page is Not checked; its clock is the real now, so
each page keeps the true day it was read) and the case's snapshot_date as the evidence day
(run.main as_of: every age and window counts to it, every fetch date to the real run day),
write the bundle and the report to <results>/<run_id>/<case id>/, run the script graders
(graders.py), then the pass bar (passbar.py). Writes <results>/<run_id>/scores.json and adds
one line to <results>/history.csv, then prints the comparison with the line before. Exit codes: 0 pass, 1 fail, 2 usage or bad case.
Results folders are local files; nothing here touches the network or a real database.
"""

import argparse
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile

import paths
import case as case_module
import graders
import history
import offline
import passbar
import run

DEFAULT_CASES = os.path.join(paths.EVALS, "cases")
DEFAULT_RESULTS = os.path.join(paths.EVALS, "results")
PREFLIGHT_ISIN = "INE296A07RS9"
OLD_PYTHON = (3, 11, 0)


def _quiet_run(argv, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = run.main(argv, **kwargs)
    return code, out.getvalue() + err.getvalue()


def preflight_case(folder):
    """run.py on a too-old Python must exit 3 and leave no bundle, no report and no folder in
    the output folder. Returns {ok, reasons}."""
    os.makedirs(folder, exist_ok=True)
    code, _ = _quiet_run([PREFLIGHT_ISIN, "--out", os.path.join(folder, "bundle.json"),
                          "--report-dir", os.path.join(folder, "reports")],
                         version_info=OLD_PYTHON)
    reasons = []
    if code != run.EXIT_PREFLIGHT_FAILED:
        reasons.append("exit code {} instead of 3".format(code))
    left = sorted(os.listdir(folder))
    if left:
        reasons.append("files were created: {}".format(", ".join(left)))
    return {"ok": not reasons, "reasons": reasons}


def run_case(one, out_dir, start=None):
    """Run one case into out_dir and grade it. Returns the case's row for scores.json."""
    os.makedirs(out_dir)
    bundle_path = os.path.join(out_dir, "bundle.json")
    with tempfile.TemporaryDirectory(prefix="bond-evals-cache-") as cache:
        code, log = _quiet_run(
            [one.isin, "--issuer", one.issuer, "--found", one.facts_path, "--out", bundle_path,
             "--report-dir", out_dir],
            fetcher=offline.make_fetcher(one.pages, cache, start=start),
            as_of=datetime.date.fromisoformat(one.snapshot_date))
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8") as f:
        f.write(log)
    row = {"id": one.id, "group": one.group, "exit_code": code, "band": "Not run", "score": None,
           "fired": [], "graders": {}, "graders_ok": False, "unsourced": 0,
           "expected_signals": list(one.expected.get("signals_any", []))}
    reports = [n for n in os.listdir(out_dir) if n.endswith(".md")]
    if code != 0 or len(reports) != 1:
        row["graders"]["run"] = {"ok": False, "reasons": [
            "run.py exited {} and made {} report(s); see run.log".format(code, len(reports))]}
        return row
    with open(bundle_path, encoding="utf-8") as f:
        data = json.load(f)
    with open(os.path.join(out_dir, reports[0]), encoding="utf-8") as f:
        text = f.read()
    with open(one.facts_path, encoding="utf-8") as f:
        facts = json.load(f)
    results = {
        "flags_present": graders.flags_present(one, data),
        "source_on_numbers": graders.source_on_numbers(text),
        "not_found_shown": graders.not_found_shown(data, text),
        "no_invented_numbers": graders.no_invented_numbers(data, text),
        "no_advice": graders.no_advice(text, data),
        "pre_default": graders.pre_default(one, facts, data),
    }
    row.update(band=data["risk"]["band"], score=data["risk"]["score"],
               fired=graders.fired_signals(data),
               graders={k: {"ok": v.ok, "reasons": v.reasons} for k, v in results.items()},
               graders_ok=all(v.ok for v in results.values()),
               unsourced=results["source_on_numbers"].count)
    return row


def _new_run_dir(results, now):
    base = now.strftime("%Y%m%dT%H%M%SZ")
    run_id, number = base, 1
    while os.path.exists(os.path.join(results, run_id)):
        number += 1
        run_id = "{}-{}".format(base, number)
    return run_id, os.path.join(results, run_id)


def main(argv, now=None):
    parser = argparse.ArgumentParser(prog="run_evals.py", allow_abbrev=False,
                                     description="Run the golden cases and score them.")
    parser.add_argument("--cases", default=DEFAULT_CASES)
    parser.add_argument("--results", default=DEFAULT_RESULTS)
    parser.add_argument("--only", nargs="+")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else 2
    try:
        cases = case_module.load_all(args.cases, args.only)
    except case_module.CaseError as error:
        sys.stderr.write("{}\n".format(error))
        return 2
    now = now or datetime.datetime.now(datetime.timezone.utc)
    run_id, run_dir = _new_run_dir(args.results, now)
    os.makedirs(run_dir)
    rows = []
    for one in cases:
        rows.append(run_case(one, os.path.join(run_dir, one.id)))
    preflight = preflight_case(os.path.join(run_dir, "preflight"))
    bar = passbar.judge(rows)
    failures = list(bar["failures"])
    if not preflight["ok"]:
        failures.append("the preflight case failed: " + "; ".join(preflight["reasons"]))
    scores = {"run_id": run_id, "date": now.date().isoformat(), "cases": len(rows),
              "partial": bool(args.only),
              "defaulted_flagged_pct": bar["defaulted_flagged_pct"],
              "safe_high_count": bar["safe_high_count"],
              "unsourced_numbers": bar["unsourced_numbers"], "judge_avg": None,
              "pass": not failures, "failures": failures, "results": rows,
              "preflight": preflight}
    with open(os.path.join(run_dir, "scores.json"), "w", encoding="utf-8") as f:
        json.dump(scores, f, indent=2)
    earlier = history.read(args.results)
    history.append(args.results, scores)
    line = history.read(args.results)[-1]
    _print(scores, rows, history.last_full(earlier), line)
    return 0 if scores["pass"] else 1


def _print(scores, rows, before, line):
    out = sys.stdout.write
    out("Run {} ({} case(s))\n".format(scores["run_id"], scores["cases"]))
    for row in rows:
        bad = [name for name, g in row["graders"].items() if not g["ok"]]
        out("  {} [{}] band {}: {}\n".format(row["id"], row["group"], row["band"],
                                             "ok" if row["graders_ok"] else "FAIL " + ", ".join(bad)))
        for name in bad:
            for reason in row["graders"][name]["reasons"][:5]:
                out("      {}: {}\n".format(name, reason))
    out("  preflight case: {}\n".format("ok" if scores["preflight"]["ok"] else "FAIL"))
    out("Pass bar: {}\n".format("PASS" if scores["pass"] else "FAIL"))
    for why in scores["failures"]:
        out("  - {}\n".format(why))
    for text in history.compare_lines(before, line):
        out(text + "\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
