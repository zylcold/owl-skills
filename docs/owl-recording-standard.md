# Owl Recording Standard

> 目标：任务执行事实由 task service 统一记录，避免 agent 手工编辑多个 Markdown 文件导致状态分叉。

## Source Of Truth

- Task state: `state/task-service/tasks.json`
- Run events: `state/task-service/runs/YYYY-MM-DD.jsonl`
- Execution log: `memory/YYYY-MM-DD.md`
- Output index: `Obsidian/Work/Owl/reports/outputs-YYYY-MM-DD.md`
- Issues: `Obsidian/Work/Owl/reports/issues-YYYY-MM-DD.md`

`memory` / `outputs` / `issues` 是 task service 根据事件生成的可读视图；运行事实以 JSONL 事件为准。

## Required Agent Calls

每次周期任务必须按顺序调用：

1. `next`
2. `start`
3. `progress`，至少记录 start/preflight/collect/analyze/write/acceptance 中实际发生的关键节点
4. `artifact`，登记 Research 或其他交付物
5. `issue`，仅在有异常、降级、质量缺口或重试需求时调用
6. `complete` 或 `fail`

## What Service Writes

task service 在 `complete` / `fail` 时写入：

- `memory/YYYY-MM-DD.md` 的任务执行记录
- `Human Timeline`
- `Tools And Sources`
- `Delivery Completeness Check`
- `outputs-YYYY-MM-DD.md` 的任务时间轴行
- `tasks.json` 的结构化状态字段

`issue` 命令负责写入 `issues-YYYY-MM-DD.md`。

## Prohibited

- 直接编辑 `state/task-service/tasks.json` 的定义或运行字段。
- 手工更新 `last_run`、`next_due`、`fail_count`、`value_score`、`skipped_cycles`。
- 手工伪造 Human Timeline。
- Research 已生成但未调用 `artifact` 就标记 `pass`。
- 有错误或质量缺口但未调用 `issue` 就结束。

## Reconcile

```bash
python3 scripts/owl-task-service.py reconcile --date YYYY-MM-DD
```

`reconcile` 只允许：

- 发现 Research 存在但没有 task-service artifact。
- 补 outputs 占位行。
- 写 issues 说明 `needs-reconcile`。

`reconcile` 不允许伪造缺失的 Human Timeline。
