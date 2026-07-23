---
name: owl-financial-research
description: Owl 金融市场与中国行业调研技能。用于金融市场调研、A股/美股联动、行业专题、医药/消费/半导体/新能源跟踪、资金面/估值/催化/风险分析。要求结构化行情数据、行业框架、反证和置信度，禁止只收集新闻标题或给投资建议。
---

# Owl Financial Research

用于 Owl 的金融市场任务。目标是产出“可复盘的市场判断”，不是新闻汇总、荐股或交易建议。

## Standalone Contract

本 skill 是金融市场与中国行业任务的唯一主技能，自包含 Goal、历史查询、采集、分析、图表、报告和自检。不要额外加载通用研究链。

开始新金融调研前，直接查询最近 1-3 次同类记录：

```bash
python3 scripts/owl-finance-db.py query --table reports --q "金融市场" --limit 3
python3 scripts/owl-finance-db.py query --table findings --q "半导体" --limit 10
python3 scripts/owl-finance-db.py query --table watchlist --limit 10
python3 scripts/owl-finance-db.py query --table alerts --limit 20
```

报告中的 `Thesis Ledger`、`Watchlist` 和 `Financial Alert Radar` 必须引用这些历史记录；如果库内没有足够历史，写明 `Finance DB history: insufficient`。

## Finance Research Database

每轮金融任务必须同步写入本地金融研究库：

- CLI: `python3 scripts/owl-finance-db.py`
- DB: `state/finance-research/finance.db`
- 目标：把每日行情、相关新闻/事件、发现/归因、thesis 复盘、情景预测、预警和 watchlist 放在同一日期下，方便后续复盘和趋势分析。

最小写入要求：

1. `add-report`: 记录报告路径、结论、置信度、数据质量。
2. `add-market`: 至少写入主要指数、核心跨市场指标、重点行业/个股行情。
3. `add-news`: 写入影响行情判断的新闻、公告、政策或事件；如果没有可用新闻，写入一条数据缺口事件。
4. `add-finding`: 写入至少 5 条归因/发现，和报告中的 Attribution Matrix 对齐。
5. `add-thesis`: 写入 Thesis Ledger。
6. `add-scenario`: 写入 base / bull / bear 情景。
7. `add-watch`: 写入下一轮要验证的观察变量。
8. `alerts`: 固定记录资金流、财政/货币政策、财报窗口、黑天鹅、技术极值五类预警。
9. `validate --date YYYY-MM-DD --report-path <path>`: 按当前报告检查数据库质量门，不能借用同日其他报告的数据。

推荐方式：先生成一个临时 JSON，再一次性导入：

```bash
python3 scripts/owl-finance-db.py import-json --file /tmp/owl-finance-db-YYYY-MM-DD.json
python3 scripts/owl-finance-db.py validate --date YYYY-MM-DD
```

JSON 结构：

```json
{
  "date": "YYYY-MM-DD",
  "run_id": "...",
  "report": {
    "path": "Obsidian/Work/Research/...",
    "title": "...",
    "verdict": "...",
    "confidence": "...",
    "data_quality": "...",
    "summary": "..."
  },
  "market_moves": [],
  "news_events": [],
  "findings": [],
  "thesis_checks": [],
  "scenarios": [],
  "watchlist": [],
  "alerts": []
}
```

`alerts` 每项使用固定字段：

```json
{
  "category": "capital_flow",
  "scope": "A-share / sector / symbol",
  "status": "active | watch | clear",
  "severity": "critical | high | medium | low | none",
  "signal": "observed signal and direction",
  "threshold": "predefined measurable threshold",
  "observed_value": "value, unit, window",
  "evidence": "source id and as-of timestamp",
  "source_url": "https://...",
  "potential_impact": "transmission chain, not a trade call",
  "invalidation": "measurable condition that clears the alert",
  "next_check": "time and data to recheck",
  "expires_at": "ISO timestamp or null"
}
```

不得 `pass` 的数据库情况：

- `validate` 返回 `status=fail` 或 `status=needs-review` 但任务仍标 `pass`。
- `validate` 中 `findings < 5`。
- `validate` 中 `market_moves = 0`。
- 没有 `news_events`，且没有记录“新闻/政策数据缺口”。
- 没有 `scenarios` 或少于 3 条。
- 没有 `watchlist`。
- `alerts` 少于 5 条、缺少任一固定类别，或预警没有阈值、截至时间、证据、影响、失效条件和下一检查时间。
- Research Markdown 与 DB 中的核心结论不一致。

