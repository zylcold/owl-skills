---
name: owl-hermes-ecosystem
description: Owl Hermes 生态追踪技能。用于独立跟踪 Hermes Agent 的 release、skills/workshop、自学习、memory、MCP/tooling、社区采用和与 OpenClaw/Codex/Claude Code 的差异。
tags: [owl, hermes, agent, ecosystem, research]
---

# Owl Hermes Ecosystem

用于 `hermes-ecosystem-monitor`。目标不是复述 Hermes 新闻，而是判断 Hermes 生态中哪些变化会影响 Owl / OpenClaw 的路线、skill 设计和 agent 调度。

## Scope

每轮只做增量追踪，优先比较上一期报告之后的新变化：

- Hermes Agent release、tag、changelog、roadmap。
- GitHub issue / PR：skills、workshop、profile、smith、pipeline、ability contracts、memory、MCP/tool integration。
- 社区采用：X/Twitter、Reddit、HN、Discord/论坛公开内容、第三方教程或插件。
- 竞品差异：OpenClaw、Codex、Claude Code、opencode 中对应能力的成熟度。

## Workflow

1. 读取上一期 Hermes 或 self-learning 相关 Research，列出 baseline 和未验证预测。
2. 采集最近 7 天增量；若来源不支持时间过滤，先采样再手动剔除旧内容。
3. 把发现分成 `Confirmed / Emerging / Noise`，不要把单条社交贴写成事实。
4. 输出差距矩阵：Hermes 能力、成熟度、OpenClaw/Owl 可借鉴点、迁移成本、风险。
5. 给出 2-4 条可验证预测，至少包含一个 7 天信号和一个 30 天信号。

## Required Sections

Research 正文必须包含：

- `Baseline Review`：上一期判断/预测的命中情况。
- `Hermes Delta`：本轮确认新增、升级、降温或无变化。
- `Capability Matrix`：skills/workshop、self-learning、memory、MCP/tools、workflow/pipeline、evaluation。
- `OpenClaw/Owl Implications`：对 Owl skill、task-service、reporting、memory 的具体影响。
- `Predictions And Watchlist`：时间范围、预测、验证信号、失效条件。

## Quality Rules

- 每条核心判断至少 2 个来源，或明确标记为单源低置信度。
- GitHub issue / PR 必须记录状态：open / merged / closed / stale。
- release/changelog 优先于二手解读；社区观点只作为采用度和情绪信号。
- 不得只写“值得关注”；必须说明是否应复制、等待、忽略或继续观察。
- 若无法访问关键来源，状态最多 `needs-review`，并通过 task-service issue 记录缺口。
