---
name: owl-close-reading
description: Owl 研读技能。用于 RSS 精读、文章研读、研究报告复盘和任何“读已有材料再提炼”的任务，要求逐条辨析事实、观点、证据、分歧、增量和行动含义，避免只做标题摘要。
tags: [owl, reading, rss, analysis, synthesis]
---

# Owl Close Reading

用于“已有材料研读”阶段，特别是 RSS 精读、长文、报告、GitHub issue 讨论串、Reddit/HN 热帖和上轮 Research。目标是把材料读透，再决定是否值得进入深度调研。

## When To Use

以下情况必须使用：

- `RSS 技术趋势追踪`
- 从每日 RSS 精读报告、新闻列表或文章集合中提炼趋势
- 读取上一轮 Research / memory 做对比
- 研读 issue、thread、release notes、评论串
- 用户反馈“总结太浅”“只是在复述”

## Reading Workflow

1. 先列出输入材料清单：标题、来源、时间、URL/文件路径。
2. 按材料逐条标注：
   - `Fact`: 可验证事实。
   - `Claim`: 作者观点或社区观点。
   - `Evidence`: 支撑证据。
   - `Novelty`: 与上一轮或常识相比的新意。
   - `Disagreement`: 反对意见、争议或不确定性。
   - `Relevance`: 与 Owl / OpenClaw / 用户目标的关系。
3. 合并重复材料，保留来源更强、时间更新、信息量更大的版本。
4. 从材料中提炼 3-5 个高质量信号，而不是罗列所有标题。
5. 对每个信号给出判断：强信号、弱信号、噪音、待验证。

## RSS-Specific Rules

RSS 任务不得只写“今天有哪些文章”。必须输出：

- 今日最重要的 3-5 个技术信号。
- 每个信号的来源文章或帖子。
- 该信号为什么不是普通新闻。
- 与上一轮相比是新增、升温、降温还是噪音。
- 对 Owl / OpenClaw / 用户项目有什么行动意义。

如果 RSS 源不可用，必须明确写：

- 哪些 RSS 源失败。
- 降级用了什么来源。
- 降级来源不能伪装成 RSS 精读。
- 本轮状态是否应为 `needs-review`。

## Required Output

在 Research 或 memory 中写入：

```md
## Close Reading Notes

| Material | Type | Fact | Claim | Evidence | Novelty | Relevance | Verdict |
|----------|------|------|-------|----------|---------|-----------|---------|
| ... | RSS/article/thread/report | ... | ... | ... | new/known/noise | ... | strong/weak/noise/verify |
```

然后写：

```md
## Reading Synthesis

- Strong Signals:
- Weak Signals:
- Noise Filtered:
- Open Questions:
- Follow-up:
```

## Anti-Patterns

不得：

- 只按标题逐条摘要。
- 把新闻稿原话改写成结论。
- 不区分事实和观点。
- 没有上一轮对比。
- 不说明为什么重要。
- 把 RSS 源失败后的搜索结果写成“RSS 精读”。

完成研读后，若需要外部补证，继续使用 `owl-deep-research`。
