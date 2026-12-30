#!/usr/bin/env bash
# Rebuilds the evidence behind the report.
#
# Runs the same test suite twice, each time on a freshly rebuilt local database:
#   1. against the app as received (git tag audit-baseline, checked out in .audit-baseline/)
#   2. against the fixed app (the current checkout)
# and writes audit/evidence/baseline.json and audit/evidence/fixed.json.
#
# Needs Docker, Node, uv and the dependencies installed (npm ci, uv sync).
# Everything runs on this machine. Nothing is sent to a hosted project.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASELINE_DIR="$ROOT/.audit-baseline"
cd "$ROOT"

supabase() { npx --no-install supabase "$@"; }

stop_stack() {
  supabase stop --workdir "$1" >/dev/null 2>&1 || true
}

run_state() {
  local state="$1" app_dir="$2"
  echo
  echo "== $state: clean database from ${app_dir#"$ROOT"/}"
  # The stack is restarted from this directory so that its own auth settings and
  # functions are the ones running, then the database is rebuilt from its migrations.
  stop_stack "$app_dir"
  supabase start --workdir "$app_dir" >/dev/null
  supabase db reset --workdir "$app_dir" >/dev/null
  uv run scripts/seed.py
  uv run scripts/write_env.py "$app_dir"
  (cd "$app_dir" && npm run build >/dev/null)
  # The baseline run is expected to fail: check_evidence.py judges both runs afterward.
  AUDIT_STATE="$state" AUDIT_TARGET_DIR="$app_dir" uv run pytest || true
}

# --- the app as received
if [ ! -d "$BASELINE_DIR" ]; then
  git worktree add --detach "$BASELINE_DIR" audit-baseline >/dev/null
else
  git -C "$BASELINE_DIR" checkout --quiet --detach audit-baseline
fi
if [ ! -e "$BASELINE_DIR/node_modules" ]; then
  if cmp -s package-lock.json "$BASELINE_DIR/package-lock.json"; then
    ln -s "$ROOT/node_modules" "$BASELINE_DIR/node_modules"
  else
    (cd "$BASELINE_DIR" && npm ci >/dev/null)
  fi
fi

# --- the fixed app needs a webhook signing secret; a random local one will do
if [ ! -f supabase/functions/.env ]; then
  printf 'STRIPE_WEBHOOK_SECRET=local-%s\n' "$(openssl rand -hex 24)" > supabase/functions/.env
fi

run_state baseline "$BASELINE_DIR"
run_state fixed "$ROOT"
stop_stack "$ROOT"

echo
uv run scripts/check_evidence.py
