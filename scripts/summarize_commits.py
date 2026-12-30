"""Summary of scripts/check_each_commit.sh: what each commit closes, and what it breaks.

Reads the result files that script leaves in .audit-steps/ (one per commit, in order).
A finding is closed at a commit when every one of its tests passes there.

Usage:  uv run scripts/summarize_commits.py [results-directory]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from stack import ROOT

results = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".audit-steps"
steps = sorted(results.glob("step-*.json"))
labels = {path: path.with_suffix(".txt").read_text().strip() for path in steps}
width = max((len(label) for label in labels.values()), default=0)
closed_before: set[str] = set()
problems = 0
for path in steps:
    tests = json.loads(path.read_text())["tests"]
    by_finding: dict[str, list[str]] = {}
    for test in tests:
        if test["group"] == "finding":
            by_finding.setdefault(test["finding"], []).append(test["outcome"])
    closed = {finding for finding, outcomes in by_finding.items() if all(o == "passed" for o in outcomes)}
    others = {t["id"]: t["outcome"] for t in tests if t["group"] != "finding"}
    reopened = sorted(closed_before - closed)
    broken = sorted(test for test, outcome in others.items() if outcome != "passed")
    note = ", ".join(sorted(closed - closed_before)) or "no finding"
    line = f"{labels[path]:<{width}}  closes {note}"
    if reopened or broken:
        problems += 1
        line += f"  !! reopened: {reopened} broken: {broken}"
    print(line)
    closed_before = closed
print()
print("Every commit keeps what was closed before it and breaks nothing." if not problems else f"{problems} commit(s) need a look.")
sys.exit(1 if problems else 0)
