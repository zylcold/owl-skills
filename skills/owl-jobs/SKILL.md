---
name: owl-jobs
description: Owl jobs/tasks 意图路由技能。用户只说 jobs、tasks、任务、查看/创建/修改/删除 job/task 时，优先按 Owl task-service 处理；只有明确提到 cron/openclaw cron/定时器/调度时才操作 OpenClaw cron jobs。
tags: [owl, task-service, jobs, tasks, cron, scheduler]
---

# Owl Jobs / Tasks Skill

在 Owl 语境下，用户提到 `jobs`、`tasks`、`任务`、`job`、`task`、`查看/创建/修改/删除 job/task` 时，默认指 **Owl task-service 周期任务**，不是 OpenClaw cron jobs，也不是 `tasks/QUEUE.md`。

只有用户明确提到以下词时，才进入 OpenClaw cron jobs 路由：

- `cron`
- `openclaw cron`
- `定时器`
- `调度`
- `每小时唤醒/每天几点运行`
- 具体 cron job 名称，例如 `owl-morning-report`、`owl-nightly`
- 具体 cron job id

## Intent Router

先判断用户意图：

- 查看：列出、检查、确认、状态、昨晚跑了没、下次什么时候跑。
- 创建：新增、加一个、每天/每小时/某时间执行、帮我安排。
- 修改：更新 prompt、改时间、改 agent、改投递、禁用/启用、改 timeout。
- 删除：删除、移除、停掉、不再运行。
- 触发：手动跑一下、现在执行、验证流程。
- 排障：失败了、没运行、投递失败、状态不对。

默认分流：

- 用户只说 `jobs/task/任务`：先查看 Owl task-service tasks。
- 用户说 `查看 jobs`：执行 `task-service summary` + 展示 `tasks.json` 中任务状态。
- 用户说 `创建/增加 task/job`：加载 `owl-task-management` 并调用 `task-add`；不要新增 cron。
- 用户说 `修改 task/job`：加载 `owl-task-management` 并调用 `task-update`；不要直接编辑 `tasks.json`。
- 用户说 `删除 task/job`：加载 `owl-task-management` 并调用 `task-status --status disabled`；保留历史状态。
- 用户明确说 `cron jobs` 或 `定时任务`：进入 OpenClaw cron jobs 路由。
- 如果上下文明确是刚才的某个 task/job，则沿用该对象。

## Canonical Data

- Owl task-service 任务真相：`~/.openclaw/agents/owl/workspace/state/task-service/tasks.json`
- Owl task-service CLI：`~/.openclaw/agents/owl/workspace/scripts/owl-task-service.py`
- Owl 运行事件：`state/task-service/runs/YYYY-MM-DD.jsonl`
- Owl 服务日志：`state/task-service/logs/YYYY-MM-DD.jsonl`
- `tasks/QUEUE.md` 是只读迁移说明，不再保存任务状态。

OpenClaw cron jobs 仅用于调度 Owl 启动、dispatch、晨报、会话初始化等外层定时器：

- 真实 cron 数据在 SQLite：`~/.openclaw/state/openclaw.sqlite`
- 表：`cron_jobs`
- OpenClaw CLI：`openclaw cron list/show/status/run --json`
- 旧 `cron/jobs.json.migrated` 已废弃，不要读取或修改。

## Task-Service Commands

查看 Owl task-service：

```bash
cd ~/.openclaw/agents/owl/workspace
python3 scripts/owl-task-service.py summary --date YYYY-MM-DD
python3 scripts/owl-task-service.py task-list --agent owl
python3 scripts/owl-task-service.py task-show --task-id <id>
```

领取/执行一个 Owl task：

```bash
python3 scripts/owl-task-service.py next --agent owl
python3 scripts/owl-task-service.py start --task-id <task-id> --agent owl
python3 scripts/owl-task-service.py progress --run-id <run-id> --phase collect --tool <tool> --target <target> --note "..."
python3 scripts/owl-task-service.py artifact --run-id <run-id> --type research --path "Obsidian/Work/Research/..."
python3 scripts/owl-task-service.py issue --run-id <run-id> --type tool --severity needs-review --note "..."
python3 scripts/owl-task-service.py complete --run-id <run-id> --status pass --value-score 4 --summary "..."
```

对账：

```bash
python3 scripts/owl-task-service.py reconcile --date YYYY-MM-DD
```

## Task-Service Create / Modify / Disable

加载 `skills/owl-task-management/SKILL.md`，并只使用以下管理命令：

