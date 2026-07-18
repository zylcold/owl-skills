---
name: owl-acceptance
description: Owl 质量门诊断技能。用于 task-service quality-check 失败后定位缺口、决定 pass/needs-review/fail 和设计一次受控修订；常规成功流程无需加载。
---

# Owl Acceptance

用于诊断结构化 quality-check 的失败结果。正常流程直接执行 task-service `quality-check`，无需加载本 skill。

## Required Inputs

验收前必须已经有：

- `## Goal`
- Research 文件或明确 `n/a`
- `Human Timeline`
- `Tools And Sources`
- `Close Reading Notes`（RSS/文章/报告/讨论串任务必须有）
- `Hypotheses`
- `Evidence Matrix`
- `Counter Evidence` 或明确的不确定性分析
- 上一轮对比结果
- 关键发现和证据链

## Quality Gate

在 memory 本轮记录中追加：

```md
## Quality Gate

| Gate | Status | Evidence |
|------|--------|----------|
| Goal answered | pass/fail | ... |
| Sources >= 2 | pass/fail | ... |
| 48h filter | pass/fail | ... |
| Previous comparison | pass/fail | ... |
| Evidence chain | pass/fail | ... |
| Close reading depth | pass/fail/n-a | ... |
| Hypothesis tested | pass/fail | ... |
| Counter evidence considered | pass/fail | ... |
| Actionable output | pass/fail | ... |
| Shallow-summary check | pass/fail | ... |

Final: pass / needs-review / fail
```

## Gate Definitions

- `Goal answered`: 本轮 Goal 的核心问题已被直接回答。
- `Sources >= 2`: 至少两个独立来源，或有明确合理的单源例外说明。
- `External evidence`: 至少 3 个具体外部 URL、2 个独立域名；搜索引擎结果页、平台名和内部 wikilink 不计入。
- `48h filter`: 最新发现符合最近 48h 约束；旧信息只作为背景。
- `Previous comparison`: 已读取上一轮并写出增量、降温、升级或不变。
- `Evidence chain`: 关键结论能追溯到 issue / repo / release / 帖子 / API / 文件。
- `Temporal integrity`: 来源/事件日期不得晚于报告日期；超过任务 freshness window 的材料只能标为背景。
- `Metric consistency`: 同一实体关键指标出现冲突时必须解释口径和采用值，不能任选其一。
- `Close reading depth`: 对 RSS、文章、报告、讨论串逐条区分事实、观点、证据、新意和相关性；非研读任务可标 `n-a`。
- `Hypothesis tested`: 至少一个明确假设被证据支持、削弱或证伪。
- `Counter evidence considered`: 主动寻找并记录反证、分歧或不确定性。
- `Actionable output`: 至少给出一个白天跟进项、下一轮问题、趋势判断或流程改进建议。
- `Shallow-summary check`: 不是单纯搜索摘要或标题罗列。

## Final Status Rules

- `pass`: 所有核心 gate 通过。
- `needs-review`: 只有部分来源失败、证据不足或时间过滤不完美，但仍有可用增量。
- `fail`: Goal 未回答、无有效来源、无证据链、关键文件写入失败。

不得在 `Quality Gate Final != pass` 时把任务状态写成 `pass`。

正文自检结束后还必须调用：

```bash
python3 scripts/owl-task-service.py quality-check --run-id <run-id> --profile research
```

只有结构化返回 `ok=true`，task-service 才接受 `complete --status pass`。

## 10-Minute Retry Policy

如果 `Final != pass` 或任务失败：

1. 立刻写入 `issues-YYYY-MM-DD.md`：
   - failed gate
   - 原因
   - 已尝试来源
   - 重试策略
2. 等待 10 分钟。
3. 只重试一次同一任务。
4. 重试必须换策略：
   - 换关键词
   - 换来源
   - 从社交搜索转 GitHub/API/官方来源
   - 从大范围搜索缩小到缺失 gate
   - 只补上一轮对比或证据链
5. 重试后再次写 `Quality Gate`。

## When Time Is Not Enough

如果当前 cron 剩余时间不足以等待 10 分钟并完成重试：

- 不要硬等到 runner timeout。
- 写入 issues，状态 `needs-retry`。
- 下一次 heartbeat 必须优先处理该 `needs-retry`，只补缺失 gate。

## Delivery Completeness Check

`Quality Gate` 之后仍必须执行交付完整性检查：

- memory written
- research written or n/a
- outputs indexed
- issues recorded or n/a
- task-service state synced

任何缺项都不允许结束本轮。
