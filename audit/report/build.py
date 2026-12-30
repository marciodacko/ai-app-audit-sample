"""Build the audit report (HTML, then PDF).

    npm ci --prefix audit/report     # typefaces, once
    uv run audit/report/build.py

Words come from findings.toml. Everything else is read, not typed:
  - scores are computed from the CVSS vectors (cvss.py);
  - requests, responses and test results come from audit/evidence/{baseline,fixed}.json,
    which scripts/reproduce.sh records;
  - page numbers in the text are read back from the printed PDF, so the report is printed
    until they stop changing (twice, as a rule);
  - code excerpts are cut from the real files, located by the text of their first
    and last line, so a changed file breaks the build instead of printing stale code.

The PDF is printed by headless Chrome. Set CHROME to its path if it is not found.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "out"
PDF = HERE / "sample-audit-report-marcio-dacko.pdf"
FONTS = HERE / "node_modules" / "@fontsource-variable"

sys.path.insert(0, str(HERE))
import cvss

LEXERS = {".sql": "plpgsql", ".ts": "typescript", ".tsx": "tsx", ".jsonc": "json"}
OUTCOME_WORDS = {"passed": "Rule holds", "failed": "Rule broken", "open": "Rule broken, still open"}
# Headings the text refers to by page. The key is the placeholder used in findings.toml.
SECTION_PAGES = {
    "The audit at a glance": "p_glance",
    "What was audited, and how": "p_areas",
    "Findings in detail": "p_findings",
    "What was already right": "p_right",
    "The app still works": "p_works",
    "Observations": "p_observations",
    "Scope, method and limits": "p_scope",
    "About this sample": "p_sample",
    "Appendix: every test and its result": "p_appendix",
}


# --------------------------------------------------------------------------- text
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def inline(text: str) -> Markup:
    """`code`, *emphasis* and [text](link) in otherwise plain text."""
    out, parts = [], str(text).split("`")
    for index, part in enumerate(parts):
        if index % 2:
            out.append(f"<code>{escape(part)}</code>")
            continue
        html = LINK.sub(r'<a href="\2">\1</a>', str(escape(part)))
        pieces = html.split("*")
        out.append("".join(f"<em>{p}</em>" if i % 2 else p for i, p in enumerate(pieces)))
    return Markup("".join(out))


UUID = re.compile(r"\b([0-9a-f]{8})-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")


SKIP_KEYS = {"excerpts", "refs", "ref", "about_ref", "links", "vector", "where", "repo_url"}


def typeset(value, key: str | None = None):
    """Typographic apostrophes in the prose of findings.toml (never in code, paths or links)."""
    if key in SKIP_KEYS:
        return value
    if isinstance(value, dict):
        return {k: typeset(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [typeset(item, key) for item in value]
    if isinstance(value, str):
        parts = value.split("`")
        return "`".join(part if index % 2 else part.replace("'", "’") for index, part in enumerate(parts))
    return value


class Values(dict):
    """What the placeholders in findings.toml stand for. A page not known yet prints as 00."""

    def __missing__(self, key: str) -> str:
        if key.startswith("p_"):
            return "00"
        raise SystemExit(f"findings.toml uses the placeholder {{{key}}}, which build.py does not know")


def fill(value, values: Values, key: str | None = None):
    """Put counts, versions and page numbers into the prose of findings.toml."""
    if key in SKIP_KEYS:
        return value
    if isinstance(value, dict):
        return {k: fill(v, values, k) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(item, values, key) for item in value]
    if isinstance(value, str):
        return re.sub(r"\{([a-z][a-z0-9_]*)\}", lambda match: str(values[match.group(1)]), value)
    return value


def prose(text: str | None) -> str:
    """Typographic quotes in sentences that come from the tests (rules, notes, verdicts)."""
    if not text:
        return ""
    text = re.sub(r"(?<=\w)'(?=\w)", "’", text)
    text = re.sub(r"'([^']*)'", r"‘\1’", text)
    return text.replace("'", "’")


def sentence(text: str) -> str:
    return text if not text or text.endswith((".", "!", "?")) else text + "."


def ranges(ids: list[str]) -> list[tuple[str, str]]:
    """F-02, F-03, F-04, F-11 -> (F-02, F-04), (F-11, F-11). Only runs of three or more collapse."""
    runs: list[list[str]] = []
    for item in ids:
        if runs and int(item[2:]) == int(runs[-1][-1][2:]) + 1:
            runs[-1].append(item)
        else:
            runs.append([item])
    out = []
    for run in runs:
        out += [(run[0], run[-1])] if len(run) >= 3 else [(item, item) for item in run]
    return out


def compact(value, limit: int) -> str:
    """One line of evidence: ids shortened to their first block, long text cut with an ellipsis."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
    text = UUID.sub(lambda match: match.group(1) + "…", text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def hours(value: float) -> str:
    return f"{value:.1f} h"


def breakable(text: str, after: str = "/_.") -> Markup:
    """Let long paths and identifiers wrap after a slash, an underscore or a dot."""
    out = []
    for char in str(text):
        out.append(str(escape(char)))
        if char in after:
            out.append("<wbr>")
    return Markup("".join(out))


def request_text(text: str) -> Markup:
    """A request line wraps after a separator, never in the middle of a field name."""
    return breakable(text, after="?&,/")


# ----------------------------------------------------------------------- excerpts
def excerpt(spec: dict) -> dict:
    path = ROOT / spec["file"]
    lines = path.read_text().splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(spec["start"])]
    if len(starts) != 1:
        raise SystemExit(f"{spec['file']}: expected one line starting with {spec['start']!r}, found {len(starts)}")
    first = starts[0]
    ends = [i for i in range(first, len(lines)) if lines[i].startswith(spec["end"])]
    if not ends:
        raise SystemExit(f"{spec['file']}: no line starting with {spec['end']!r} after line {first + 1}")
    last = ends[0] + spec.get("extra", 0)
    chosen = textwrap.dedent("\n".join(lines[first : last + 1])).splitlines()

    lexer = get_lexer_by_name(LEXERS[path.suffix])
    formatter = HtmlFormatter(nowrap=True)
    rows = []
    for offset, line in enumerate(chosen):
        # One line at a time: a function body between $$ markers would otherwise be one long string.
        code = highlight(line, lexer, formatter).rstrip("\n") if line.strip() else ""
        rows.append({"number": first + 1 + offset, "code": Markup(code)})
    return {
        "file": spec["file"],
        "first": first + 1,
        "last": last + 1,
        "rows": rows,
        "more": spec.get("more"),
    }


