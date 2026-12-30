"""Check that both recorded test runs match what the report says.

The report gives each finding a status in audit/report/findings.toml. This script
holds the two runs in audit/evidence/ against it:

  - a finding marked "fixed": every one of its tests breaks the rule in the app as
    received and is refused after the fixes;
  - a finding marked "open": its tests break the rule in both runs;
  - every finding in the report has tests, and every test belongs to a finding in it;
  - the access rules that were already right and the user flows pass in both runs.
"""

from __future__ import annotations

import json
import sys
import tomllib
from collections import Counter

from stack import ROOT

EVIDENCE = ROOT / "audit" / "evidence"
REPORT = ROOT / "audit" / "report" / "findings.toml"


def load(state: str) -> dict:
    path = EVIDENCE / f"{state}.json"
    if not path.is_file():
        raise SystemExit(f"{path} is missing. Run scripts/reproduce.sh first.")
    return json.loads(path.read_text())


def main() -> int:
    status = {finding["id"]: finding["status"] for finding in tomllib.loads(REPORT.read_text())["findings"]}
    problems: list[str] = []
    seen: set[str] = set()
    for state in ("baseline", "fixed"):
        tests = load(state)["tests"]
        findings = [t for t in tests if t["group"] == "finding"]
        others = [t for t in tests if t["group"] != "finding"]
        for test in findings:
            seen.add(test["finding"])
            if test["finding"] not in status:
                problems.append(f"{state}: {test['name']} tests {test['finding']}, which the report does not describe")
                continue
            if state == "baseline":
                expected = {"failed", "open"}
            else:
                expected = {"passed"} if status[test["finding"]] == "fixed" else {"open"}
            if test["outcome"] not in expected:
                problems.append(
                    f"{state}: {test['finding']} {test['name']} is '{test['outcome']}', "
                    f"the report needs {' or '.join(sorted(expected))}"
                )
        for test in others:
            if test["outcome"] != "passed":
                problems.append(f"{state}: {test['group']} test {test['name']} is '{test['outcome']}'")
        by_outcome = Counter(t["outcome"] for t in findings)
        summary = ", ".join(f"{count} {outcome}" for outcome, count in sorted(by_outcome.items()))
        passed_others = sum(1 for t in others if t["outcome"] == "passed")
        print(f"{state:9} security tests: {summary} | controls and user flows: {passed_others} of {len(others)} passed")
    problems += [f"{finding} is in the report but has no test in the evidence" for finding in sorted(set(status) - seen)]

    fixed = sorted(finding for finding, value in status.items() if value == "fixed")
    still_open = sorted(finding for finding, value in status.items() if value != "fixed")
    print(f"report    {len(fixed)} findings fixed, {len(still_open)} open ({', '.join(still_open) or 'none'})")

    if problems:
        print("\nNot as the report says:")
        for line in problems:
            print("  -", line)
        return 1
    print("\nBoth runs match the report.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