## Safety

- 输出只作研究和教育用途，不构成投资建议。
- 不给买卖点、仓位建议、保证收益或确定性预测。
- 个股结论必须写“研究判断 / 待验证”，不能写成“应该买/卖”。
- 无法拿到结构化行情或一手数据时，状态降为 `needs-review`。

## Core Workflow

## Chart Requirements

金融市场报告必须直接生成至少 3 个 Obsidian ChartsView 图表，并保留紧凑表格 fallback；Mermaid 只作为兼容兜底：

1. **Cross-market moves:** A股 / 港股 / 美股 / 宏观资产或利率的涨跌或标准化走势。
2. **China sector dashboard:** 医药、消费、半导体、新能源的相对表现、驱动分数或风险分数。
3. **Attribution / scenario:** Top drivers 权重，或 Base/Bull/Bear 情景占比。

图表必须放在对应分析章节附近，不要只放到文末。每个图表前写一句 takeaway，图表后写数据表、来源编号、时间戳、单位和数据缺口。ChartsView 只能使用官方静态 schema：大小写正确的 `type: Column|Bar|Line|Pie|Radar`、记录数组 `data`、字段映射 `options`；禁止 `x/y`、`x-axis/series`、`labels/datasets` 等伪格式。

完成报告后必须运行：

```bash
python3 skills/owl-chart/scripts/owl-chart-check.py "Obsidian/Work/Research/<report>.md" --min-charts 3 --max-tables 6 --require-table-fallback
```

图表校验失败时不得 `pass`；如果核心数据不足以画图，状态最多 `needs-review`，并在 issue 中说明缺口。

### Visual-First Layout

- 正文优先用 3-5 个图表表达走势、行业相对强弱、驱动归因和情景概率。
- 每个图表后只保留用于核验的紧凑 fallback 表，最多 8 行；完整明细写入 Finance DB，不在正文重复铺表。
- 全文普通 Markdown 表格原则上不超过 6 个；超过时合并为图表、列表或附录。
- Thesis Ledger、Attribution、Sector Dashboard、Scenario Forecast 不得同时用多张宽表重复同一批数据。
- 图表代码块必须是 ```` ```chartsview ````，不能写成 ```` ```yaml ```` 后自报 ChartsView。
- 自检中的 chart 数量必须来自 `owl-chart-check.py` JSON 输出，不得人工勾选。

## Runtime Budget And Checkpoints

该任务运行在 20 分钟 cron 硬超时内。必须按以下软截止执行，禁止为了补充边缘信息拖到 cron 超时：

- 0-2 分钟：查询 Finance DB 上一轮记录，定义本轮主线，并调用 task-service `progress --phase preflight`。
- 2-8 分钟：完成结构化行情、关键新闻/政策和四行业证据采集；随后调用 `progress --phase collect`。
- 8-12 分钟：完成归因、反证、情景和报告；随后调用 `progress --phase analyze`。
- 最晚第 12 分钟：停止新增搜索，优先完成报告、数据库 bundle、验收和 task-service 收口。
- 第 12-14 分钟：先直接运行 report、chart、alert、Finance DB 四个本地预检并立即修订；全部通过后才登记 artifact。
- 最晚第 15 分钟：必须调用一次 task-service `quality-check`，然后 `complete` 或 `fail`。任何情况下都不得把 active run 留给 cron 超时或 stale watcher 收口。
- 执行期间至少每 5 分钟记录一次 progress；单个外部命令不得无界等待。

若数据不完整，保留现有证据并以 `needs-review` 收口，不要用额外搜索换取形式上的完整。

### 1. Define Scope

每轮先写清楚：

- Market: A股 / 港股 / 美股 / 全球宏观。
- Focus: 指数、行业、个股、主题、风险事件。
- Window: 最近 1-3 个交易日；长期背景必须标注为 background。
- Question: 今天要解释的市场变化是什么。
- Decision signal: 什么证据会改变上一轮判断。
- Prior thesis: 上一轮的核心判断是什么，本轮是确认、反转、降级还是无变化。