```bash
python3 scripts/owl-task-service.py task-add --file tasks/definitions/<id>.json
python3 scripts/owl-task-service.py task-update --task-id <id> --file tasks/definitions/<id>.patch.json
python3 scripts/owl-task-service.py task-status --task-id <id> --status paused --reason "..."
python3 scripts/owl-task-service.py task-status --task-id <id> --status ready --reason "..." --due-now
python3 scripts/owl-task-service.py task-status --task-id <id> --status disabled --reason "..."
```

管理服务会原子写入任务定义、校验字段并记录日志。禁止直接修改运行字段；不使用 `next` 作为只读 dry-check。

## Cron Jobs Route

只有明确进入 cron 路由时，才使用本节。

### Read Commands

优先用 CLI 查看：

```bash
openclaw cron list --json
openclaw cron show <job-id> --json
openclaw cron status --json
```

SQLite 只用于 CLI 无法表达的字段核对或批量 prompt 更新：

```bash
sqlite3 ~/.openclaw/state/openclaw.sqlite ".schema cron_jobs"
sqlite3 ~/.openclaw/state/openclaw.sqlite ".mode json" \
  "select job_id,name,agent_id,schedule_kind,schedule_expr,schedule_tz,enabled,payload_message from cron_jobs order by name;"
```

### Create Cron Job

创建前必须收敛以下字段：

- name: 短名称。
- agentId: 默认按任务归属选择；Owl 任务用 `owl`。
- schedule: cron 表达式或 every 间隔，必须带时区假设；默认 `Asia/Shanghai`。
- sessionTarget: 默认 `isolated`；Owl 夜间主会话才用 `session:owl-night`。
- wakeMode: 默认 `now`。
- payload: 明确步骤、路径、验收、禁止事项、timeout。
- delivery: 默认 `none`，除非用户明确要求投递。

不要把 Owl task-service 任务创建成 cron job。若用户要新增 Owl 夜间周期调研任务，应加载 `owl-task-management` 并使用 `task-add`，而不是新增 cron 或直接编辑 `tasks.json`。

### Modify Cron Job

修改前：

1. 用 `openclaw cron show <job-id> --json` 读取当前配置。
2. 备份 SQLite：

```bash
cp ~/.openclaw/state/openclaw.sqlite ~/.openclaw/state/openclaw.sqlite.bak.YYYY-MM-DD-<reason>
```

3. 同步更新 `payload_message` 和 `job_json.payload.message`；如果改 description，也同步 `description` 和 `job_json.description`。
4. 更新 `updated_at` 和 `runtime_updated_at_ms`。
5. 修改后用 `openclaw cron show <job-id> --json` 验证 CLI 看到的是新配置。

### Delete Or Disable Cron Job

优先禁用，不直接删除，除非用户明确说“删除”。

- 禁用：确认 job id 和 name 后更新 enabled=false 或使用 CLI 对应命令。
- 删除：必须先备份 SQLite，并在回复中说明删除的 job id/name。

### Trigger And Verify Cron Job

手动触发：

```bash
openclaw cron run <job-id> --wait --wait-timeout 10m --poll-interval 5s
```

验证：

- `status` 是否 ok。
- `lastRunAtMs` / `lastRunStatus` / `lastDurationMs` 是否更新。
- 如果是 Owl task-service dispatch，继续检查：

```bash
python3 ~/.openclaw/agents/owl/workspace/scripts/owl-task-service.py summary --date YYYY-MM-DD
tail -50 ~/.openclaw/agents/owl/workspace/state/task-service/logs/YYYY-MM-DD.jsonl
```

## Safety Rules

- 不读写 `cron/jobs.json.migrated`。
- 不把 `QUEUE.md` 当作任务状态。
- `jobs/task/任务` 默认是 Owl task-service；不要误判为 cron。
- cron jobs 只负责唤醒、dispatch、报告、初始化等外层调度。
- 不直接修改认证、账号、channel 配置。
- 不在没有备份的情况下手改 SQLite。
- 不把 cron runner ok 等同于 Owl 交付完整；Owl 交付以 task-service summary/runs/artifacts 为准。
- 用户只要求“给 prompt”时，只输出 prompt，不修改 cron。

## Response Template

查看类：

```text
当前 Owl task-service tasks:
- <title> | <id> | <priority> | next_due=<time> | status=<status> | skipped=<n>

需要关注:
- ...
```

修改类：

```text
已更新 <title> (<task-id>)。
变更: <字段>
验证: task-service summary/next 已正常。
备份: <path>
```

创建类：

```text
已创建 <title> (<task-id>)。
计划: <schedule>
执行: task-service / agent=owl
验证: <status>
```
