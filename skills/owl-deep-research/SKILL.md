---
name: owl-deep-research
description: Owl 深度研究专项技能。仅用于高风险结论、复杂争议或主技能需要额外反证设计时；常规研究由主技能直接执行 hypothesis 和 counter-evidence contract。
---

# Owl Deep Research

用于把“搜索到的信息”变成“有证据的判断”。目标不是覆盖更多网页，而是回答问题、验证假设、识别分歧，并给出下一步行动。

## When To Use

以下情况可单独使用：

- OpenClaw 生态监控
- Code Agent 产品全景追踪
- RSS 技术趋势追踪中需要补证的信号
- iOS 新/热门技术调研
- GitHub Trending 监控
- Agent 架构深度调研
- 金融市场调研
- Reddit 热门讨论观察
- 时政分析
- 任何需要判断“为什么重要”和“接下来做什么”的任务

## Deep Research Workflow

1. Restate Goal：复述本轮要回答的 1-3 个问题。
2. Hypothesis：给出 1-3 个待验证假设。
3. Evidence Plan：为每个假设列出至少 2 类来源。
4. Collect：优先结构化/一手来源，再用社交和搜索补充情绪。
5. Triangulate：同一结论至少用两个独立来源或一个权威来源支撑。
6. Counter-Evidence：主动寻找反例、反对意见或降温信号。
7. Interpret：解释机制，不只描述现象。
8. Decide：给出强/弱/待验证判断和行动建议。

## Evidence Hierarchy

优先级从高到低：

1. 官方公告、release notes、API、财报、监管/政府/交易所文件。
2. GitHub issue/release/commit、HN/Reddit 高质量讨论、作者长文。
3. 可信媒体、行业研究、主流财经/科技媒体。
4. X/Twitter、论坛短帖、搜索聚合结果。

低优先级来源只能辅助，不得单独支撑强结论。

## Required Analysis Blocks

Research 文件必须包含：

```md
## Hypotheses

| Hypothesis | Why plausible | Evidence needed | Result |
|------------|---------------|-----------------|--------|

## Evidence Matrix

| Claim | Supporting evidence | Counter evidence | Confidence |
|-------|---------------------|------------------|------------|

## Interpretation

- Mechanism:
- Why now:
- Who benefits / loses:
- Risk:
- Time horizon:

## Decision

- Verdict:
- Confidence:
- Action:
- Next validation:
```

## Depth Bar

只有满足以下条件，才能视为“深度调研”：

- 结论不是搜索结果的排列组合。
- 至少有一个反证或不确定性讨论。
- 明确区分事实、观点、推断。
- 能解释“为什么现在发生”。
- 能说明对 Owl / OpenClaw / 用户项目的意义。
- 有下一轮可验证字段。

## Domain Notes

- 金融/时政：必须区分事实、市场反应、媒体观点、个人推断；重大结论必须多源确认。
- 金融/市场/行业投研应由对应金融主技能执行；本 skill 不负责领域路由。
- 技术趋势：必须说明项目成熟度、采用门槛、风险和是否值得试用。
- 社区讨论：必须提炼观点分歧，不得只列热门帖。
- Agent/Owl 改进：必须转化为可执行流程、配置或验收标准。

## Failure Rules

以下情况不能标记为 `pass`：

- 没有假设。
- 没有反证或分歧。
- 没有 Evidence Matrix。
- 只总结来源，没有解释机制。
- 没有行动建议或下一轮验证字段。

完成后将分析交还当前主技能，并由 task-service `quality-check` 验收。
