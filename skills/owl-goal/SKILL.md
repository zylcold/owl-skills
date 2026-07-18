---
name: owl-goal
description: Owl Goal 专项技能。仅在任务目标模糊、需要重构问题或用户明确要求规划研究目标时使用；常规任务由领域主技能直接完成 Goal contract。
---

# Owl Goal

用于单独重构模糊研究目标。常规周期研究不需要加载本 skill。

## When To Use

以下情况使用本 skill：

- OpenClaw 生态监控
- Code Agent 产品全景追踪
- RSS 技术趋势追踪
- Swift 状态管理生态追踪
- GitHub Trending 监控
- Agent 架构深度调研
- 用户需求只有“扫描/看看/总结”，无法直接验收
- 主技能多次跑偏，需要重新定义决策信号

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

将 Goal 直接交还当前主技能继续执行，不指定或加载下一项 skill。
