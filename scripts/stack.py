"""Read the URLs and keys of the local Supabase stack from `supabase status`."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def stack_env(workdir: Path | None = None) -> dict[str, str]:
    """Return the local stack settings (API_URL, ANON_KEY, SERVICE_ROLE_KEY, ...)."""
    cmd = ["npx", "--no-install", "supabase", "status", "-o", "json"]
    if workdir is not None:
        cmd += ["--workdir", str(workdir)]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60, check=False)
    if result.returncode != 0:
        raise SystemExit(
            "Could not read the local Supabase status. Is the stack running? "
            "Start it with `npx supabase start`.\n" + result.stderr[-600:]
        )
    # The CLI may print notices around the JSON object: keep only the object itself.
    start, end = result.stdout.find("{"), result.stdout.rfind("}")
    if start == -1 or end <= start:
        raise SystemExit("`supabase status -o json` printed no JSON object.")
    try:
        data = json.loads(result.stdout[start : end + 1])
    except json.JSONDecodeError as error:
        raise SystemExit(f"Could not parse `supabase status -o json`: {error.msg}") from None
    return {k: str(v) for k, v in data.items()}


def target_dir() -> Path:
    """Directory of the app under test (the repo root, or a checkout of the baseline)."""
    return Path(os.environ.get("AUDIT_TARGET_DIR", ROOT)).resolve()