输出必须围绕 1-2 条主线假设展开。不要把报告写成“哪些涨、哪些跌”的列表。

### 2. Data First

先采集数据，再解释原因。至少覆盖：

- 指数：上证、深证、创业板、科创50；美股 S&P 500 / Nasdaq / Dow。
- 资金：成交额、北向/南向或可替代资金指标、ETF/行业资金流。
- 行业：领涨/领跌、相对大盘表现、量价变化。
- 宏观：利率、美元、原油、黄金、关键政策/监管/地缘事件。
- 若涉及个股：价格、涨跌幅、成交、估值、业绩或公告。

每个数据点都要标记来源类型：

- Structured: 行情 API、交易所、指数、公告、财报、监管文件。
- Primary: 公司公告、政策文件、交易所披露。
- Secondary: 财经媒体、券商/研究机构文章、新闻聚合。
- Sentiment: 社区、X/Reddit/雪球评论，只能作为情绪辅助。

每个核心行情和事件还必须保留具体外部 URL、来源发布日期、抓取时间、市场时区、盘中/收盘状态和单位。报告至少包含 3 个外部 URL、2 个独立域名，其中至少 1 个 Structured/Primary 来源；媒体首页、搜索结果页和内部 Finance DB 不能替代外部原始证据。

若无法获得 Structured 或 Primary 数据，不得给 `high` 置信度；如果核心结论只依赖行情推断，状态应为 `needs-review`。
同一标的价格、涨跌幅或成交数据出现冲突时，必须同时列出口径、时间戳和采用值；未解释冲突不得通过 quality-check。

### 3. Financial Alert Radar

每轮必须检查并写出五类预警，即使结论是 `clear` 也要给出核验依据：

| Category | 必查信号 | 最低证据 |
|---|---|---|
| `capital_flow` | A/H 成交与净流、ETF/行业资金、融资或可比流动性代理；大额单日/连续流出入 | 结构化流量或成交数据 + 截至时间 |
| `fiscal_policy` | 财政支出、专项债、税费/补贴、央行与监管政策变化 | 政府、央行、监管或可靠一手文件 |
| `earnings_window` | 未来 7 天重点指数权重、行业龙头和关注公司的财报/业绩预告 | 公司 IR/交易所日历；无事件也写检查范围 |
| `black_swan` | 地缘升级、流动性事故、信用/银行风险、交易中断、突发监管 | 至少一个 Primary/可靠媒体证据和交叉验证 |
| `technical_extreme` | RSI14、Stochastic、布林偏离、20/60 日分位等超买超卖代理 | 明确窗口、数值、阈值、计算时点和数据源 |

报告固定使用以下结构，状态只允许 `active / watch / clear`，级别只允许 `critical / high / medium / low / none`：

```md
## Financial Alert Radar

| Category | Status | Severity | Signal / Threshold | Evidence As Of | Potential Impact | Invalidation / Next Check |
|---|---|---|---|---|---|---|
```

规则：

- 预警只表示“需要优先验证”，不等于交易信号。
- 每行必须有可测阈值、来源编号/URL、数据截至时间、影响链、失效条件和下一检查时间。
- `clear` 不能写“无”；必须写检查了什么、截至何时、什么阈值会改变状态。
- 无法核验任一类别时状态最多 `needs-review`，不得用缺失数据得出“无风险”。
- 报告生成后运行 `python3 scripts/owl-finance-alert-check.py <report>`；失败不得 `pass`。
- `critical`: 已确认、可能造成市场功能/流动性或重大估值冲击且需要下一轮立即复核；`high`: 明确阈值突破并有两类证据；`medium`: 单一可靠信号进入观察；`low`: 尚未突破但接近阈值；`none`: 已核验且无触发。
- 资金与技术阈值必须在观察前定义，优先使用历史分位、z-score、RSI/Stoch 等可复算口径；不能看到结果后临时选择阈值。
- 超买/超卖只代表状态极端，不自动推出反转；必须结合成交/资金、事件和基本面写反证。
- 任一 `active + high/critical` 预警必须调用 task-service `issue --type finance-alert --severity needs-review`，note 包含 category、scope、observed/threshold、source 和 next_check；报告完整时仍可 pass，但晨报必须可见该 issue。

### 4. China Sector Lens

中国优先关注四个领域：

