#!/bin/sh
# Lightweight wrapper for Owl task-service stale watcher.
# Avoids starting an agent turn when there is no active task-service run.

set -eu

WORKSPACE="${OWL_WORKSPACE:-$HOME/.openclaw/agents/owl/workspace}"
ACTIVE_FILE="$WORKSPACE/state/task-service/active-run.json"
SERVICE="$WORKSPACE/scripts/owl-task-service.py"

if [ ! -s "$ACTIVE_FILE" ]; then
  echo "NO_REPLY"
  exit 0
fi

cd "$WORKSPACE"

# Emit immediately so the command runner does not kill a legitimate push while
# the short recovery agent turn is still starting.
echo "WATCH_STALE run=$(sed -n 's/.*\"run_id\": *\"\([^\"]*\)\".*/\1/p' "$ACTIVE_FILE" | head -n 1)"

python3 "$SERVICE" watch-stale \
  --idle-minutes 30 \
  --fail-after-minutes 50 \
  --cooldown-minutes 30 \
  --max-pushes 3 \
  --push-timeout-seconds 45 \
  --push || {
  code=$?
  echo "WATCHER_ERROR: owl-task-service watch-stale exited $code" >&2
  exit "$code"
}
