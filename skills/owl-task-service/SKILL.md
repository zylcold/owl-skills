---
name: owl-task-service
description: Owl 夜间任务派发服务交互技能。用于获取任务、开始运行、记录进度、登记产出与问题、执行质量门、完成交付和读取汇总。
---

# Owl Task Service

Owl 的周期任务由本地任务服务管理。任务领取、进度、产出、问题、完成和汇总都必须通过 `scripts/owl-task-service.py` 完成。

## Hard Rules

- 不手写任务状态字段：`last_run`、`next_due`、`fail_count`、`value_score`、`skipped_cycles`。
- 不手工补 `outputs-YYYY-MM-DD.md` 任务行；由服务在 `complete` / `fail` 时写入。
- `memory/YYYY-MM-DD.md` 的任务级执行记录由服务写入；agent 只负责在任务过程中调用 `progress` 记录关键节点。
- 如果工具失败、数据不足、验收不通过，先调用 `source-status` / `issue`，再 `complete --status needs-review` 或 `fail`。
- 研究任务请求 pass 前必须先登记 artifact，再调用 `quality-check --profile research`；task-service 不接受正文自报的 `Quality Gate pass`。
- 网络、限流、临时 API/工具不可用属于 transient failure：使用 `fail --type transient`，不得累计成永久 `broken`。
- 每轮只执行 `next` 返回的一个任务。
- 收到 task-service stale watcher 的状态更新 prompt 时，只处理 prompt 中指定的 `run_id`；不要调用 `next/start`。

## Command Sequence

## Task Management

本 skill 只负责 `next/start/progress/artifact/quality-check/issue/complete/fail` 运行生命周期。定义管理请求直接使用 `owl-task-management`，不要同时加载两个 skill。

### 1. Get Next Task

```bash
python3 scripts/owl-task-service.py next --agent owl
```

返回：

- `status=selected`: 执行返回的 `task.id`。
- `status=empty-ok`: 不执行任务；不要自行选择其他任务。
- `status=active-run`: 有未完成 run；先处理该 run 或等待。

### 2. Start

```bash
python3 scripts/owl-task-service.py start --task-id <task-id> --agent owl
```

保存返回的 `run.run_id`。之后所有记录都使用这个 run id。

### 3. Progress

关键节点都要记录：

```bash
python3 scripts/owl-task-service.py progress \
  --run-id <run-id> \
  --phase collect \
  --tool opencli \
  --target reddit.com \
  --note "searched 24h hot discussions"
```

建议阶段：

- `preflight`
- `collect`
- `read`
- `analyze`
- `write`
- `acceptance`
- `record`

### 3.1 Source Health And Circuit Breaker

任务开始后先读取全局来源健康状态：

```bash
python3 scripts/owl-task-service.py source-health --lookback 3
```

每次实际访问来源后记录结果：

```bash
python3 scripts/owl-task-service.py source-status \
  --run-id <run-id> \
  --source x-twitter \
  --status unavailable \
  --note "login wall; no usable results"
```

- 连续 3 次 `unavailable/failed` 后 `circuit=open`。
- 熔断后本夜跳过重复完整搜索，只允许一次轻量探测；改用独立 fallback，并降低结论置信度。
- 探测恢复后记录 `--status ok`，circuit 自动关闭。
- `degraded` 不打开熔断，但必须进入 data quality 和 issue。

### 4. Artifact

Research 或其他交付物生成后登记：

```bash
python3 scripts/owl-task-service.py artifact \
  --run-id <run-id> \
  --type research \
  --path "Obsidian/Work/Research/<topic>-YYYY-MM-DD.md"
```

Research 必须保存具体外部 URL、来源/发布日期、抓取时间和数据时间戳。登记前先直接运行本地确定性预检并修订失败项：

```bash
python3 scripts/owl-report-quality-gate.py "Obsidian/Work/Research/<report>.md" --profile research
```

金融主任务还要直接运行其 chart checker、finance alert checker 和 Finance DB report-scoped validate。只有本地预检通过后才登记 artifact，然后运行结构化质量门：