# ----------------------------------------------------------------------- evidence
def load_evidence(state: str) -> dict:
    path = ROOT / "audit" / "evidence" / f"{state}.json"
    if not path.is_file():
        raise SystemExit(f"{path} is missing. Run scripts/reproduce.sh first.")
    data = json.loads(path.read_text())
    data["by_id"] = {test["id"]: test for test in data["tests"]}
    return data


def describe(step: dict | None, missing: str) -> dict:
    """What one side of the proof table prints for a step."""
    if step is None:
        return {"status": "", "head": missing, "detail": [], "missing": True}
    response, status = step["response"], step["status"]
    head, detail = "", []
    if "rows" in response:
        count = response["rows"]
        head = f"{count} row" + ("" if count == 1 else "s")
        if response.get("sample"):
            detail.append(compact(response["sample"][0], 118))
    elif "accounts" in response:
        head = f"{response['accounts']} accounts"
        detail.append(", ".join(response["sample"][:3]) + ", …")
    elif "session" in response:
        head = "signed in" if response["session"].startswith("issued") else "no session"
        confirmed = response["user"].get("email_confirmed_at")
        detail.append("e-mail marked as confirmed" if confirmed else "e-mail not confirmed")
    elif "body" in response:
        body = response["body"]
        message = body.get("message") or body.get("msg") or body.get("error") if isinstance(body, dict) else None
        if isinstance(message, str):
            head = message
            code = body.get("error_code") or body.get("code") or body.get("statusCode")
            if code and str(code) != str(status):
                detail.append(f"code {code}")
        else:
            head = compact(body, 118)
    elif "text" in response:
        head = compact(response["text"], 118)
    elif status is not None:
        head = "created, empty response body" if status == 201 else "empty response body"
    elif list(response) == ["result"]:
        head = str(response["result"])
    else:
        for key, value in response.items():
            detail.append(f"{key}: {compact(value, 110)}")
        head, detail = detail[0], detail[1:]
    return {"status": "" if status is None else str(status), "head": head, "detail": detail, "missing": False}


