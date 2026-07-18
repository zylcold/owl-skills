---
name: owl-report
description: Owl 独立报告技能。用于晨报、运行审计、跨任务汇总或用户明确要求重排报告时；常规研究报告由各主技能直接生成，任务记录由 task-service 写入。
---

# Owl Report

用于 Owl 任务的报告与记录阶段。目标是让用户早上能快速判断：昨晚做了什么、为什么重要、证据是什么、哪里失败、下一步怎么处理。

## When To Use

仅用于独立晨报、运行审计、跨任务综合或既有报告重排。常规任务不加载本 skill；Research 由主技能生成，memory / outputs / issues 由 task-service 写入。

## Report Principles

- 先结论，后证据。
- 先增量，后背景。
- 先问题，后流水账。
- 报告必须能被白天 5 分钟扫完。
- 不创建独立 Markdown 任务状态。
- 不让晨报脚本替 Owl 整理混乱日志；Owl 执行时就要写好结构化时间轴。
- 正文以分析为主，不为展示双链而插入双链；跨笔记 `[[wikilink]]` 只允许出现在文末 `来源与关联`。
- 正文引用证据使用稳定编号 `[S1]`、`[S2]`；外部网页链接和内部 Research 双链统一在文末解析。
- 报告必须形成“证据链 → 反证 → 意义 → 判断 → 预测”的闭环，不能止于资料摘要或证据罗列。

## Obsidian Note Contract

所有 Research、调研日报和运行审计必须使用 Obsidian Flavored Markdown，并包含：

```md
---
title: "<标题>"
date: YYYY-MM-DD
type: research | owl-research-daily | owl-night-audit
status: pass | attention | needs-review | fail
tags:
  - owl/report
aliases:
  - "<可搜索别名>"
---

# <标题>

> [!abstract] 摘要
> 3-6 行说明总判断、关键变化、最大风险、核心预测和下一步。

^executive-summary

## 导航

- [[#核心判断|核心判断]] · [[#预测与验证|预测与验证]] · [[#来源与关联|来源与关联]]
```

双链规则：

- 跨笔记双链只放在文末 `## 来源与关联`；frontmatter、摘要、判断正文、表格和行动清单中不得穿插源报告双链。
- 同一篇文章内的 `[[#标题|导航]]` 可以保留，它不参与跨笔记 backlinks。
- Vault 根目录是 `Obsidian/`；`Obsidian/Work/Research/foo.md` 写成 `[[Work/Research/foo|显示名]]`。
- 晨报、日报、outputs、issues、上一期和源 Research 均在文末集中链接，使 backlinks 可追溯但不干扰阅读。
- 表格中的 wikilink alias 分隔符必须转义：`[[Work/Research/foo\|显示名]]`。
- 禁止把内部 Markdown 写成反引号路径，如 `` `Obsidian/Work/Research/foo.md` ``；这不会形成双链。
- 报告末尾必须有 `## 来源与关联`，列出晨报、日报、上一期和全部源报告 wikilink。

## Analysis Contract

每条核心判断必须完整包含：

```md
### 判断 N：<可证伪的判断句>

- **证据链：** [S1] 事实 A → [S2] 事实 B → 推导关系；至少 2 个独立来源。
- **反证：** 最强反向证据，以及它会如何削弱判断。
- **意义：** 对用户、Owl、产品、行业或风险管理的具体影响。
- **判断：** 明确说明更可能发生什么、不太可能发生什么，禁止只写“值得关注”。
- **置信度：** 高 / 中 / 低，并解释限制置信度的变量。
```

预测必须单独成节，不能隐藏在“趋势”“建议”或“下一步”里：

```md
## 预测与验证

| 时间范围 | 预测 | 置信度 | 驱动因素 | 验证信号 | 失效条件 |
|----------|------|--------|----------|----------|----------|
| 7 天 | <可观察结果> | 中 | <因果变量> | <下次报告可检查的数据> | <什么发生即判错> |
```

要求：