| 领域 | 必看变量 | 不合格表现 |
|------|----------|------------|
| 医药 | 集采/医保谈判、创新药审批、CXO订单、院内恢复、港股 Biotech、政策边际 | 只列药企涨跌，不解释政策/产品周期 |
| 消费 | 社零、CPI/PPI、白酒/食品饮料、美妆、旅游免税、电商、居民收入预期 | 只写“消费复苏/疲软” |
| 半导体 | 设备/材料/晶圆/存储/先进封装/国产替代、出口管制、AI算力需求 | 只盯单个龙头，不拆产业链 |
| 新能源 | 光伏/锂电/储能/整车/风电、价格链、产能出清、海外需求、政策补贴 | 只写“新能源反弹/杀跌” |

每轮必须覆盖四个领域：

- 四个领域都要给 `状态 / 变量 / 证据 / 反证 / 下一步验证`。
- 至少 2 个领域做 Deep Dive，包含行业链、盈利驱动、政策/价格变量和 24-48h 验证项。
- 若当天无明显变化，也要说明“无变化”的证据，不能省略。

### 5. Attribution

每个主要结论必须分层：

- Fact: 数据或一手事件。
- Market reaction: 价格/成交/资金如何反应。
- Mechanism: 为什么这个变量影响市场。
- Counterpoint: 有什么证据削弱该解释。
- Confidence: high / medium / low。

每个 Attribution 还必须说明：

- Weight: 该因素对当日行情解释力 1-5 分。
- Evidence quality: structured / primary / secondary / sentiment。
- Alternative explanation: 至少一个替代解释。
- What would falsify it: 哪个数据或走势会推翻该解释。

禁止把媒体标题直接当归因。归因至少需要：

- 一个结构化行情/公告/监管/财报来源；或
- 两个独立媒体/社区来源交叉；或
- 明确标为 low confidence。

### 6. Thesis Ledger

每轮必须维护一个 Thesis Ledger，追踪上一轮判断是否被验证：

```md
## Thesis Ledger

| Prior Thesis | New Evidence | Status | Why It Changed | Next Check |
|--------------|--------------|--------|----------------|------------|
```

Status 只允许：

- `confirmed`: 新数据支持上一轮判断。
- `weakened`: 新数据削弱但未推翻。
- `reversed`: 新数据推翻上一轮判断。
- `unchanged`: 无足够新证据。
- `needs-data`: 数据不足，不能判断。

### 7. Three-Layer Analysis

每个重要行业结论必须经过三层分析：

1. Liquidity / Macro: 成交、资金流、利率、汇率、商品、地缘或政策环境。
2. Industry Fundamentals: 价格链、供需、库存、订单、产能、政策、盈利弹性。
3. Market Structure: 估值、拥挤度、相对强弱、A/H/US 映射、是否只是轮动。

如果只能解释价格反应，不能解释行业基本面，结论最多 `medium` 置信度。

### 8. Industry Research, Not News Collection

行业专题必须输出：

```md
## Sector Dashboard

| 领域 | 当前状态 | 核心变量 | 证据 | 反证 | 置信度 | 下一步验证 |
|------|----------|----------|------|------|--------|------------|

## Chain Map

- 上游:
- 中游:
- 下游:
- 关键价格/政策/需求变量:

## Catalysts And Risks

| 时间窗口 | 催化 | 风险 | 需要验证的数据 |
|----------|------|------|----------------|
```

### 9. Report Output

Research 文件必须包含：

```md
## Executive View
- Verdict:
- What changed:
- Prior thesis check:
- Confidence:
- Not investment advice:

## Thesis Ledger

## Market Data

## China Sector Dashboard

## Attribution Matrix With Evidence Weight

| Claim | Weight | Fact/Data | Mechanism | Counter evidence | Alternative explanation | Falsifier | Confidence |
|-------|--------|-----------|-----------|------------------|-------------------------|-----------|------------|

## Sector Deep Dives

至少 2 个领域，每个包含 Chain Map / Profit Driver / Policy Or Price Variable / Key Companies / Counter Evidence。

## A股 / 美股 / 港股联动

## Financial Alert Radar

## Scenario Forecast

| Scenario | Probability | Trigger | Expected Market Path | Key Risks | Validation |
|----------|-------------|---------|----------------------|-----------|------------|

## Research Suggestions

- Next data to verify:
- Sectors worth deeper follow-up:
- Signals to ignore unless confirmed:
- Possible follow-up task:

## Watchlist For Next 24-48h

每条 Watchlist 必须包含可观察变量、触发条件、预期含义，不能只写“关注某某走势”。

## Data Quality

## Finance DB Update

- DB validation:
- report_id:
- market_moves:
- news_events:
- findings:
- thesis_checks:
- scenarios:
- watchlist:
- alerts:
```

