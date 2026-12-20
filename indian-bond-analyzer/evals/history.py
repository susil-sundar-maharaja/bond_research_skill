"""evals/results/history.csv: one line per run, and the comparison with the line before."""

import csv
import os
import tempfile

COLUMNS = ("run_id", "date", "cases", "defaulted_flagged_pct", "safe_high_count",
           "unsourced_numbers", "judge_avg", "pass", "partial")
# metric -> True when a higher number is better
BETTER_WHEN_HIGHER = {"defaulted_flagged_pct": True, "safe_high_count": False,
                      "unsourced_numbers": False, "judge_avg": True}


def path(results_dir):
    return os.path.join(results_dir, "history.csv")


def read(results_dir):
    try:
        with open(path(results_dir), newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def write(results_dir, rows):
    os.makedirs(results_dir, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=results_dir, prefix=".history-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        os.chmod(temp, 0o644)
        os.replace(temp, path(results_dir))
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise


def row_of(scores):
    """The history line of a scores dict (scores.json)."""
    def text(value):
        return "" if value is None else ("{:.2f}".format(value) if isinstance(value, float)
                                         else str(value))
    line = {key: text(scores.get(key)) for key in COLUMNS}
    line["pass"] = "true" if scores["pass"] else "false"
    line["partial"] = "true" if scores.get("partial") else "false"
    line["defaulted_flagged_pct"] = ("" if scores["defaulted_flagged_pct"] is None
                                     else "{:.1f}".format(scores["defaulted_flagged_pct"]))
    return line


def last_full(rows):
    """The newest line of a run of every case (not an --only run), or None."""
    full = [r for r in rows if r.get("partial") != "true"]
    return full[-1] if full else None


def append(results_dir, scores):
    rows = read(results_dir)
    rows.append(row_of(scores))
    write(results_dir, rows)


def set_judge(results_dir, run_id, average):
    """Put judge_avg on the line of run_id. Return False when the run has no line."""
    rows = read(results_dir)
    for row in rows:
        if row["run_id"] == run_id:
            row["judge_avg"] = "{:.2f}".format(average)
            write(results_dir, rows)
            return True
    return False


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def drops(before, after):
    """The names of the scores that got worse from the line before to this one. A blank number
    (no judge grade) is never a drop."""
    worse = []
    for name, higher_is_better in BETTER_WHEN_HIGHER.items():
        old, new = _number(before.get(name)), _number(after.get(name))
        if old is None or new is None:
            continue
        if (new < old) if higher_is_better else (new > old):
            worse.append(name)
    if before.get("pass") == "true" and after.get("pass") == "false":
        worse.append("pass")
    return worse


def compare_lines(before, after):
    """Plain lines for the terminal; "DROPPED" marks a worse score."""
    if after.get("partial") == "true":
        return ["Partial run (--only): not compared, and not used as the earlier run later."]
    if before is None:
        return ["No earlier run to compare with."]
    lines = ["Compared with {}:".format(before["run_id"])]
    worse = drops(before, after)
    for name in COLUMNS[2:]:
        mark = "  DROPPED" if name in worse else ""
        lines.append("  {}: {} -> {}{}".format(name, before.get(name) or "-",
                                                after.get(name) or "-", mark))
    lines.append("SCORES DROPPED: " + ", ".join(worse) if worse else "No score dropped.")
    return lines