- 每份综合日报至少 3 条预测，覆盖短期（24-72 小时）和中期（1-4 周）。
- 每条预测必须指定时间范围、验证信号和失效条件；禁止“未来可能增长”这类不可验收句子。
- 置信度使用高 / 中 / 低，不伪造精确概率；只有存在历史基准或可计算模型时才允许百分比。
- 下一期同主题报告必须回看上一期预测，标记 `命中 / 部分命中 / 未命中 / 尚未到期`，并解释偏差。
- 事实、分析判断和预测必须显式区分，预测不得伪装成已确认事实。

## Research Report

Research 文件建议结构：

```md
---
title: "<task> — YYYY-MM-DD"
date: YYYY-MM-DD
type: research
status: pass
tags: [owl/research]
---

# <task> — YYYY-MM-DD

> [!abstract] Executive Summary
> <3-6 条最重要判断、风险、预测和行动>

^executive-summary

## 导航

## Executive Summary

- <最重要结论 1>
- <最重要结论 2>
- <需要白天跟进的事项>

## Goal

## 核心判断

### 判断 1：<可证伪的判断句>
- 证据链：[S1] → [S2] → <推导>
- 反证：
- 意义：
- 判断：
- 置信度：高 / 中 / 低

## 预测与验证

| 时间范围 | 预测 | 置信度 | 驱动因素 | 验证信号 | 失效条件 |
|----------|------|--------|----------|----------|----------|

## Delta From Previous Run

## Risks And Gaps

## Next Questions

## Sources

- [S1] <来源、发布日期、抓取时间、关键事实、外部 URL>
- [S2] <来源、发布日期、抓取时间、关键事实、外部 URL>

## 来源与关联

- [[Work/Owl/reports/report_YYYY-MM-DD|Owl 夜间报告]]
- [[Work/Reports/调研日报-YYYY-MM-DD|调研日报]]
- [[Work/Research/<previous-report>|上一期报告]]
```

要求：

- `Executive Summary` 不超过 6 条。
- 每个核心判断必须满足 Analysis Contract，不得缺少反证、意义或明确判断。
- 综合日报至少 3 条可验证预测；单主题 Research 至少 1 条，确实无法预测时必须解释原因。
- `Delta From Previous Run` 必须说明新增、降温、升级或不变。
- `Risks And Gaps` 必须列出工具失败、数据源不足或时间不确定。
- `Sources` 写具体来源，不写泛泛的“网络搜索”。
- 每份 Research 至少保留 3 个具体外部 URL、2 个独立域名；日报的 `[Sx]` 定义同时包含外部证据 URL 和对应 Research wikilink。
- 外部 URL 必须指向实际读取的页面/API/issue/release/post，不允许只写网站首页或搜索结果页。
- 来源日期晚于报告日期、关键指标口径冲突未解释、旧材料冒充最新信号时不得通过质量门。
- 摘要必须能在不展开正文时说明“结论、为什么重要、风险、下一步”，不能只是目录复述。
- `Delta From Previous Run` 正文使用“上一期”和来源编号引用；上一期报告的双链只放在文末。

## Memory Record

`memory/YYYY-MM-DD.md` 必须追加本轮结构化记录：

```md
### 任务执行记录 | <task>

| 字段 | 值 |
|------|-----|
| 任务名 | ... |
| Slug | ... |
| 开始时间 | ... |
| 结束时间 | ... |
| 状态 | pass / needs-review / fail / skipped |
| Research | ... |

## Goal

## Human Timeline

## Tools And Sources

## Result

## AC Check

## Quality Gate

## Delivery Completeness Check
```

要求：

- `Human Timeline` 必须是表格。
- 每条时间轴至少包含：时间、阶段、动作、工具、网站/API/文件、结果。
- 工具失败和降级必须出现在时间轴里。
- `Result` 只放关键结论，不复制整篇 Research。

## Outputs Index

必须向 `Obsidian/Work/Owl/reports/outputs-YYYY-MM-DD.md` 追加一行：

```md
| 开始 | 结束 | 任务 | 状态 | 工具 | 网站/API/文件 | Research | Issues |
```

要求：