def request_line(step: dict) -> list[Markup]:
    if step["status"] is None:
        return []
    lines = [request_text(compact(f"{step['method']} {step['path']}", 104))]
    if "request_body" in step:
        lines.append(request_text(compact(step["request_body"], 104)))
    return lines


def merge_steps(before: list[dict], after: list[dict]) -> list[tuple[dict | None, dict | None]]:
    """Pair the steps of the two runs by their note, keeping the order of each run."""
    pairs, i, j = [], 0, 0
    while i < len(before) or j < len(after):
        if i < len(before) and j < len(after) and before[i]["note"] == after[j]["note"]:
            pairs.append((before[i], after[j]))
            i, j = i + 1, j + 1
        elif j < len(after) and (i >= len(before) or before[i]["note"] in [s["note"] for s in after[j + 1 :]]):
            pairs.append((None, after[j]))
            j += 1
        else:
            pairs.append((before[i], None))
            i += 1
    return pairs


def proof_for(test_id: str, baseline: dict, fixed: dict, missing_before: str, missing_after: str) -> dict:
    before, after = baseline["by_id"][test_id], fixed["by_id"][test_id]
    noted = lambda test: [s for s in test["steps"] if s["note"]]
    rows = []
    for b, a in merge_steps(noted(before), noted(after)):
        # A recorded run uses the same made-up names every time (Target.tag in the harness),
        # so the request of either run stands for both.
        step = b or a
        # On a sign-up or sign-in the step itself says who is acting; the request carries no session.
        unnamed = str(step.get("path", "")).startswith("/auth/v1/") and step["actor"].startswith("anonymous visitor")
        rows.append(
            {
                "actor": "" if unnamed else prose(step["actor"]),
                "note": prose(step["note"]),
                "request": request_line(step),
                "before": describe(b, missing_before),
                "after": describe(a, missing_after),
            }
        )
    return {
        "rule": prose(before["expectation"]),
        "rows": rows,
        "before": {
            "outcome": before["outcome"],
            "word": "Rule holds" if before["outcome"] == "passed" else "Rule broken",
            "message": sentence(prose(before["message"])),
        },
        "after": {
            "outcome": after["outcome"],
            "word": OUTCOME_WORDS[after["outcome"]],
            "message": sentence(prose(after["message"])),
        },
    }


# -------------------------------------------------------------------------- charts
INK, RULE, MUTED = "#16202a", "#c3ccd4", "#5b6772"


def mini_scale(score: float, is_open: bool) -> Markup:
    """One score on a 0 to 10 line, with the CVSS band limits as ticks."""
    width, y = 96.0, 8.0
    x = lambda value: 4 + value / 10 * (width - 8)
    ticks = "".join(f'<line x1="{x(t):.1f}" y1="{y - 3}" x2="{x(t):.1f}" y2="{y + 3}"/>' for t in (0, 4, 7, 9, 10))
    fill = "#fff" if is_open else INK
    return Markup(
        f'<svg class="mini-scale" viewBox="0 0 {width:g} 16" width="{width:g}pt" height="16pt" role="img" '
        f'aria-label="Score {score} on a scale from 0 to 10">'
        f'<g stroke="{RULE}" stroke-width="0.9"><line x1="{x(0):.1f}" y1="{y}" x2="{x(10):.1f}" y2="{y}"/>{ticks}</g>'
        f'<circle cx="{x(score):.1f}" cy="{y}" r="3.6" fill="{fill}" stroke="{INK}" stroke-width="1.3"/></svg>'
    )


