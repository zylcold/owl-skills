# HEARTBEAT.md — Deprecated Cron Runtime Notes

> Owl no longer uses a simulated heartbeat. Night work is driven by cron jobs. This file remains only as a compatibility note for older prompts that still reference `HEARTBEAT.md`.

## Runtime Mode

- Mode: cron-driven task service
- Task source: `state/task-service/tasks.json`
- Run events: `state/task-service/runs/YYYY-MM-DD.jsonl`
- Queue file: `tasks/QUEUE.md` is read-only documentation
- Skill: `skills/owl-task-service/SKILL.md`

## Cron Task Procedure

Each cron-triggered Owl turn must:

1. Load `skills/owl-task-service/SKILL.md`.
2. Run `python3 scripts/owl-task-service.py next --agent owl`.
3. If `status=selected`, run `start --task-id <id> --agent owl`.
4. Record key execution steps with `progress`.
5. Register Research files with `artifact`.
6. Register errors or quality gaps with `issue`.
7. Finish with `complete` or `fail`.
8. Do not edit `tasks/QUEUE.md` or task state fields directly.

## Inspection Commands

```bash
python3 scripts/owl-task-service.py summary --date YYYY-MM-DD
python3 scripts/owl-task-service.py reconcile --date YYYY-MM-DD
```