- 状态必须和 `Quality Gate Final` 一致。
- `Research` 必须是可追踪路径；没有独立文件则写 `n/a` 并说明原因。
- `Issues` 没有问题写 `n/a`，不要留空。

## Issues

以下情况必须写入 `issues-YYYY-MM-DD.md`：

- `Quality Gate Final != pass`
- 工具链失败导致覆盖不足
- 需要 10 分钟重试或 `needs-retry`
- `empty-ok`、timeout、runner error
- Research / memory / outputs / task-service state 任一写入失败
- 数据源时间不确定但影响结论

Issue 条目格式：

```md
## HH:MM | <task>

- Type:
- Status:
- Symptom:
- Impact:
- Action:
- Follow-up:
- Memory:
```

## Reporting Flow

Owl 汇报阶段只有一个研究主报告：

- `Obsidian/Work/Reports/调研日报-YYYY-MM-DD.md` 是唯一的综合研究日报，负责核心判断、反证、意义、预测与验证、行动建议。
- `Obsidian/Work/Owl/reports/report_YYYY-MM-DD.md` 是运行审计，负责 task-service 槽位、时间轴、异常、stale、starved、outputs/issues 索引。
- 运行审计不得重写调研日报中的研究判断，不得生成领域预测，不得为了通过质量门复制源 Research。
- 若调研日报缺失，运行审计只能标注 `主报告缺失` 并指向 07:20 调研日报 job 排障，不能降级生成一份“简版调研日报”。
- 对外阅读优先级：先看调研日报；只有排查执行健康、投递失败、空窗、stale 或 starved 时才看运行审计。

08:00 `owl-morning-report` cron 应只运行确定性脚本：

```bash
bash ~/.openclaw/agents/owl/workspace/scripts/owl-morning-report.sh
```

该脚本只消费 task-service summary / night-audit / outputs / issues，并生成运行审计。它不需要运行 `owl-report-quality-gate.py`，因为质量门面向研究内容，不适用于运行审计。

## Morning Report Material

任务结束时，确保晨报可直接引用：

- 一行任务级 outputs 时间轴
- memory 中的 `Human Timeline`
- memory 中的 `Tools And Sources`
- `Quality Gate Final`
- issues 中的问题条目

如果这些素材不完整，不得结束本轮。

调研日报不是 task-service 状态页。运行概览、时间轴和异常只能作为数据质量说明或附录；正文主体必须消费源 Research，形成至少 3 条跨主题核心判断和 3 条领域预测。“调度完整”“无 starvation”“下一轮 dispatch”不计入研究判断或领域预测。

调研日报采用压缩结构，避免重复章节：

```md
## 摘要

## 数据质量与覆盖

## 上期预测回看

## 核心判断

### 判断 1：<可证伪判断>
- 证据链：
- 反证：
- 意义：
- 判断：
- 预测：
- 置信度：

## 预测与验证

## 今日关注

## 来源与关联
```

规则：

- 不再单独强制 `分报告详读`、`详细证据矩阵`、`风险与反证`、`行动清单` 四个章节；这些内容必须内嵌到每条核心判断和 `今日关注` 中。
- 每个源 Research 至少被一个核心判断、数据质量说明或来源索引引用；不要逐篇摘抄。
- `今日关注` 只列 3-7 条可执行观察或跟进，不重复预测表。
- 若需要附录，只能放源记录对账和异常明细，不得把正文判断再复制一遍。

发送调研日报前必须运行内容质量门：

```bash
python3 scripts/owl-report-quality-gate.py "<report-path>" --profile daily
```

只有返回 `ok=true` 才能投递。质量门只验证研究内容，不负责生成或重写报告；失败后必须由 Owl 继续阅读源报告并修订。运行审计不跑该质量门。

## Anti-Patterns

禁止：

- 只有大段摘要，没有时间轴。
- 只有工具调用，没有结论。
- 只有结论，没有证据。
- 把 Research 正文复制进 memory。
- 另建 Markdown 执行状态并与 task-service 重复。
- outputs 只有文件路径，没有工具和访问目标。
