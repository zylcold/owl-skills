---
name: owl-research
description: Owl 夜间深度调研技能。研究类 QUEUE 任务在定义 Goal 后使用，用于执行多源采集、48h 过滤、上一轮对比、证据链和深度判断，避免浅层搜索摘要。
tags: [owl, research, investigation, evidence]
---

# Owl Research

用于研究类任务的执行阶段。目标是产出“有证据的判断”，不是堆搜索结果。

## Preconditions

开始前必须已经完成：

- 读取 canonical `tasks/QUEUE.md`
- 读取 `~/.openclaw/workspace/skills/cli-search/SKILL.md`
- 使用 `owl-goal` 写出本轮 `## Goal`
- 使用 `owl-close-reading` 研读 RSS / 文章 / 报告 / issue-thread / 上一轮产出
- 使用 `owl-deep-research` 写出 Hypotheses / Evidence Matrix / Counter Evidence / Decision
- 读取上一轮相关 Research 或 memory；如果没有上一轮，标记 baseline

## Source Strategy

标准链路：

1. `autocli`
2. `opencli`
3. `bailian-web-search`

要求：

- 至少 2 个独立来源；高价值任务优先 3 个来源。
- 同一搜索引擎的不同 query 不算独立来源。
- GitHub API / issue / repo、X/Twitter、Reddit、HN、官方 release、Bailian 可分别算来源。
- 如果只能单源，必须说明原因，并把任务状态降为 `needs-review`，除非该单源是权威 API 且 Goal 只需要该 API。

## 48h Filter

- 只把最近 48 小时的内容作为“最新发现”。
- 超过 48 小时的内容只能作为背景或历史对比。
- 工具无法按时间过滤时，获取后在分析中主动标注时间不确定性。

## Previous Comparison

必须读取上一轮相关产出，并写出：

- 新增信号
- 消失或降温信号
- 升级或恶化信号
- 判断是否改变

如果没有上一轮：

- 标记 `baseline`
- 明确记录下轮要对比的字段

## Evidence Chain

每个关键结论必须绑定至少一个具体证据：

- issue 编号
- repo 名称
- release / changelog
- 帖子或评论来源
- API / 文件路径
- 搜索工具和 query

不要只写“网上有讨论”“社区关注”“趋势明显”。

## Analysis Standard

每个核心发现至少回答：

- What: 发生了什么
- Why it matters: 为什么重要
- Impact: 影响范围、风险等级或机会
- Relation: 与用户 / Owl / OpenClaw / 任务目标的关系
- Action: 是否需要白天跟进或下一轮验证

浅层摘要一律不合格。每个 Finding 还必须说明：

- Mechanism: 这个变化背后的机制是什么
- Counterpoint: 哪些证据可能削弱该结论
- Confidence: high / medium / low

## Research Report Structure

Research 文件建议结构：

```md
# <task> — YYYY-MM-DD

## Goal

## Sources

## Findings

### Finding 1
- Evidence:
- Why it matters:
- Impact:
- Relation:
- Action:

## Delta From Previous Run

## Risks And Gaps

## Next Questions
```

## Failure Handling

以下情况不得标记为 `pass`：

- 没有 Close Reading Notes（适用于 RSS/文章/报告/讨论串）
- 没有 Hypotheses 或 Evidence Matrix
- 没有反证、分歧或不确定性分析
- 没有上一轮对比
- 没有证据链
- 没有可执行结论
- 全部来源失败却给出确定判断
- 只复述行业通用趋势

完成研究后，必须使用 `owl-acceptance` 做验收。
