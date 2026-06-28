---
name: owl-task-management
description: Manage Owl task-service periodic tasks safely. Use when the user asks to list, inspect, create, modify, reprioritize, reschedule, pause, enable, disable, retry, or run an Owl task/job, or asks about task definitions and readiness. Route explicit cron/openclaw cron requests elsewhere.
---

# Owl Task Management

Manage task definitions through `scripts/owl-task-service.py`. Never edit runtime state directly.

## Scope And Routing

- Interpret bare `task`, `job`, `任务`, `查看任务`, `新增任务`, or `修改 job` as Owl task-service tasks.
- Interpret `cron`, `openclaw cron`, `定时器`, an explicit cron job name/id, or outer wake/report scheduling as OpenClaw Cron; use `owl-jobs` for that route.
- Treat `tasks/QUEUE.md` as read-only migration documentation.
- Use `owl-task-service` for task execution lifecycle after management is complete.

Canonical paths:

- CLI: `scripts/owl-task-service.py`
- Definitions and state: `state/task-service/tasks.json`
- Reusable input definitions: `tasks/definitions/*.json`
- Runtime events: `state/task-service/runs/YYYY-MM-DD.jsonl`
- Service audit log: `state/task-service/logs/YYYY-MM-DD.jsonl`

Run commands from the Owl workspace:

```bash
cd ~/.openclaw/agents/owl/workspace
```

## Inspect

```bash
python3 scripts/owl-task-service.py task-list --agent owl
python3 scripts/owl-task-service.py task-list --agent owl --priority P1
python3 scripts/owl-task-service.py task-list --agent owl --status ready
python3 scripts/owl-task-service.py task-show --task-id <id>
python3 scripts/owl-task-service.py summary --date YYYY-MM-DD
```

Use `task-show` for full definitions and `summary` for run/readiness state. Do not infer current state from memory or an old report.

## Create

Create a definition JSON, then let the service initialize runtime fields:

```bash
python3 scripts/owl-task-service.py task-add --file tasks/definitions/<id>.json
```

Required definition shape:

```json
{
  "id": "stable-english-slug",
  "title": "Readable title",
  "agent": "owl",
  "priority": "P1",
  "weight": 25,
  "schedule": {"every_hours": 24},
  "night_window": true,
  "market_sensitive": false,
  "description": "Question and expected value",
  "sources": ["specific source or tool"],
  "acceptance": ["observable acceptance criterion"],
  "skills": ["owl-goal", "owl-acceptance", "owl-report"],
  "notes": []
}
```

Rules:

- Keep `id` stable across title changes.
- Define exactly one schedule: `{"every_hours": N}` or `{"daily_at": "HH:MM", "grace_minutes": N}`.
- Use P0 only for operationally critical work; default new recurring research to P1 or P2.
- Use service weights P0=60, P1=25, P2=10, P3=5 unless there is a documented reason to override.
- Set `market_sensitive=true` only for market-data-dependent financial tasks. The service applies a lightweight weekend downweight; it does not implement exchange holiday calendars.
- Make acceptance criteria observable and include data gaps, artifact path, completion deadline, and prohibited output where relevant.
- Include domain skills explicitly. A research task normally needs goal, research/domain, acceptance, and report skills.
- Do not include runtime fields in create JSON: `status`, `last_run`, `last_summary`, `next_due`, `fail_count`, `value_score`, `skipped_cycles`.

After creation, inspect it:

```bash
python3 scripts/owl-task-service.py task-show --task-id <id>
```

New tasks are initialized as `ready` with a computed `next_due`. If the user explicitly wants eligibility tonight and the schedule is not fixed, use:

```bash
python3 scripts/owl-task-service.py task-status \
  --task-id <id> --status ready --reason "initial rollout" --due-now
```

## Update

Write a minimal JSON patch and apply it:

```bash
python3 scripts/owl-task-service.py task-update \
  --task-id <id> --file tasks/definitions/<id>.patch.json
```

Allowed definition fields:

- `title`, `agent`, `priority`, `weight`, `schedule`, `night_window`
- `market_sensitive`, `description`, `sources`, `acceptance`, `skills`, `notes`
- `allow_multiple_per_night`

The service rejects `id` and runtime fields. Never bypass the rejection by editing `tasks.json`.

When changing a schedule, state the timezone assumption. Owl uses `Asia/Shanghai`.

## Pause, Enable, Disable

Prefer non-destructive status changes. Do not delete task definitions or historical runs.

```bash
python3 scripts/owl-task-service.py task-status \
  --task-id <id> --status paused --reason "temporary pause"

python3 scripts/owl-task-service.py task-status \
  --task-id <id> --status ready --reason "dependency restored" --due-now

python3 scripts/owl-task-service.py task-status \
  --task-id <id> --status disabled --reason "retired by user"
```

- Use `paused` when work may resume.
- Use `disabled` when the task is retired but history must remain queryable.
- Interpret “delete” as `disabled` unless the user explicitly requires destructive deletion and acknowledges history loss. The service intentionally has no hard-delete command.

## Retry And Run

Retry an existing failed task through the state machine:

```bash
python3 scripts/owl-task-service.py retry-task \
  --task-id <id> --reason "dependency recovered" --reset-fail-count
```

For explicit immediate execution, first ensure there is no active run, then use the normal lifecycle from `owl-task-service`:

```bash
python3 scripts/owl-task-service.py start --task-id <id> --agent owl
```

Do not start tasks merely to validate configuration. `task-show`, `task-list`, tests, and a dispatch snapshot are sufficient for dry checks.

## Verification

After every mutation:

1. Run `task-show --task-id <id>`.
2. Run `task-list --agent owl` or the relevant filter.
3. Confirm schedule, priority, skills, acceptance, status, and `next_due`.
4. Confirm `state/task-service/tasks.json` parses as JSON.
5. For service code changes, run:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

6. Do not call `next` as a read-only check when a pure snapshot or list is enough; `next` writes dispatch audit events.

## Failure Handling

- Duplicate id: inspect the existing task; update it or choose a genuinely distinct id.
- Invalid definition: fix every validation detail; do not remove acceptance criteria to force success.
- Active run: do not alter its runtime state. Let it complete/fail or handle it through stale recovery.
- Failed dependency: pause the task or use transient failure/retry; do not mark it broken manually.
- Unknown task: list tasks and resolve the stable id before updating.
- Service mutation failure: report the error and leave state untouched; atomic writes preserve the previous file.

## Response Contract

Report the task title/id, operation, changed fields, priority, schedule, status, next due time, validation result, and residual risks.
