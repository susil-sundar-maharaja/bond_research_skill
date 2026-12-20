"""Judge support, no API: the coding agent (or a person) fills in judge files by the rubric
(evals/judge-rubric.md); this script writes the empty files and scores the filled ones.

    python evals/judge.py template RUN_ID [--hand] [--results DIR]
    python evals/judge.py score RUN_ID [--results DIR]

template writes <results>/<run_id>/<case>/judge.json (grader "claude-code"), or judge-hand.json
with --hand (grader "hand"), for each case; a file that exists is never overwritten.
score checks every judge.json (5 criteria, whole scores 1 to 5, a short reason each, grader
"claude-code" or "hand"), averages the case averages into judge_avg, writes it to scores.json and
to the run's line of history.csv, and, for each case that also has judge-hand.json, reports how far
the two grades are apart (mean absolute difference over the criteria). Exit 0 ok, 1 a bad or
missing file, 2 usage.
"""

import argparse
import json
import os
import sys

import paths
import history

CRITERIA = ("reader_understanding", "claims_traceable", "no_advice_or_accusation",
            "gaps_honest", "risk_consistent")
GRADERS = ("claude-code", "hand")
JUDGE_FILE, HAND_FILE = "judge.json", "judge-hand.json"
MAX_REASON = 400


class JudgeError(Exception):
    pass


def _case_dirs(run_dir):
    return sorted(n for n in os.listdir(run_dir)
                  if os.path.isdir(os.path.join(run_dir, n)) and n != "preflight")


def _skeleton(run_id, case_id, grader):
    return {"run_id": run_id, "case_id": case_id, "grader": grader,
            "scores": {key: {"score": None, "reason": ""} for key in CRITERIA}}


def _run_dir(results, run_id):
    if not run_id or run_id in (".", "..") or any(c in run_id for c in "/\\") or os.sep in run_id:
        raise JudgeError("run id {!r} must be a folder name, with no path".format(run_id))
    return os.path.join(results, run_id)


def template(results, run_id, hand=False):
    run_dir = _run_dir(results, run_id)
    if not os.path.isdir(run_dir):
        raise JudgeError("no such run: {}".format(run_id))
    name, grader = (HAND_FILE, "hand") if hand else (JUDGE_FILE, "claude-code")
    written = []
    for case_id in _case_dirs(run_dir):
        path = os.path.join(run_dir, case_id, name)
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(_skeleton(run_id, case_id, grader), f, indent=2)
            written.append(path)
    return written


def load_grades(path, run_id, case_id):
    """The checked scores {criterion: int} of one judge file. Raise JudgeError naming the fault."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as error:
        raise JudgeError("{}: cannot be read: {}".format(path, error))
    if not isinstance(data, dict) or data.get("grader") not in GRADERS:
        raise JudgeError("{}: grader must be one of {}".format(path, ", ".join(GRADERS)))
    if data.get("run_id") != run_id or data.get("case_id") != case_id:
        raise JudgeError("{}: run_id and case_id must be {} and {}".format(path, run_id, case_id))
    marks = data.get("scores")
    if not isinstance(marks, dict) or list(marks) != list(CRITERIA):
        raise JudgeError("{}: scores must hold exactly: {}".format(path, ", ".join(CRITERIA)))
    grades = {}
    for key in CRITERIA:
        entry = marks[key]
        score = entry.get("score") if isinstance(entry, dict) else None
        reason = entry.get("reason") if isinstance(entry, dict) else None
        if not (isinstance(score, int) and not isinstance(score, bool) and 1 <= score <= 5):
            raise JudgeError("{}: {} needs a whole score from 1 to 5".format(path, key))
        if not (isinstance(reason, str) and reason.strip() and len(reason) <= MAX_REASON):
            raise JudgeError("{}: {} needs a short reason (1 to {} characters)".format(
                path, key, MAX_REASON))
        grades[key] = score
    return grades


def _is_blank(path):
    """A skeleton nobody has filled in yet (a hand file is written for every case, but only a few
    reports are graded by hand)."""
    try:
        with open(path, encoding="utf-8") as f:
            marks = json.load(f)["scores"]
        return all(e["score"] is None and not e["reason"] for e in marks.values())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _mean(numbers):
    return sum(numbers) / len(numbers)


def score(results, run_id):
    """Check and average the judge files; update scores.json and history.csv. Returns the dict
    written to scores.json["judge"] plus judge_avg."""
    run_dir = _run_dir(results, run_id)
    scores_path = os.path.join(run_dir, "scores.json")
    if not os.path.isfile(scores_path):
        raise JudgeError("no such run: {}".format(run_id))
    averages, differences, missing = {}, {}, []
    for case_id in _case_dirs(run_dir):
        path = os.path.join(run_dir, case_id, JUDGE_FILE)
        if not os.path.isfile(path):
            missing.append(case_id)
            continue
        grades = load_grades(path, run_id, case_id)
        averages[case_id] = _mean(list(grades.values()))
        hand = os.path.join(run_dir, case_id, HAND_FILE)
        if os.path.isfile(hand) and not _is_blank(hand):
            by_hand = load_grades(hand, run_id, case_id)
            differences[case_id] = _mean([abs(grades[k] - by_hand[k]) for k in CRITERIA])
    if not averages:
        raise JudgeError("no judge.json found in {}; run: judge.py template {}".format(
            run_dir, run_id))
    detail = {"cases_graded": len(averages), "cases_missing": missing,
              "case_averages": averages,
              "agreement_cases": len(differences),
              "agreement_mean_abs_diff": _mean(list(differences.values())) if differences else None,
              "agreement_by_case": differences}
    average = _mean(list(averages.values()))
    with open(scores_path, encoding="utf-8") as f:
        scores = json.load(f)
    scores["judge_avg"], scores["judge"] = average, detail
    with open(scores_path, "w", encoding="utf-8") as f:
        json.dump(scores, f, indent=2)
    history.set_judge(results, run_id, average)
    return average, detail


def main(argv):
    parser = argparse.ArgumentParser(prog="judge.py", allow_abbrev=False)
    parser.add_argument("command", choices=("template", "score"))
    parser.add_argument("run_id")
    parser.add_argument("--hand", action="store_true")
    parser.add_argument("--results", default=os.path.join(paths.EVALS, "results"))
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else 2
    try:
        if args.command == "template":
            for path in template(args.results, args.run_id, args.hand):
                sys.stdout.write("Wrote {}\n".format(path))
            return 0
        average, detail = score(args.results, args.run_id)
    except JudgeError as error:
        sys.stderr.write("{}\n".format(error))
        return 1
    sys.stdout.write("judge_avg {:.2f} over {} case(s)\n".format(average, detail["cases_graded"]))
    if detail["cases_missing"]:
        sys.stdout.write("Not graded: {}\n".format(", ".join(detail["cases_missing"])))
    if detail["agreement_cases"]:
        sys.stdout.write("Agreement with hand grades: mean absolute difference {:.2f} over {} "
                         "case(s)\n".format(detail["agreement_mean_abs_diff"],
                                            detail["agreement_cases"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