```bash
python3 scripts/owl-task-service.py quality-check \
  --run-id <run-id> \
  --profile research
```

返回 `ok=false` 时在当前 turn 立即修订报告，再重新运行 `quality-check`。金融、黄金和重点科技公司任务会额外执行真实 ChartsView schema 校验和五类 Financial Alert Radar 校验；不能用代码块数量或正文自报替代。10 分钟是最大修复窗口，不要 sleep 等待；若无法补齐，使用 `needs-review` 收口，不得请求 pass 或留下 active run。

### 5. Issue

有异常或质量不足时登记：

```bash
python3 scripts/owl-task-service.py issue \
  --run-id <run-id> \
  --type tool \
  --severity needs-review \
  --source reddit \
  --source-status unavailable \
  --note "opencli reddit timeout; downgraded to bailian"
```

### 6. Complete

通过验收：

```bash
python3 scripts/owl-task-service.py complete \
  --run-id <run-id> \
  --status pass \
  --value-score 4 \
  --summary "完成金融市场与中国重点行业调研"
```

未完全通过但有产出：

```bash
python3 scripts/owl-task-service.py complete \
  --run-id <run-id> \
  --status needs-review \
  --value-score 3 \
  --summary "完成但缺少结构化行情数据"
```

失败：

```bash
python3 scripts/owl-task-service.py fail \
  --run-id <run-id> \
  --reason "tool chain unavailable"
```

临时基础设施失败：

```bash
python3 scripts/owl-task-service.py fail \
  --run-id <run-id> \
  --type transient \
  --reason "network egress unavailable"
```

管理员确认依赖恢复后，可让 `broken/fail/needs-retry` 任务重新进入调度，禁止直接编辑 `tasks.json`：

```bash
python3 scripts/owl-task-service.py retry-task \
  --task-id <task-id> \
  --reason "dependency probe recovered" \
  --reset-fail-count
```

## Summary And Reconcile

晨报或人工检查：

```bash
python3 scripts/owl-task-service.py summary --date YYYY-MM-DD
```

对账：

```bash
python3 scripts/owl-task-service.py reconcile --date YYYY-MM-DD
```

`reconcile` 只补占位索引和问题记录，不伪造 Human Timeline。

夜间覆盖审计：

```bash
python3 scripts/owl-task-service.py night-audit --date YYYY-MM-DD --write-issues
```

`night-audit` 检查前一日 22:00-23:00 + 当日 00:00-07:00 的期望槽位，识别 `missing` / `fail` / 非 pass 槽位，并写入每日 issues，便于复盘 dispatch 空窗。

## Stale Watcher Prompt

服务只在 Owl 夜间窗口运行 watcher：`22:00-08:00 Asia/Shanghai`，每小时 `:10/:40`（间隔 30 分钟）。cron payload 必须是 direct command precheck，而不是 `agentTurn`。

当前 watcher cron 形态：

- Schedule: `10,40 22-23,0-8 * * *`
- Payload kind: `command`
- Command: `./scripts/owl-watch-stale-precheck.sh`
- No active run: 输出 `NO_REPLY`，不启动 Owl agent，不消耗模型 tokens。

它维护 active run 的自动状态机：

- active run 超过 30 分钟没有任何 `progress` / `artifact` / `issue` / `complete` / `fail` 事件：watcher 向领取任务的 agent 发送一段状态更新 prompt。
- active run 超过 50 分钟仍没有状态更新：task-service 自动 `fail` 当前 run，写入 memory / outputs / issues，并清除 active lock。
- `fail/needs-retry` 的 `next_due` 自动设为 10 分钟后，允许同一夜重试；不会等完整任务周期。

收到该 prompt 时：

1. 不领取新任务。
2. 不编辑任务定义或运行状态。
3. 只处理 prompt 中指定的 `run_id`。
4. 如果仍在执行，立即调用 `progress` 更新当前阶段。
5. 如果已有交付物，先 `artifact`，再 `complete`。
6. 如果阻塞、放弃或无法恢复，先 `issue`，再 `fail`。