## Acceptance Rules

不得标记 `pass` 的情况：

- 没有结构化行情数据或明确替代数据。
- 没有覆盖中国四大重点领域，或少于 2 个 Sector Deep Dive。
- 没有反证或不确定性。
- 没有区分 Fact / Market reaction / Interpretation。
- 只收集新闻，没有行业变量和机制解释。
- 个股或行业结论没有数据来源。
- 使用社交媒体单源支撑 high confidence。
- 没有 Thesis Ledger 或没有说明上一轮判断是否被确认/反转。
- Attribution 少于 5 条，或没有 Weight / Alternative explanation / Falsifier。
- Watchlist 没有触发条件，无法在下一轮复盘。
- 缺少 Financial Alert Radar，五类预警不全，或任一行缺少可测阈值、截至时间、来源、影响、失效条件和下一检查时间。
- 没有 Scenario Forecast，或预测没有概率、触发条件和验证指标。
- 没有 Research Suggestions，或建议写成买卖/仓位/收益承诺。
- 没有写入 Finance Research Database，或数据库 summary 不满足最小写入要求。
- 任何输出包含买入、卖出、加仓、减仓、仓位比例、目标价或收益承诺。Watchlist 的 `Next Action` 只能写下一步查询、观察、交叉验证或复盘动作。

## Database Bundle Fast Path

禁止逐条调用 `add-market` / `add-news` / `add-finding` 等命令。所有结构化结果先写入一个临时 JSON bundle，再使用单次事务导入并立即验收：

```bash
python3 scripts/owl-finance-db.py import-json \
  --file state/finance-research/finance-bundle-YYYY-MM-DD.json \
  --validate
```

bundle 必须包含 `date`、`run_id`、`report`，以及 `market_moves`、`news_events`、`findings`、`thesis_checks`、`scenarios`、`watchlist`、`alerts` 七个数组。`alerts` 必须覆盖五类固定预警。导入前会检查核心最小数量；校验失败不会清空上一份完整记录。导入后读取返回的 `validation.status`：

- `pass`：登记报告 artifact，再以 `pass` 完成。
- `needs-review`：登记 artifact 和 issue，再以 `needs-review` 完成。
- `fail` 或命令失败：登记 artifact（若报告存在）和 issue，再调用 task-service `fail`；禁止继续长时间补采。

临时 bundle 是数据库导入载体，不登记为 Research artifact；最终 Markdown 报告才是 artifact。

## Forecast And Suggestions Rules

允许输出研究预测和建议，但必须满足：

- 预测必须是情景化：base / bull / bear，或上行 / 中性 / 下行。
- 每个情景必须有概率、触发条件、预期路径、失效条件。
- 建议必须是研究动作，例如“下轮跟踪硅料价格、CXO公告、北向资金”，不能是“买入/卖出/加仓/减仓”。
- 若数据质量为 degraded，预测最多 `medium-low`，并明确写“仅作待验证假设”。
- 不得给个股目标价、仓位比例、确定性收益或交易指令。

## Quality Scoring

完成任务前自评 `value_score`：

- 5: 结构化数据完整，四行业覆盖，2+ 深挖，证据链可复盘，有明确反证和 falsifier。
- 4: 数据完整，四行业覆盖，归因基本充分，但某些催化或资金数据缺失。
- 3: 有行情和行业框架，但新闻/资金/宏观证据不足；应标 `needs-review`。
- 2: 主要是行情摘要或标题汇总；应 `fail` 或 `needs-review`。
- 1: 无有效数据或无法验证；必须 `fail`。

## Template

优先使用 `templates/finance-report-template.md`。如任务时间不足，也必须保留模板中的章节标题和验收字段。

## External Patterns

可参考 `references/finance-skill-landscape.md`。只在需要方法启发时读取，不要把外部 skill 原样复制进报告。
