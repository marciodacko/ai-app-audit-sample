#!/usr/bin/env bash
# Replays the fixes one commit at a time.
#
# Starting at the audit-baseline tag, for every later commit that touches the app
# (src/ or supabase/) it rebuilds the local database from that commit's migrations,
# builds that commit's front-end and runs today's test suite against it. Then it
# prints, commit by commit, which findings were closed and whether any other test
# changed its result, and keeps that summary in audit/evidence/each-commit.txt.
# Well under a minute per commit once the Docker images are on the machine.
#
# Needs the same tools as scripts/reproduce.sh. Everything runs on this machine.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STEP_DIR="$ROOT/.audit-step"
RESULTS="$ROOT/.audit-steps"
cd "$ROOT"

supabase() { npx --no-install supabase "$@"; }

# Runs a command without its output, and prints that output only if the command fails.
quiet() {
  local log
  log="$(mktemp)"
  if ! "$@" >"$log" 2>&1; then
    cat "$log" >&2
    rm -f "$log"
    return 1
  fi
  rm -f "$log"
}

if [ ! -f supabase/functions/.env ]; then
  printf 'STRIPE_WEBHOOK_SECRET=local-%s\n' "$(openssl rand -hex 24)" > supabase/functions/.env
fi
rm -rf "$RESULTS" && mkdir -p "$RESULTS"

commits=("$(git rev-parse 'audit-baseline^{commit}')")
while read -r commit; do commits+=("$commit"); done < <(git rev-list --reverse audit-baseline..HEAD -- src supabase)

index=0
for commit in "${commits[@]}"; do
  name="$(printf 'step-%02d' "$index")"
  index=$((index + 1))
  if [ ! -d "$STEP_DIR" ]; then
    git worktree add --detach "$STEP_DIR" "$commit" >/dev/null 2>&1
  else
    git -C "$STEP_DIR" checkout --quiet --detach "$commit"
  fi
  # The front-end dependencies are the same in every commit, so one install serves them all.
  cmp -s package-lock.json "$STEP_DIR/package-lock.json" || {
    echo "package-lock.json differs at $commit: install its dependencies in $STEP_DIR first." >&2
    exit 1
  }
  [ -e "$STEP_DIR/node_modules" ] || ln -s "$ROOT/node_modules" "$STEP_DIR/node_modules"
  cp supabase/functions/.env "$STEP_DIR/supabase/functions/.env"

  supabase stop --workdir "$STEP_DIR" >/dev/null 2>&1 || true
  quiet supabase start --workdir "$STEP_DIR"
  quiet supabase db reset --workdir "$STEP_DIR"
  quiet uv run scripts/seed.py
  quiet uv run scripts/write_env.py "$STEP_DIR"
  (cd "$STEP_DIR" && quiet npm run build)
  # Failing tests are the point of the early commits: the summary below judges the results.
  AUDIT_STATE="$name" AUDIT_TARGET_DIR="$STEP_DIR" uv run pytest >/dev/null 2>&1 || true
  mv "audit/evidence/$name.json" "$RESULTS/$name.json"
  git log -1 --format='%h %s' "$commit" > "$RESULTS/$name.txt"
  echo "tested $(cat "$RESULTS/$name.txt")"
done
supabase stop --workdir "$STEP_DIR" >/dev/null 2>&1 || true

echo
uv run scripts/summarize_commits.py "$RESULTS" | tee audit/evidence/each-commit.txt
