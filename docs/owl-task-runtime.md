# Owl Task Service Runtime

> Owl 周期任务由本地 task service 管理。cron 负责唤醒，task service 负责派发、状态、记录和汇总。

## Runtime Model

- `cron` 在夜间窗口唤醒 Owl。
- 单个 cron turn 最多执行 1 个 task-service 返回的任务。
- 任务唯一真相：`state/task-service/tasks.json`
- 运行事件唯一真相：`state/task-service/runs/YYYY-MM-DD.jsonl`
- Agent 交互入口：`skills/owl-task-service/SKILL.md`

## Command Flow

```bash
python3 scripts/owl-task-service.py next --agent owl
python3 scripts/owl-task-service.py start --task-id <task-id> --agent owl
python3 scripts/owl-task-service.py progress --run-id <run-id> --phase collect --tool opencli --target reddit.com --note "..."
python3 scripts/owl-task-service.py artifact --run-id <run-id> --type research --path "Obsidian/Work/Research/<topic>-YYYY-MM-DD.md"
python3 scripts/owl-task-service.py issue --run-id <run-id> --type tool --severity needs-review --note "..."
python3 scripts/owl-task-service.py complete --run-id <run-id> --status pass --value-score 4 --summary "..."
python3 scripts/owl-task-service.py fail --run-id <run-id> --reason "..."
```

## Service Responsibilities

- 选择任务：周期、优先级权重、`skipped_cycles >= 5` 饥饿保护。
- 加锁：同一时间只允许一个 active run。
- 状态机：active run 超过 30 分钟无更新时 push 领取任务的 agent；超过 50 分钟仍无更新时自动 fail 并释放 active lock。
- 状态更新：`last_run`、`next_due`、`fail_count`、`value_score`、`skipped_cycles`。
- 记录生成：`memory/YYYY-MM-DD.md`、`outputs-YYYY-MM-DD.md`、`issues-YYYY-MM-DD.md`。
- 交付对账：Research、memory、outputs、issues、task state。
- 汇总：`summary --date YYYY-MM-DD` 给晨报和调研日报使用。

## Agent Responsibilities

- 执行 task-service 返回的任务。
- 用 `progress` 记录关键节点、工具、访问目标和降级路径。
- 用 `artifact` 登记 Research 或其他交付物。
- 用 `issue` 登记异常、质量不足或重试需求。
- 用 `complete` 或 `fail` 收口。
- 不直接编辑任务定义、运行状态字段或 outputs 任务行。

## Empty And Reconcile

- `next` 返回 `empty-ok` 时，以服务输出的 ready/overdue/starved 计数为准。
- `reconcile --date YYYY-MM-DD` 只补缺失索引和 issues，不伪造 Human Timeline。
- 若 Research 存在但 task-service 没有 artifact，必须标记 `needs-reconcile`。

## Stale Run State Machine

Watcher cron 只在 Owl 夜间窗口运行：`22:00-08:00 Asia/Shanghai`，每 30 分钟一次。它必须是 direct command job，不应启动完整 agent turn。

当前 cron 目标状态：

```text
schedule_expr=*/30 22-23,0-8 * * *
payload_kind=command
command=./scripts/owl-watch-stale-precheck.sh
```

Precheck 行为：

- 无 `state/task-service/active-run.json`：输出 `NO_REPLY`，退出 0，不启动 agent。
- 有 active run：调用 `watch-stale`。

有 active run 时执行：

```bash
python3 scripts/owl-task-service.py watch-stale --idle-minutes 30 --fail-after-minutes 50 --cooldown-minutes 30 --max-pushes 3 --push
```

- `< 30m`: 返回 `fresh`，不动作。
- `>= 30m` 且 `< 50m`: 发送状态更新 prompt 给领取任务的 agent，要求其 `progress` / `complete` / `fail`。
- `>= 50m`: task-service 自动 fail 当前 run，写入 memory / outputs / issues，释放 active lock。
- watcher 只处理当前 active run；它不是任务执行器，禁止调用 `next/start`。

## Next Verification

2026-06-12 早上检查 2026-06-11 夜间优化是否符合预期：

- 白天窗口 `14:00-21:59` 不应再出现 `Owl task-service stale watcher` run。
- 夜间无 active run 时，watcher summary 应为 `NO_REPLY`，tokens 应为 0 或接近 0。
- 不应再看到每次 `NO_REPLY` / `no-active-run` 消耗约 35k tokens。
- `payload_kind` 必须保持 `command`；如果退回 `agentTurn`，token 浪费会复发。
- 对比 2026-06-12 00:00-当前 与 2026-06-11 同窗口：watcher total_tokens、failed_tokens、no-active-run tokens 目标下降 >= 90%。
- 如果仍有 `scripts/owl-task-service.py failed`，先看 task-service 自身日志是否 `command_exited code=0`；若是，则是 cron 包装层误报，不应归因于 Python 服务。
