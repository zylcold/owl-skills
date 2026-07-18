# Owl Current Architecture

> Status: active implementation baseline. Last updated: 2026-07-18.

## Runtime Model

- OpenClaw cron 在 `22:00-08:00 Asia/Shanghai` 唤醒 Owl。
- `scripts/owl-dispatch-precheck.sh` 只在没有 active run 时启动 agent turn。
- 每个 turn 最多执行一个 task-service 任务。
- 定义与当前状态：`state/task-service/tasks.json`。
- 运行事实：`state/task-service/runs/YYYY-MM-DD.jsonl`。
- 服务审计：`state/task-service/logs/YYYY-MM-DD.jsonl`。
- 不存在 Markdown 任务事实源。

## Dispatch Flow

1. `next --agent owl` 返回一个任务或 `empty-ok`。
2. `start` 创建唯一 active run。
3. Agent 只加载 `task.skills` 返回的一个主技能。
4. Agent 用 `progress` 和 `source-status` 上报执行事实。
5. Research 落盘后用 `artifact` 登记。
6. `quality-check` 执行结构化内容门；金融主技能还执行图表数量、fence 和表格上限检查。
7. `complete` 或 `fail` 更新状态并生成 memory / outputs / issues 视图。
8. stale watcher 仅在 active run 30 分钟无更新时 push，50 分钟自动 fail。

## Skill Model

任务定义只保存一个主技能：

- 通用研究：`owl-research`
- 金融市场与中国行业：`owl-financial-research`
- 黄金：`owl-gold-research`
- 重点科技公司：`owl-megacap-equity-research`
- RSS：`owl-rss-daily-workflow`
- Hermes：`owl-hermes-ecosystem`

`owl-goal`、`owl-close-reading`、`owl-deep-research`、`owl-chart`、`owl-acceptance` 和 `owl-report` 是专项诊断工具，不是固定依赖链。

## Recording And Delivery

- Daily execution log: `memory/YYYY-MM-DD.md`
- Output index: `Obsidian/Work/Owl/reports/outputs-YYYY-MM-DD.md`
- Issues: `Obsidian/Work/Owl/reports/issues-YYYY-MM-DD.md`
- Research: `Obsidian/Work/Research/`
- Morning report: `Obsidian/Work/Owl/reports/report_YYYY-MM-DD.md`
- Archive: `Obsidian/Work/Owl/archive/YYYY-MM/`

task-service 根据 JSONL 事件生成任务级 Markdown 视图。晨报本地生成与 Feishu delivery 分离；夜间普通任务不得主动外发。

## Safety

- 不 push、不部署、不删除、不修改认证配置。
- 不直接编辑任务运行字段，不伪造 timeline 或 quality gate。
- 外部来源失败时记录降级并降低状态，不用推断填补数据。
- 历史 heartbeat、Markdown task list 和 dated migration drafts 仅供回顾，不参与当前运行。
