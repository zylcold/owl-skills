---
name: owl-rss-daily-workflow
description: Owl RSS 每日精读工作流。用于每天 07:00 执行 RSS 扫描、Top 10 精选、文章精读、综合趋势研判、报告落盘和飞书投递。优先按 docs/rss-daily-workflow-migration.md 的单 Agent 顺序流程执行，不再创建 workboard 卡片链。
tags: [owl, rss, daily-workflow, reading, feishu]
---

# Owl RSS Daily Workflow

用于 Owl 通过 task-service 执行每天 07:00 的 RSS 每日精读工作流。

## Source Of Truth

优先读取迁移文档：

```bash
sed -n '1,260p' ~/.openclaw/workspace/docs/rss-daily-workflow-migration.md
```

如果文档不可读，按本 skill 的最小流程执行。

## Workflow

### 1. Start And Scan

```bash
bash ~/.openclaw/workspace/scripts/rss-daily-flow.sh
cat ~/.openclaw/workspace/cron-outputs/rss-daily-scan.json
```

要求：

- 用 Asia/Shanghai 日期作为 `TODAY`。
- 如果 `new_article_count = 0`，必须先判断扫描是否真实成功：
  - 若 scan JSON / stdout / stderr 显示大量 `EOF`、timeout、network、connectivity、feed fetch failed，或失败 feed 数量明显异常（例如 >30%），这不是“今日无新文章”，必须记录 issue 并 `complete --status needs-retry`，summary 写清失败比例和需要网络/配置排查。
  - 只有扫描成功且无明显网络/解析错误时，才能记录 progress，完成任务，summary 写“今日无新文章”。
- 如果扫描失败，记录 issue 并 fail；不要伪造 RSS 列表。

### 2. Select Top 10

读取：

```bash
~/.openclaw/workspace/Obsidian/RSS/TODAY-rss-daily.md
```

生成：

```bash
~/.openclaw/workspace/cron-outputs/rss-top10-TODAY.json
```

选择标准：

- 优先 AI / Agent / 开发工具 / 编程语言 / 平台工程。
- 每条必须包含 `rank/title/source/url/reason`。
- 如果少于 10 篇，按实际数量输出。

### 3. Deep Read

读取 `rss-top10-TODAY.json`，对每篇文章尽量抓取全文。

输出报告：

```bash
~/.openclaw/workspace/Obsidian/Work/Reports/TODAY-RSS-Agent-精读.md
```

每篇文章至少包含：

- 标题和链接。
- 一句话摘要。
- 关键观点 3-5 条。
- 对 AI 开发者 / Agent / OpenClaw / Owl 的启示。
- 是否值得后续深挖。

如果 `web_fetch` 不可用：

- 尝试 `curl`、RSS 摘要、已有 RSS markdown。
- 明确标记 `degraded`，不得把标题摘要伪装成全文精读。

### 4. Synthesize Trends

逐篇精读后，必须在同一份报告中增加“综合趋势研判”，替代原独立 `rss-tech-trends` 任务：

- 提炼 3-5 个真正值得关注的技术信号，不得按文章逐条重复摘要。
- 每个信号必须包含：事实、作者/社区观点、证据、新意、分歧或反证、与上一轮相比的变化。
- 明确说明对 AI 开发者、Agent、OpenClaw/Owl 或用户项目的行动意义。
- 数据超过 24 小时未更新时标记 stale；不得用同一批旧数据重复生成 pass 报告。
- 调用 task-service `progress --phase trend-synthesis` 记录该阶段。

### 5. Deliver

生成精简摘要并投递飞书群。

固定投递目标：

```text
channel=feishu
target=chat:<FEISHU_CHAT_ID>
```

必须使用完整 `chat:oc_...` target，不得把占位符、裸 `oc_...` 或个人 open_id_placeholder 当作 receive_id。

如飞书工具不可用：

- 记录 issue。
- 本地报告已完整生成时，任务状态可为 `needs-review`，不能直接 `fail`。

### 6. Task-Service Recording

必须通过 task-service 记录：

```bash
python3 scripts/owl-task-service.py progress --run-id <id> --phase scan --tool rss-daily-flow --target rss --note "..."
python3 scripts/owl-task-service.py artifact --run-id <id> --type research --path "Obsidian/Work/Reports/TODAY-RSS-Agent-精读.md"
python3 scripts/owl-task-service.py complete --run-id <id> --status pass --value-score 4 --summary "..."
```

该 Markdown 是本任务的主研究产物，必须登记为 `research`；不要只登记为 `report`。

## Acceptance

不得 `pass` 的情况：

- 没有执行扫描脚本，也没有读取 `rss-daily-scan.json`。
- `new_article_count > 0` 但没有 `rss-top10-TODAY.json`。
- 精读报告未落盘。
- 报告只是标题列表，没有关键观点和开发者启示。
- 没有 3-5 条综合趋势研判，或趋势研判未区分事实、观点、证据与反证。
- 失败或降级没有记录 issue。

可 `needs-review` 的情况：

- RSS 扫描和报告成功，但飞书投递失败。
- 抓全文失败，只能基于 RSS 摘要完成，且已明确标记 degraded。
