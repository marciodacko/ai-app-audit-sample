"""Fixtures and evidence recording for the access-control test suite.

Run against the app in this directory:      uv run pytest
Record evidence for the report:             scripts/reproduce.sh

A recorded run sets AUDIT_STATE and expects a database that was just rebuilt: it uses
the same made-up e-mail addresses every time (see Target.tag in harness.py).
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from harness import Actor, Target
from stack import stack_env

STATE = os.environ.get("AUDIT_STATE", "last-run")
TARGET_DIR = Path(os.environ.get("AUDIT_TARGET_DIR", ROOT)).resolve()
_results: list[dict] = []
_pending: dict[str, dict] = {}
_versions: dict[str, str | None] = {}
_steps_key = pytest.StashKey[list]()


@pytest.fixture(scope="session")
def target() -> Target:
    _versions["auth"] = (app := Target(stack_env(), TARGET_DIR)).auth_version()
    return app


@pytest.fixture(autouse=True)
def _record_steps(request, target: Target):
    """Collect every request a test makes, so the report can print it as proof."""
    target.begin_test(request.node.name)
    target.steps = []
    yield
    request.node.stash[_steps_key] = target.steps
    target.steps = None


# ---------------------------------------------------------------------------
# People and salons from the demo data (scripts/seed.py)
# ---------------------------------------------------------------------------
def _person(email: str, label: str):
    @pytest.fixture(scope="session")
    def fixture(target: Target) -> Actor:
        return target.login(email, label)

    return fixture


hannah = _person("hannah.brooks@example.com", "customer Hannah Brooks (books at Salon A)")
daniel = _person("daniel.ortiz@example.com", "customer Daniel Ortiz (books at Salon A)")
mei = _person("mei.tanaka@example.com", "customer Mei Tanaka")
lucas = _person("lucas.meyer@example.com", "customer Lucas Meyer (books at Salon A)")
sofia = _person("sofia.rossi@example.com", "customer Sofia Rossi (books at Salon B)")
priya = _person("priya@alder.example", "groomer Priya Shah (staff of Salon A only)")
tom = _person("tom@birch.example", "groomer Tom Becker (staff of Salon B only)")
olivia = _person("olivia@alder.example", "owner Olivia Bennett (Salon A)")
marcus = _person("marcus@birch.example", "owner Marcus Reed (Salon B)")
admin = _person("admin@groomingbookings.example", "platform admin Avery Quinn")


@pytest.fixture(scope="session")
def salon_a(target: Target) -> dict:
    return target.salon("alder-street")


@pytest.fixture(scope="session")
def salon_b(target: Target) -> dict:
    return target.salon("birch-lane")


# ---------------------------------------------------------------------------
# Evidence file
# ---------------------------------------------------------------------------
def _group(item: pytest.Item) -> tuple[str, str | None]:
    marker = item.get_closest_marker("finding")
    if marker:
        return "finding", marker.args[0]
    if item.get_closest_marker("control"):
        return "control", None
    return "functional", None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    report = outcome.get_result()
    entry = _pending.setdefault(item.nodeid, {"outcome": None, "message": None})

    if report.when == "setup" and report.outcome != "passed":
        entry["outcome"] = "error"
        entry["message"] = str(call.excinfo.value).splitlines()[0] if call.excinfo else "setup failed"
    elif report.when == "call":
        entry["outcome"] = report.outcome
        if call.excinfo is not None:
            text = str(call.excinfo.value).strip()
            entry["message"] = text.splitlines()[0] if text else call.excinfo.typename
        if hasattr(report, "wasxfail") and report.skipped:
            # Marked as a known open issue (xfail) and it still fails: the issue is still there.
            entry["outcome"] = "open"
    elif report.when == "teardown":
        group, finding = _group(item)
        doc = (item.function.__doc__ or "").strip() if hasattr(item, "function") else ""
        _results.append(
            {
                "id": item.nodeid.split("audit/tests/")[-1],
                "name": item.name,
                "expectation": " ".join(doc.split()),
                "group": group,
                "finding": finding,
                "outcome": entry["outcome"] or "error",
                "message": entry["message"],
                "steps": item.stash.get(_steps_key, []),
            }
        )


def _run(cmd: list[str], cwd: Path) -> str | None:
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def pytest_sessionfinish(session: pytest.Session, exitstatus: int):
    if not _results:
        return
    counts: dict[str, dict[str, int]] = {}
    for result in _results:
        bucket = counts.setdefault(result["group"], {})
        bucket[result["outcome"]] = bucket.get(result["outcome"], 0) + 1
    evidence = {
        "state": STATE,
        "generated_at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "target": {
            "commit": _run(["git", "rev-parse", "--short", "HEAD"], TARGET_DIR),
            "supabase_cli": _run(["npx", "--no-install", "supabase", "--version"], ROOT),
            "auth": _versions.get("auth"),
        },
        "counts": counts,
        "tests": _results,
    }
    out_dir = ROOT / "audit" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{STATE}.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")