def strip_plot(findings: list[dict]) -> Markup:
    """Every finding as a dot on the CVSS scale. Filled: fixed. Hollow: open.

    Dots that would overlap share one column, drawn at their mean score (a Wilkinson dot plot).
    """
    width, radius, gap = 497.0, 4.0, 1.4
    pad, step = 10.0, 2 * radius + gap
    x = lambda value: pad + value / 10 * (width - 2 * pad)

    columns: list[list[dict]] = []
    for finding in sorted(findings, key=lambda f: (f["score"], f["status"] == "open", f["id"])):
        if columns and x(finding["score"]) - x(columns[-1][0]["score"]) < step:
            columns[-1].append(finding)
        else:
            columns.append([finding])
    levels = max(len(column) for column in columns)
    top = 16.0
    axis = top + levels * step + 3
    height = axis + 38

    bands = [("Low", 0, 4), ("Medium", 4, 7), ("High", 7, 9), ("Critical", 9, 10)]
    counts = {name: sum(1 for f in findings if f["severity"] == name) for name, _, _ in bands}
    parts = [
        (
            f'<svg class="strip-plot" viewBox="0 0 {width:g} {height:.1f}" width="{width:g}pt" height="{height:.1f}pt" '
            f'role="img" aria-label="Findings by CVSS score">'
        ),
        f'<line x1="{x(0):.1f}" y1="{axis:.1f}" x2="{x(10):.1f}" y2="{axis:.1f}" stroke="{INK}" stroke-width="0.9"/>',
    ]
    for tick in (0, 4, 7, 9, 10):
        parts.append(
            f'<line x1="{x(tick):.1f}" y1="{axis:.1f}" x2="{x(tick):.1f}" y2="{axis + 5:.1f}" stroke="{INK}" stroke-width="0.9"/>'
            f'<text x="{x(tick):.1f}" y="{axis + 15:.1f}" class="tick">{tick}</text>'
        )
    for name, low, high in bands:
        middle = (x(low) + x(high)) / 2
        parts.append(
            f'<text x="{middle:.1f}" y="{axis + 30:.1f}" class="band">{name} '
            f'<tspan class="band-count">({counts[name]})</tspan></text>'
        )
    for column in columns:
        cx = sum(x(f["score"]) for f in column) / len(column)
        for level, finding in enumerate(column):
            cy = axis - 3 - radius - level * step
            is_open = finding["status"] == "open"
            parts.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius - (0.65 if is_open else 0)}" '
                f'fill="{"#fff" if is_open else INK}" stroke="{INK if is_open else "#fff"}" stroke-width="1.3"/>'
            )
            # Two dots get a name: the open one, beside it, and the critical one, above it.
            if is_open:
                parts.append(
                    f'<text x="{cx + radius + 4:.1f}" y="{cy + 2.7:.1f}" class="dot-label beside">'
                    f'{finding["id"]}, open</text>'
                )
            elif finding["severity"] == "Critical":
                label_y = axis - 3 - len(column) * step - 3
                parts.append(f'<text x="{cx:.1f}" y="{label_y:.1f}" class="dot-label">{finding["id"]}</text>')
    fixed_count = sum(1 for f in findings if f["status"] == "fixed")
    open_count = len(findings) - fixed_count
    parts.append(
        f'<circle cx="{pad + 4:.1f}" cy="{top + 2:.1f}" r="{radius}" fill="{INK}"/>'
        f'<text x="{pad + 14:.1f}" y="{top + 5:.1f}" class="legend">fixed and retested ({fixed_count})</text>'
        f'<circle cx="{pad + 4:.1f}" cy="{top + 17:.1f}" r="{radius - 0.65}" fill="#fff" stroke="{INK}" stroke-width="1.3"/>'
        f'<text x="{pad + 14:.1f}" y="{top + 20:.1f}" class="legend">open ({open_count})</text>'
    )
    parts.append("</svg>")
    return Markup("".join(parts))


