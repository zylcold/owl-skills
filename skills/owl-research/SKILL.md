---
name: owl-research
description: Owl 通用研究主技能。用于技术、社区、趋势、产品、Agent、时政等周期调研，单独完成目标定义、多源采集、研读、反证、判断、报告和验收；金融、黄金、重点公司、RSS、Hermes 使用各自领域主技能。
---

# Owl Research

本 skill 是普通研究任务的完整执行入口，不依赖 `owl-goal`、`owl-close-reading`、`owl-deep-research`、`owl-acceptance` 或 `owl-report`。目标是产出有证据、可复盘、可验证的判断，而不是搜索摘要。

## Runtime

1. 使用 task-service `start` 返回的 `run_id`。
2. 查询 `source-health --lookback 3`，跳过 circuit=open 的重复访问。
3. 用 `progress` 记录 `preflight / collect / read / analyze / write` 关键节点。
4. 产出写入 `Obsidian/Work/Research/<topic>-YYYY-MM-DD.md` 并调用 `artifact --type research`。
5. 调用 `quality-check --profile research`；失败时只修复返回的 gate，最多一次换策略重试。
6. 通过后 `complete`；数据不足用 `needs-review`，任务失败用 `fail`。

## Goal Contract

搜索前写清：

- `Question`：本轮必须回答的 1-3 个问题。
- `Delta`：相对上一轮要验证的新增、升温、降温或反转。
- `Decision Signal`：什么证据会改变结论或触发行动。
- 无上一轮时标记 `baseline`，定义下轮比较字段。

不得把“扫描动态”“总结趋势”当作 Goal。

## Collection Contract

- 标准链：`autocli -> opencli -> bailian-web-search`。
- 核心结论至少 3 个具体外部 URL、2 个独立域名。
- 优先官方、API、release、issue/PR、作者原文；搜索摘要和转述只能做线索。
- 最新发现默认限制在最近 48 小时；旧材料明确标为 background。
- 每个实际访问来源调用 `source-status` 记录 `ok/degraded/unavailable/failed`。
- 连续两轮无新增即停止搜索，不为凑数量重复 query。

## Reading Contract

对文章、RSS、报告、issue/thread 或上一轮产出，逐项区分：

- `Fact`：可验证事实。
- `Claim`：作者或社区观点。
- `Evidence`：原始证据及 URL。
- `Novelty`：相对上一轮的新意。
- `Disagreement`：反对意见或不确定性。
- `Relevance`：与任务目标的关系。

最终只保留 3-5 个强信号；标题列表和逐条改写不合格。

## Analysis Contract

先提出 1-3 个假设，再建立最小 Evidence Matrix：

| Claim | Supporting evidence | Counter evidence | Mechanism | Confidence |
|-------|---------------------|------------------|-----------|------------|

每个核心判断必须回答：

- 发生了什么，为什么现在发生。
- 证据如何支持，什么反证会削弱它。
- 影响谁、影响多久、与上一轮相比是否改变。
- 置信度为何是 high / medium / low。
- 下一轮用什么可观察信号验证或证伪。

事实、来源观点和 Owl 推断必须明确分开。

## Report Contract

报告采用以下紧凑结构：

1. `摘要`：3-5 条结论，先写变化与意义。
2. `Goal And Freshness`：问题、窗口、baseline。
3. `Delta From Previous Run`。
4. `Core Findings`：证据、机制、反证、判断、预测合并呈现。
5. `Risks And Data Gaps`。
6. `Predictions And Watchlist`：时间范围、验证信号、失效条件。
7. `来源与关联`：外部 URL 和 Obsidian 双链。

不要复制 Research 正文到 memory；任务级时间轴和 outputs 由 task-service 生成。

## Completion Gate

不得请求 `pass`：

- Goal 未回答或没有上一轮对比/baseline。
- 没有反证、机制、置信度或可验证预测。
- 外部证据不足，或关键结论只有低质量转述。
- 来源日期晚于报告日期，或冲突指标未解释口径。
- 报告仍是标题/新闻列表。
- task-service `quality-check` 返回 `ok=false`。

失败时不要加载另一整套 skill。先按 quality-check 的具体 failures 定点修订；仍失败则记录 issue 并以 `needs-review` 收口。
