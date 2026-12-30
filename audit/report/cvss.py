"""CVSS 3.1 base score, computed from the vector so the report cannot drift from it.

Formula and constants: FIRST, "CVSS v3.1 Specification Document", section 7.
Run this file to check the implementation against published example scores.
"""

from __future__ import annotations

import math

_AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}
_AC = {"L": 0.77, "H": 0.44}
_PR_UNCHANGED = {"N": 0.85, "L": 0.62, "H": 0.27}
_PR_CHANGED = {"N": 0.85, "L": 0.68, "H": 0.5}
_UI = {"N": 0.85, "R": 0.62}
_CIA = {"H": 0.56, "L": 0.22, "N": 0.0}

_WORDS = {
    "AV": ("Attack vector", {"N": "network", "A": "adjacent network", "L": "local", "P": "physical"}),
    "AC": ("Attack complexity", {"L": "low", "H": "high"}),
    "PR": ("Privileges required", {"N": "none", "L": "low (any account)", "H": "high"}),
    "UI": ("User interaction", {"N": "none", "R": "required"}),
    "S": ("Scope", {"U": "unchanged", "C": "changed"}),
    "C": ("Confidentiality", {"H": "high", "L": "low", "N": "none"}),
    "I": ("Integrity", {"H": "high", "L": "low", "N": "none"}),
    "A": ("Availability", {"H": "high", "L": "low", "N": "none"}),
}


def parse(vector: str) -> dict[str, str]:
    prefix, _, rest = vector.partition("/")
    if prefix != "CVSS:3.1":
        raise ValueError(f"Not a CVSS 3.1 vector: {vector}")
    metrics = dict(part.split(":") for part in rest.split("/"))
    if set(metrics) != set(_WORDS):
        raise ValueError(f"Vector needs exactly the eight base metrics: {vector}")
    return metrics


def _roundup(value: float) -> float:
    """Smallest number with one decimal that is >= value (the spec's Roundup, safe for floats)."""
    scaled = round(value * 100000)
    if scaled % 10000 == 0:
        return scaled / 100000.0
    return (math.floor(scaled / 10000) + 1) / 10.0


def base_score(vector: str) -> float:
    m = parse(vector)
    changed = m["S"] == "C"
    iss = 1 - (1 - _CIA[m["C"]]) * (1 - _CIA[m["I"]]) * (1 - _CIA[m["A"]])
    impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if changed else 6.42 * iss
    privileges = (_PR_CHANGED if changed else _PR_UNCHANGED)[m["PR"]]
    exploitability = 8.22 * _AV[m["AV"]] * _AC[m["AC"]] * privileges * _UI[m["UI"]]
    if impact <= 0:
        return 0.0
    total = impact + exploitability
    return _roundup(min(1.08 * total if changed else total, 10))


def severity(score: float) -> str:
    if score == 0:
        return "None"
    if score < 4:
        return "Low"
    if score < 7:
        return "Medium"
    if score < 9:
        return "High"
    return "Critical"


def in_words(vector: str) -> list[tuple[str, str]]:
    """The vector spelled out, for readers who do not read CVSS shorthand."""
    m = parse(vector)
    return [(_WORDS[key][0], _WORDS[key][1][m[key]]) for key in ("AV", "AC", "PR", "UI", "S", "C", "I", "A")]


if __name__ == "__main__":
    examples = {
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H": 9.8,
        "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H": 8.8,
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N": 6.1,
        "CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H": 7.8,
        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H": 10.0,
        "CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:N/A:N": 3.1,
        "CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:N/I:N/A:N": 0.0,
    }
    for vector, expected in examples.items():
        got = base_score(vector)
        assert got == expected, f"{vector}: expected {expected}, got {got}"
        print(f"{got:>4}  {severity(got):8}  {vector}")
    print("CVSS 3.1 examples match.")
