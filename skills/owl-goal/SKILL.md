---
name: owl-goal
description: Owl 夜间调研任务的 Goal 定义技能。研究类 QUEUE 任务开始前必须使用，用于把泛泛的“扫描/总结”收敛成可验收的问题、增量目标和决策信号。
tags: [owl, research, goal, planning]
---

# Owl Goal

用于每个研究类 QUEUE 任务的开始阶段。目标是先定义“要回答什么”，再开始搜索，避免调研变成浅层摘要。

## When To Use

以下任务必须先使用本 skill：

- OpenClaw 生态监控
- Code Agent 产品全景追踪
- RSS 技术趋势追踪
- Swift 状态管理生态追踪
- GitHub Trending 监控
- Agent 架构深度调研
- 任何需要搜索、调研、趋势判断、竞品对比的任务

## Required Output

在 memory 的本轮任务记录中追加 `## Goal`：

```md
## Goal

- Question 1: <本轮必须回答的问题>
- Question 2: <与上一轮相比要验证的增量>
- Decision Signal: <什么信号会改变结论或触发白天行动>
```

## Goal Rules

- 至少 1 个核心问题，最多 3 个。
- 必须包含“与上一轮相比”的增量目标。
- 必须说明什么发现会改变判断或触发行动。
- 不允许只写“扫描动态”“总结趋势”“看看有没有更新”。
- 如果上一轮报告不存在，Goal 必须说明本轮是 baseline，并定义下轮可对比的字段。

## Good Examples

```md
## Goal

- Question 1: 最近 48h OpenClaw 是否出现新的 P0/P1 regression？
- Question 2: 回归集中点是否从 5.20 转移到 5.22？
- Decision Signal: 若出现安全、数据丢失、启动崩溃类 issue，列入白天跟进清单。
```

```md
## Goal

- Question 1: 最近 48h Code Agent 产品是否出现新版本、新安全边界或新生态项目？
- Question 2: 对比上一轮，OpenCode / Claude Code / Codex / Hermes 哪条线增量最大？
- Decision Signal: 若出现可集成进 Owl 的 memory、sandbox、eval loop 方案，写入改进建议。
```

## Bad Goals

- “扫描 GitHub Trending”
- “总结今天的技术趋势”
- “看看 Agent 架构有什么新东西”
- “调研 Swift 状态管理”

## Handoff

完成 Goal 后：

- 若任务需要读取 RSS、文章、报告、issue/thread 或上一轮产出，先使用 `owl-close-reading`。
- 所有研究类任务继续使用 `owl-deep-research` 做假设、反证、分歧和影响判断。
- 然后使用 `owl-research` 做多源采集、48h 过滤、上一轮对比和证据链收敛。
