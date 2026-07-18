# Owl Improvement Plan

> Scope: P0 and P1 stabilization after the 2026-05-02 architecture review.

## P0: Stabilize Morning Handoff

### 1. Slim morning report generation

Status: done.

`owl-morning-report.sh` v6 now only reads the latest Owl memory log and writes a local Markdown report. It no longer scans large research files or performs expensive synthesis inside the 08:00 cron window.

### 2. Split generation from delivery

Status: policy set.

The morning path should remain two-stage:

1. Owl generates `Obsidian/Work/Owl/reports/report_YYYY-MM-DD.md`.
2. A separate Feishu delivery job reads that report and publishes it.

If delivery fails, the local report is still the source of truth.

### 3. Use Feishu as the current delivery channel

Status: documented.

Historical Discord-first language should be treated as obsolete. Current delivery is Feishu unless the user explicitly asks to re-enable Discord.

### 4. Mark old nocturnal-agent research as historical

Status: done.

The 2026-04-12 research report is now marked as historical research, not current operating instructions.

## P1: Align Docs and Task-Service State

### 1. Maintain current architecture doc

Status: done.

See `docs/owl-current-architecture.md`.

### 2. Keep this improvement plan current

Status: done.

This file is the working stabilization plan.

### 3. Use structured task-service state

Status: baseline added.

`state/task-service/tasks.json` stores task definitions and runtime fields; mutations go through `owl-task-service.py`:

- `last_run`
- `next_due`
- `fail_count`
- `value_score`
- `skipped_cycles`
- `status`

### 4. Keep task dispatch local and deterministic

Status: decided.

JSON/JSONL and file locking remain the task-service source of truth. OpenClaw cron itself uses SQLite, but Owl task dispatch does not parse cron storage.

### 5. Tighten night safety behavior

Status: documented in AGENTS.md.

Owl should self-enforce stricter night rules even if runtime config grants broad tools.

## P1.5: Reduce Unnecessary /new Commands

**问题：** 超过 60% 的 Owl 会话发送 `/new` 指令，意味着每次任务都新建 session，上下文无法累积，token 浪费严重。

**建议：**
- 分析哪些任务真的需要新 session，哪些可以在同一 session 内连续执行
- 批量合并小任务，减少 session 创建次数
- 评估对 token 成本和执行效率的影响

Status: identified 2026-05-05. 待进一步分析。

## P2: Later Work

- Memory decay and archive automation.
- Recall Store heartbeat-noise filtering.
- Consider SQLite for Owl task-service only if JSON locking or query scale becomes a measured bottleneck.
- Narrower runtime sandbox and tool profile.
- Cron deduplication and delivery target cleanup.