有 active run 时，precheck 脚本才调用 watcher 命令：

```bash
python3 scripts/owl-task-service.py watch-stale \
  --idle-minutes 30 \
  --fail-after-minutes 50 \
  --cooldown-minutes 30 \
  --max-pushes 3 \
  --push-timeout-seconds 45 \
  --push
```

`stale_watch` 和 `agent_push_requested` 是监控事件，不算 agent 工作进度，也不得刷新 idle 计时。只有 `progress` / `artifact` / `issue` / `quality_gate` 等任务活动可以延后自动失败。

## Dispatch Precheck

小时 dispatch cron 使用 command payload 执行 `scripts/owl-dispatch-precheck.sh`：

- Schedule 固定为 `5 22-23,0-7 * * *`（Asia/Shanghai）。dispatch 在每小时 `:05` 运行，让整点 watcher 先清理超过 50 分钟的 stale run，禁止改回与 watcher 冲突的整点。
- 有 `active-run.json`：直接输出 `NO_REPLY active-run=<id>`，不启动 agent turn。
- 若 active run 已超过 50 分钟，dispatch precheck 先调用 watcher 自动失败并清锁，然后在同一个小时继续派发，避免丢失槽位。
- 无 active run：才调用 `openclaw agent` 执行一个 dispatch cycle。
- wrapper 每 20 秒输出运行心跳，避免长任务被 command `noOutputTimeout` 误杀。
- 同一夜已 `pass/needs-review/skipped` 的任务不会重复领取；失败任务仍可重试。

Cron watcher 输出规则：

- 如果 precheck 返回 `NO_REPLY`，这是成功状态，不是失败；不得启动 agent 做解释。
- 如果 watcher 返回 `status=no-active-run`，这是成功状态，不是失败；回复一句 `no-active-run` 后结束。
- 如果 watcher 返回 `status=fresh`，这是成功状态，不要继续推送；回复一句 `fresh` 后结束。
- 如果 watcher 返回 `status=stale-skip-push`，这是受 cooldown/max-pushes 控制的成功状态；回复该 status 后结束。
- 只有命令自身非 0 退出、JSON `ok=false`、或 `status=auto-failed/stale-pushed` 且 push 失败时，才报告异常。
- watcher turn 禁止调用 `next/start`，避免把监控任务误变成任务派发。

## Next-Day Verification Note

2026-06-12 早上复核 2026-06-11 夜间 watcher 优化效果时，必须检查：

- `cron_jobs` 中 `owl-task-service-stale-watcher` 仍为 `payload_kind=command`，`schedule_expr=*/30 22-23,0-8 * * *`。
- 2026-06-11 14:00-21:59 不应再出现 stale watcher run；如果出现，说明夜间窗口约束未生效。
- 22:00-08:00 无 active run 时，watcher run 的 summary 应为 `NO_REPLY`，单次 tokens 应为 0 或接近 0。
- `no-active-run` / `NO_REPLY` 不应再消耗约 35k tokens；若仍出现，说明 cron 仍在走 agentTurn 或旧会话。
- 若夜间存在 active run，允许 watcher 调用 `watch-stale` 并产生少量 command tokens；只有 stale-pushed/auto-failed 才应触发 agent push。
- 需要对比 2026-06-12 00:00-当前 vs 2026-06-11 同窗口：watcher total_tokens、failed_tokens、no-active-run tokens 应显著下降，目标降幅 >= 90%。
- 若 watcher 连续 3 次 error，或 1 小时内 failed watcher tokens > 100k，建议立即暂停 watcher 或降频；不要把 `watch-stale` 重新塞回 dispatch prompt。

## Acceptance

任务结束前必须确认：

- `complete` 或 `fail` 已调用。
- `artifact` 已登记 Research 文件；没有 Research 时明确 `n/a`。
- 异常已调用 `issue`。
- `summary --date YYYY-MM-DD` 能看到本轮 run。
