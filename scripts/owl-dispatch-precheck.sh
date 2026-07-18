#!/bin/sh
# Start an Owl dispatch agent turn only when task-service has no active run.

set -eu

WORKSPACE="${OWL_WORKSPACE:-$HOME/.openclaw/agents/owl/workspace}"
ACTIVE_FILE="$WORKSPACE/state/task-service/active-run.json"
SERVICE="$WORKSPACE/scripts/owl-task-service.py"
TMP_BASE="${TMPDIR:-/tmp}"
MIN_FREE_MB="${OWL_DISPATCH_MIN_FREE_MB:-1024}"

precheck_blocked() {
  echo "PRECHECK_BLOCKED reason=$1 detail=$2"
  exit 75
}

if [ ! -d "$TMP_BASE" ]; then
  precheck_blocked "tmp-missing" "$TMP_BASE"
fi

free_mb=$(df -Pm "$WORKSPACE" 2>/dev/null | awk 'NR==2 {print $4}')
case "$free_mb" in
  ''|*[!0-9]*)
    precheck_blocked "disk-check-failed" "$WORKSPACE"
    ;;
esac
if [ "$free_mb" -lt "$MIN_FREE_MB" ]; then
  precheck_blocked "low-disk" "free_mb=$free_mb min_free_mb=$MIN_FREE_MB"
fi

probe_file=$(mktemp "$TMP_BASE/owl-dispatch-probe.XXXXXX" 2>/dev/null) || precheck_blocked "tmp-not-writable" "$TMP_BASE"
rm -f "$probe_file"

if [ -s "$ACTIVE_FILE" ]; then
  run_id=$(sed -n 's/.*"run_id": *"\([^"]*\)".*/\1/p' "$ACTIVE_FILE" | head -n 1)
  watcher_output=$(python3 "$SERVICE" watch-stale \
    --idle-minutes 30 \
    --fail-after-minutes 50 \
    --cooldown-minutes 30 \
    --max-pushes 3)
  watcher_status=$(printf '%s' "$watcher_output" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("status", "unknown"))')
  if [ "$watcher_status" != "auto-failed" ]; then
    echo "NO_REPLY active-run=${run_id:-unknown} watcher-status=$watcher_status"
    exit 0
  fi
  echo "STALE_RECOVERED active-run=${run_id:-unknown}; continuing dispatch"
fi

if [ "${OWL_DISPATCH_DRY_RUN:-0}" = "1" ]; then
  echo "PRECHECK_READY"
  exit 0
fi

cd "$WORKSPACE"
session_key="agent:owl:task-service-dispatch:$(date +%Y%m%d%H%M%S)"
output_file=$(mktemp "${TMPDIR:-/tmp}/owl-dispatch.XXXXXX")
error_file=$(mktemp "${TMPDIR:-/tmp}/owl-dispatch-error.XXXXXX")
trap 'rm -f "$output_file" "$error_file"' EXIT INT TERM

message='Owl task-service dispatch. Work in ~/.openclaw/agents/owl/workspace. Follow the task-service lifecycle contract in AGENTS.md. Do exactly one dispatch cycle. Run python3 scripts/owl-task-service.py next --agent owl. The shell precheck already guarantees there was no pre-existing active run: if next returns active-run, it belongs to this same agent turn after model/tool failover; RESUME that run and close it with artifact + quality-check + complete/fail, never stop and abandon it. If status=empty-ok, stop. If status=selected, start it and load only the single primary skill returned in task.skills. Do not load a generic skill chain. After start, use progress with all required flags: --run-id --phase --tool --target --note. At preflight query source-health --lookback 3. Record each attempted source with source-status and record progress at meaningful milestones and at least every 5 minutes. Every Research must contain concrete external URLs, dates and data timestamps. Register every Research/report artifact, then run quality-check --run-id RUN_ID --profile research. A pass request without a passing structured gate is rejected by task-service. Use issue for degradation. Finish with complete, or fail --type transient for temporary network/tool outages. Do not run watch-stale or directly edit task definitions/runtime state. Final answer must include run_id, task_id, status, artifact path, quality gate, and issues.'

openclaw agent \
  --agent owl \
  --session-key "$session_key" \
  --message "$message" \
  --thinking low \
  --timeout 1200 \
  --json >"$output_file" 2>"$error_file" &
pid=$!
heartbeat_seconds="${OWL_DISPATCH_HEARTBEAT_SECONDS:-20}"

echo "DISPATCH_STARTED pid=$pid"
while kill -0 "$pid" 2>/dev/null; do
  sleep "$heartbeat_seconds"
  kill -0 "$pid" 2>/dev/null && echo "DISPATCH_RUNNING pid=$pid"
done

set +e
wait "$pid"
code=$?
set -e
python3 - "$output_file" "$error_file" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
error_path = Path(sys.argv[2])
try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception as exc:
    print(json.dumps({
        "status": "invalid-agent-json",
        "error": str(exc),
        "stderr": error_path.read_text(encoding="utf-8", errors="replace")[-2000:],
    }, ensure_ascii=False))
    raise SystemExit(0)

result = data.get("result") or {}
payloads = result.get("payloads") or []
reply = "\n".join(
    str(payload.get("text"))
    for payload in payloads
    if isinstance(payload, dict) and payload.get("text")
)
agent_meta = (result.get("meta") or {}).get("agentMeta") or {}
summary = {
    "status": data.get("status"),
    "run_id": data.get("runId"),
    "summary": data.get("summary"),
    "model": agent_meta.get("model"),
    "provider": agent_meta.get("provider"),
    "usage": agent_meta.get("usage"),
    "reply": reply[-3500:] if reply else None,
}
print(json.dumps({key: value for key, value in summary.items() if value is not None}, ensure_ascii=False, indent=2))
PY
if [ "$code" -ne 0 ] && [ -s "$error_file" ]; then
  echo "AGENT_STDERR:"
  tail -c 2000 "$error_file"
fi
exit "$code"