# ------------------------------------------------------------------------- context
# A PDF cannot hold a variable font, so the printer would draw every glyph as a shape
# (a "Type 3" font): bigger files and rougher text in some viewers. The build therefore
# cuts a static font for each weight and optical size the stylesheet asks for.
#   family, package, axes in the file name, style, weight, optical size
CUTS = [
    ("Source Serif 4", "source-serif-4", "opsz", "normal", 400, 13),
    ("Source Serif 4", "source-serif-4", "opsz", "normal", 650, 13),
    ("Source Serif 4", "source-serif-4", "opsz", "italic", 400, 13),
    ("Source Serif 4", "source-serif-4", "opsz", "italic", 650, 13),
    ("Source Serif 4 Title", "source-serif-4", "opsz", "normal", 650, 24),
    ("Source Serif 4 Display", "source-serif-4", "opsz", "normal", 700, 45),
    ("Source Sans 3", "source-sans-3", "wght", "normal", 400, None),
    ("Source Sans 3", "source-sans-3", "wght", "normal", 650, None),
    ("Source Sans 3", "source-sans-3", "wght", "normal", 700, None),
    ("Source Sans 3", "source-sans-3", "wght", "italic", 400, None),
    ("Source Code Pro", "source-code-pro", "wght", "normal", 400, None),
    ("Source Code Pro", "source-code-pro", "wght", "normal", 500, None),
    ("Source Code Pro", "source-code-pro", "wght", "normal", 650, None),
    ("Source Code Pro", "source-code-pro", "wght", "normal", 700, None),
    ("Source Code Pro", "source-code-pro", "wght", "italic", 400, None),
]


def font_faces() -> str:
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    cut_dir = OUT / "fonts"
    cut_dir.mkdir(parents=True, exist_ok=True)
    css = []
    for family, package, axes, style, weight, optical_size in CUTS:
        source = FONTS / package / "files" / f"{package}-latin-{axes}-{style}.woff2"
        if not source.is_file():
            raise SystemExit(f"{source} is missing. Run: npm ci --prefix audit/report")
        name = f"{family.replace(' ', '')}-{style.capitalize()}{weight}"
        cut = cut_dir / f"{name}.ttf"
        if not cut.is_file() or cut.stat().st_mtime < source.stat().st_mtime:
            location = {"wght": weight} | ({"opsz": optical_size} if optical_size else {})
            font = instancer.instantiateVariableFont(TTFont(source), location)
            for record in font["name"].names:
                if record.nameID in (4, 6):  # full name and PostScript name: one per cut
                    record.string = name
            font.flavor = None
            font.save(cut)
        css.append(
            f'@font-face {{ font-family: "{family}"; font-style: {style}; font-weight: {weight}; '
            f'src: url("{cut.as_uri()}") format("truetype"); }}'
        )
    return "\n".join(css)


def keep_together(html: str) -> str:
    """No line break inside "e-mail", "sign-up" or a finding id such as F-08."""
    out, skip = [], None
    for part in re.split(r"(<[^>]+>)", html):
        if part.startswith("<"):
            tag = re.match(r"</?([a-zA-Z0-9]+)", part)
            name = tag.group(1).lower() if tag else ""
            if skip is None and name in ("svg", "style", "script", "title") and not part.startswith("</"):
                skip = name
            elif skip == name and part.startswith("</"):
                skip = None
        elif skip is None:
            part = re.sub(r"\b([Ee]-mail|F-\d\d|[Ss]ign-(?:up|in))\b", r'<span class="nb">\1</span>', part)
        out.append(part)
    return "".join(out)


