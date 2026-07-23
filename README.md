# Owl Skills

Public, sanitized Owl agent guidance and skills.

This repository contains:

- `AGENTS.md`, `SOUL.md`, `TOOLS.md`, `IDENTITY.md`, `HEARTBEAT.md`, `MEMORY.md`: sanitized Owl runtime guidance.
- `skills/owl-*`: Owl-specific skills for task service operation, research, reporting, finance, charting, and task management.
- `scripts/owl-task-service.py`: local CLI task dispatch service used by the `owl-task-service` skill.
- `scripts/owl-report-quality-gate.py`: deterministic report and chart acceptance checks.
- `scripts/owl-finance-db.py`: local SQLite finance research and alert history service; database files remain private and ignored.
- `scripts/owl-finance-alert-check.py`: deterministic five-category financial alert radar validation.
- `scripts/owl-morning-report.sh`: run audit with active financial alert visibility.
- `scripts/owl-dispatch-precheck.sh` and `scripts/owl-watch-stale-precheck.sh`: lightweight command wrappers for cron-driven dispatch and stale-run handling.
- `examples/tasks.example.json`: minimal sanitized task definition/state file.
- `tests/`: standard-library regression tests for task lifecycle, report gates, and chart validation.
- Finance primary skills validate real Charts View `type + data + options` schemas and track capital flow, fiscal/policy, earnings-window, black-swan, and technical-extreme alerts.

Not included:

- Task state, run logs, daily memory journals, reports, Obsidian vault content, databases, cron state, credentials, tokens, chat IDs, or private user data. `MEMORY.md` here is a sanitized long-term guidance file, not a runtime journal.

## Install

Copy the desired `skills/owl-*` directories into an Owl/OpenClaw workspace `skills/` directory, then reference the guidance files from the workspace root.

For task-service:

```bash
mkdir -p state/task-service
cp examples/tasks.example.json state/task-service/tasks.json
python3 scripts/owl-task-service.py task-list --agent owl
```

Cron or other schedulers should call the precheck wrappers, not edit task state directly:

```bash
./scripts/owl-dispatch-precheck.sh
./scripts/owl-watch-stale-precheck.sh
```

Each task should declare one primary domain skill. That skill owns the complete
workflow and loads optional diagnostic helpers only when needed; avoid fixed,
multi-skill chains in task definitions.

Validate the exported service and quality gates with:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

## Privacy

This export uses placeholder paths and delivery IDs such as:

- `~/.openclaw/agents/owl/workspace`
- `chat:<FEISHU_CHAT_ID>`
- `<FEISHU_OPEN_ID>`

Replace placeholders only in your private runtime workspace, not in this public repository.
