"""Write the frontend .env from the running local stack.

Only the variables listed in .env.example are written, so the template decides what
reaches the browser bundle.

Usage:  uv run scripts/write_env.py [app-directory]
"""

from __future__ import annotations

import sys
from pathlib import Path

from stack import ROOT, stack_env

SOURCES = {
    "VITE_SUPABASE_URL": "API_URL",
    "VITE_SUPABASE_PUBLISHABLE_KEY": "ANON_KEY",
    # Only the app as received asks for this one (finding F-01). The fixed app does not.
    "VITE_SUPABASE_SERVICE_ROLE_KEY": "SERVICE_ROLE_KEY",
}


def main() -> int:
    app_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT
    env = stack_env()
    lines = []
    for raw in (app_dir / ".env.example").read_text().splitlines():
        name = raw.split("=", 1)[0].strip()
        if not name or name.startswith("#"):
            continue
        if name not in SOURCES:
            raise SystemExit(f"{name} is in .env.example but this script does not know how to fill it.")
        lines.append(f"{name}={env[SOURCES[name]]}")
    (app_dir / ".env").write_text("\n".join(lines) + "\n")
    print(f"Wrote {app_dir / '.env'} with: {', '.join(line.split('=', 1)[0] for line in lines)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