def build_context(pages: dict[str, int]) -> dict:
    raw = tomllib.loads((HERE / "findings.toml").read_text())
    baseline, fixed = load_evidence("baseline"), load_evidence("fixed")
    values = Values(
        findings=len(raw["findings"]),
        fixed=sum(1 for f in raw["findings"] if f["status"] == "fixed"),
        tests=len(baseline["tests"]),
        supabase_cli=baseline["target"]["supabase_cli"],
        auth_version=fixed["target"].get("auth") or "version not recorded",
        **pages,
    )
    data = typeset(fill(raw, values))

    findings = []
    for raw_finding in data["findings"]:
        score = cvss.base_score(raw_finding["vector"])
        tests = [t for t in baseline["tests"] if t["finding"] == raw_finding["id"]]
        if not tests:
            raise SystemExit(f"{raw_finding['id']} has no test in the evidence")
        anchor = raw_finding["id"].lower()
        finding = {
            **raw_finding,
            "anchor": anchor,
            "page_key": "p_" + anchor.replace("-", ""),
            "score": score,
            "severity": cvss.severity(score),
            "vector_short": raw_finding["vector"].removeprefix("CVSS:3.1/"),
            "scale": mini_scale(score, raw_finding["status"] == "open"),
            "effort_label": raw_finding.get("effort_text") or f"{raw_finding.get('effort', 0):.1f}",
            "excerpts": [excerpt(spec) for spec in raw_finding.get("excerpts", [])],
            "proofs": [
                proof_for(
                    t["id"],
                    baseline,
                    fixed,
                    raw_finding.get("missing_before", "Not reached."),
                    raw_finding.get("missing_after", "Not reached."),
                )
                for t in tests
            ],
        }
        finding["effort_label"] += " h"
        # The report must not claim a fix the evidence does not show.
        results = {p["after"]["outcome"] for p in finding["proofs"]}
        expected = {"passed"} if raw_finding["status"] == "fixed" else {"open"}
        if results != expected or any(p["before"]["outcome"] == "passed" for p in finding["proofs"]):
            raise SystemExit(f"{raw_finding['id']} is marked '{raw_finding['status']}' but the evidence says {results}")
        findings.append(finding)
    known = {f["id"] for f in findings}
    strays = {t["finding"] for t in baseline["tests"] if t["finding"]} - known
    if strays:
        raise SystemExit(f"The evidence has tests for {sorted(strays)}, which findings.toml does not describe")

    by_priority = sorted(findings, key=lambda f: (-f["score"], f["id"]))
    fixed_findings = [f for f in findings if f["status"] == "fixed"]
    severities = ["Critical", "High", "Medium", "Low"]

    def simple(group: str) -> list[dict]:
        rows = []
        for test in baseline["tests"]:
            if test["group"] != group:
                continue
            after = fixed["by_id"][test["id"]]
            if test["outcome"] != "passed" or after["outcome"] != "passed":
                raise SystemExit(f"{group} test {test['name']} did not pass in both runs")
            noted = [s for s in test["steps"] if s["note"]]
            noted_after = [s for s in after["steps"] if s["note"]]
            rows.append(
                {
                    "rule": prose(test["expectation"]),
                    "steps": [
                        {"note": prose(b["note"]), "before": describe(b, ""), "after": describe(a, "")}
                        for b, a in zip(noted, noted_after, strict=True)
                    ],
                }
            )
        return rows

    def result_word(test: dict, outcome: str, still_open: bool) -> str:
        if test["group"] == "functional":
            return "works" if outcome == "passed" else "fails"
        if outcome == "passed":
            return "rule holds"
        return "rule broken, open" if still_open and outcome == "open" else "rule broken"

    inventory = []
    for test in baseline["tests"]:
        after = fixed["by_id"][test["id"]]
        file, _, name = test["id"].partition("::")
        inventory.append(
            {
                "file": file,
                "name": name,
                "tag": test["finding"] or ("control" if test["group"] == "control" else "user flow"),
                "before": result_word(test, test["outcome"], False),
                "after": result_word(test, after["outcome"], True),
            }
        )

    finding_tests_before = [t for t in baseline["tests"] if t["group"] == "finding"]
    finding_tests_after = [t for t in fixed["tests"] if t["group"] == "finding"]
    counts = {
        "findings": len(findings),
        "fixed": len(fixed_findings),
        "open": len(findings) - len(fixed_findings),
        "by_severity": [(name, sum(1 for f in findings if f["severity"] == name)) for name in severities],
        "tests": len(baseline["tests"]),
        "finding_tests": len(finding_tests_before),
        "broke_before": sum(1 for t in finding_tests_before if t["outcome"] != "passed"),
        "held_after": sum(1 for t in finding_tests_after if t["outcome"] == "passed"),
        "open_after": sum(1 for t in finding_tests_after if t["outcome"] != "passed"),
        "open_ids": sorted({t["finding"] for t in finding_tests_after if t["outcome"] != "passed"}),
        "controls": sum(1 for t in baseline["tests"] if t["group"] == "control"),
        "flows": sum(1 for t in baseline["tests"] if t["group"] == "functional"),
        "effort_fixed": hours(sum(f.get("effort", 0) for f in fixed_findings)),
        "baseline": baseline["counts"],
        "fixed_run": fixed["counts"],
    }
    summary = dict(data["summary"])
    summary["causes"] = [{**row, "ranges": ranges(row["findings"])} for row in summary["causes"]]

    screenshot = HERE / "assets" / "dashboard.png"
    return {
        "report": data["report"],
        "summary": summary,
        "areas": data["areas"],
        "observations": data["observations"],
        "method": data["method"],
        "findings": findings,
        "by_priority": by_priority,
        "finding_by_id": {f["id"]: f for f in findings},
        "counts": counts,
        "pages": values,
        "controls": simple("control"),
        "flows": [{"rule": prose(row["rule"])} for row in simple("functional")],
        "inventory": inventory,
        "commits": {"baseline": baseline["target"]["commit"], "fixed": fixed["target"]["commit"]},
        "strip_plot": strip_plot(findings),
        "screenshot": screenshot.as_uri() if screenshot.is_file() else None,
        "font_faces": Markup(font_faces()),
        "css": Markup((HERE / "report.css").read_text()),
    }


# --------------------------------------------------------------------------- output
def find_chrome() -> str:
    candidates = [os.environ.get("CHROME"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
    for candidate in candidates:
        if candidate and shutil.which(candidate):
            return shutil.which(candidate)
    raise SystemExit("Chrome not found. Set CHROME to the path of a Chrome or Chromium binary.")


SECTIONS_BEFORE = ["The audit at a glance", "What was audited, and how", "Findings in detail"]
SECTIONS_AFTER = [
    "What was already right",
    "The app still works",
    "Observations",
    "Scope, method and limits",
    "About this sample",
    "Appendix: every test and its result",
]
squeeze = lambda text: re.sub(r"\s+", "", text)


def same_heading(printed: str, heading: str) -> bool:
    """The printer glues wrapped lines together and repeats a heading that opens a page."""
    return squeeze(printed) in (squeeze(heading), squeeze(heading) * 2)


def page_numbers(context: dict) -> dict[str, int]:
    """Where the printer put each heading the text refers to, read from its bookmarks."""
    import pikepdf

    entries: list[tuple[int, str, int]] = []
    with pikepdf.open(PDF) as pdf:
        index = {page.objgen: number + 1 for number, page in enumerate(pdf.pages)}

        def walk(items, depth: int) -> None:
            for item in items:
                entries.append((depth, item.title, index[item.destination[0].objgen]))
                walk(item.children, depth + 1)

        with pdf.open_outline() as outline:
            walk(outline.root, 0)

    pages: dict[str, int] = {}
    keyed = {item["title"]: "p_" + item["key"] for item in context["observations"] if "key" in item}
    current = None
    for depth, title, page in entries:
        if depth == 1:
            current = next((f for f in context["findings"] if same_heading(title, f["title"])), None)
            if current:
                pages[current["page_key"]] = page
        if current and same_heading(title, "Owner action required"):
            pages[current["page_key"] + "_owner"] = page
        if current and same_heading(title, "Options"):
            pages[current["page_key"] + "_options"] = page
        for heading, key in (SECTION_PAGES | keyed).items():
            if same_heading(title, heading):
                pages.setdefault(key, page)
    return pages


def finish(context: dict) -> None:
    """Document properties and bookmarks, written here instead of left to the printer."""
    import pikepdf

    report = context["report"]
    findings = context["findings"]

    with pikepdf.open(PDF, allow_overwriting_input=True) as pdf:
        with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
            meta["dc:title"] = f"{report['title']}: {report['subject']} ({report['kind'].lower()})"
            meta["dc:creator"] = [report["author"]]
            meta["dc:description"] = f"{report['kind']}, version {report['version']}, {report['date']}"
            meta["xmp:CreatorTool"] = "audit/report/build.py"

        # The printer makes a bookmark of every heading. Its destinations are right, so they
        # are kept, under titles written here: the sections, and one entry per finding.
        wanted = (
            [(title, title) for title in SECTIONS_BEFORE]
            + [(f["title"], f"{f['id']}  {f['short']}") for f in findings]
            + [(title, title) for title in SECTIONS_AFTER]
        )
        with pdf.open_outline() as outline:
            cover = outline.root[0]
            printed = list(cover.children)
            kept = []
            for heading, title in wanted:
                while printed and not same_heading(printed[0].title, heading):
                    printed.pop(0)
                if not printed:
                    raise SystemExit(f"No bookmark found for the heading: {heading}")
                kept.append(pikepdf.OutlineItem(title, destination=printed.pop(0).destination))
            first, last = len(SECTIONS_BEFORE), len(SECTIONS_BEFORE) + len(findings)
            kept[first - 1].children.extend(kept[first:last])
            outline.root[:] = [
                pikepdf.OutlineItem("Summary", destination=cover.destination),
                *kept[:first],
                *kept[last:],
            ]
        pdf.save(PDF, linearize=True)


def print_pdf(page: Path) -> None:
    subprocess.run(
        [
            find_chrome(),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            "--generate-pdf-document-outline",
            "--virtual-time-budget=10000",
            f"--print-to-pdf={PDF}",
            page.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=180,
    )


def main() -> int:
    env = Environment(
        loader=FileSystemLoader(HERE),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["inline"] = inline
    env.filters["breakable"] = breakable
    OUT.mkdir(exist_ok=True)
    page = OUT / "report.html"

    # The text quotes page numbers, and the page numbers depend on the text: print, read
    # the numbers back, and print again until they stay put.
    pages: dict[str, int] = {}
    for _ in range(4):
        context = build_context(pages)
        html = keep_together(env.get_template("template.html").render(**context))
        page.write_text(html)
        print_pdf(page)
        found = page_numbers(context)
        if found == pages:
            break
        pages = found
    else:
        raise SystemExit("The page numbers did not settle after four passes.")
    if re.search(r"\bpage 00\b", html):
        raise SystemExit("A page reference in findings.toml points at a heading the report does not have.")

    finish(context)
    print(f"Wrote {PDF.relative_to(ROOT)} ({PDF.stat().st_size // 1024} kB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
