---
name: owl-gold-research
description: Owl 黄金走势持续跟踪技能。用于分析国际与中国黄金行情、驱动因素和未来三天可回测预测，并同步写入金融研究数据库。
---

# Owl Gold Research

目标是持续形成可回测的黄金研究判断，不是新闻汇总、点位喊单或投资建议。

## Standalone Contract

本 skill 是黄金任务的唯一主技能，自包含目标、历史查询、数据采集、逻辑链、图表、预测、报告和自检。不要额外加载通用研究链。

## Safety

- 仅作研究和复盘，不构成投资建议。
- 禁止买卖点、仓位、杠杆、止盈止损、目标收益或确定性承诺。
- 预测必须是可证伪的研究情景，不能写“必涨”“必跌”。
- 结构化行情或关键宏观数据缺失时，最终状态最多为 `needs-review`。

## Scope

每轮覆盖最近 5 个交易日和当前可得盘中数据，并给出未来 3 个自然日预测：

- 每个预测日期单独成行。
- 遇周末或休市，标记 `无常规交易 / 关注下次开盘跳空风险`，不得伪造收盘价。
- 同时说明下一交易时段，以免自然日与交易日混淆。
- 所有价格必须带抓取时间、时区、货币和单位。

## Historical Baseline

开始前必须查询 Finance DB：

```bash
python3 scripts/owl-finance-db.py query --table reports --q "黄金" --limit 3
python3 scripts/owl-finance-db.py query --table market_moves --q "XAU" --limit 15
python3 scripts/owl-finance-db.py query --table findings --q "黄金" --limit 15
python3 scripts/owl-finance-db.py query --table scenarios --q "黄金" --limit 12
python3 scripts/owl-finance-db.py query --table watchlist --q "黄金" --limit 12
python3 scripts/owl-finance-db.py query --table alerts --q "gold" --limit 20
```

若没有历史记录，写明 `Gold forecast baseline: initial run`。有历史记录时，必须先回测上一轮三日预测。

## Data Pack

### Gold Prices

至少获取：

- 现货黄金 `XAU/USD`。
- COMEX Gold 主力或近月合约，例如 `GC=F`，注明合约/连续合约口径。
- 黄金 ETF，例如 GLD；可得时记录持仓或资金流。
- 中国金价：上海黄金交易所 Au99.99、上海期货交易所黄金主力或人民币计价黄金至少一项。
- USD/CNY，用于解释境内外金价差异。

### Core Drivers

至少覆盖以下五类；缺失必须说明：

1. **Rates:** 美国 2Y/10Y 国债收益率、10Y 实际利率或可替代指标、Fed 预期。
2. **Dollar:** DXY 或美元替代指数、USD/CNY。
3. **Positioning/Flows:** GLD/主要 ETF、CFTC/COMEX 持仓或可得的成交与持仓代理。
4. **Safe Haven:** 地缘政治、金融稳定、VIX、原油等风险信号。
5. **Physical/Official Demand:** 央行购金、World Gold Council、SGE 溢价、实物需求；低频数据必须标注发布日期，不能当作当日变化。

数据优先级：Structured/Official > Primary > Reputable Secondary > Sentiment。社区情绪不能单独支撑高置信度。

## Logic Chain

每个核心判断必须写完整逻辑链：

```text
Fact/Data -> Driver change -> Transmission mechanism -> Gold reaction -> Counter evidence -> Falsifier
```

至少 4 条逻辑链，并为每条标注：

- Evidence quality。
- Directional weight：`+2 / +1 / 0 / -1 / -2`，只表示解释方向，不代表交易评分。
- Confidence：high / medium / low。
- Alternative explanation。

禁止仅写“美元跌所以黄金涨”；必须说明实际利率、避险、资金流是否确认或冲突。

## Chart Requirements

黄金报告必须直接生成至少 2 个 ChartsView 图表：

1. 最近 5 个交易时段的 XAU/USD、COMEX 或中国金价与 DXY/利率的标准化走势或对比。
2. 三日 Base/Bull/Bear 情景占比，或利率、美元、资金流、避险、实物需求五类驱动权重。

每个图表必须有 takeaway、ChartsView chart、最多 8 行的数据表 fallback、来源编号、时间戳、单位和缺口说明；Mermaid 只作兼容兜底。正文普通表格原则上不超过 5 个，其余明细写入 Finance DB 或附录。ChartsView 必须使用官方 `type + data + options` 静态 schema，禁止 `x-axis/series`、`labels/datasets` 等伪格式。图表 fence 必须是 ```` ```chartsview ````，普通 ```` ```yaml ```` 不算图表。完成后运行：

```bash
python3 skills/owl-chart/scripts/owl-chart-check.py "Obsidian/Work/Research/gold-market-3day-forecast-YYYY-MM-DD.md" --min-charts 2 --max-tables 5 --require-table-fallback
```

图表校验失败时不得 `pass`。

## Financial Alert Radar

每轮必须检查五类预警并运行 `python3 scripts/owl-finance-alert-check.py <report>`：

- `capital_flow`: 黄金 ETF 大额净流、COMEX/CFTC 持仓、成交/未平仓量异常；写清绝对量或变化阈值。
- `fiscal_policy`: Fed/利率路径、财政赤字/发债、央行与监管变化对实际利率和美元的传导。
- `earnings_window`: 未来 7 天主要黄金矿企、ETF 或强相关资产财报/披露；无事件也记录核验范围。
- `black_swan`: 地缘升级、主权/银行/流动性风险、交易所异常、实物市场断层。
- `technical_extreme`: RSI14、Stochastic、布林偏离或 20/60 日分位，必须给值、窗口和阈值。

固定表头：`Category | Status | Severity | Signal / Threshold | Evidence As Of | Potential Impact | Invalidation / Next Check`。状态只允许 `active/watch/clear`；`clear` 也必须有来源、截至时间和状态改变阈值。预警只用于研究优先级，不是交易建议。

任一 `active + high/critical` 预警必须额外调用 task-service `issue --type finance-alert --severity needs-review`，写清 threshold、source 和 next_check，供晨报展示。

## Previous Forecast Review

```md
## Previous 3-Day Forecast Review

| Forecast Date | Prior Call | Actual Move | Result | Error Source | Model Adjustment |
|---------------|------------|-------------|--------|--------------|------------------|
```

`Result` 只允许：`hit / partial / miss / no-session / pending`。不得删除失败预测；连续偏差必须调整逻辑权重。

## Three-Day Forecast

必须先给 Base / Bull / Bear 三情景，再拆成未来三天：

```md
## Three-Day Forecast

| Date | Session | Base Direction | Expected Range | Confidence | Logic Chain | Bull Trigger | Bear Trigger | Invalidation | Validation Data |
|------|---------|----------------|----------------|------------|-------------|--------------|--------------|--------------|-----------------|
```

要求：

- `Base Direction` 只允许 `up / down / range / no-session`。
- `Expected Range` 优先使用波动率、ATR、近 5 日真实波幅或可解释统计区间；无法计算时写 `n/a`，不得凭空给点位。
- 每天至少引用 2 条逻辑链，说明哪些变量可能改变路径。
- `Invalidation` 必须是可观察数据或事件。
- 第三天预测置信度通常不应高于第一天；若更高必须解释。
- 报告必须给出一个总判断：未来三天更偏趋势、震荡还是事件驱动，并说明最大不确定性。

## Required Report

文件：`Obsidian/Work/Research/gold-market-3day-forecast-YYYY-MM-DD.md`

结构：

1. Executive View
2. Previous 3-Day Forecast Review
3. Timestamped Data Pack
4. Driver Dashboard
5. Charts And Driver Dashboard
6. Logic Chains With Counter Evidence
7. International / China Gold Linkage
8. Base / Bull / Bear Scenarios
9. Three-Day Forecast
10. Risks And Data Gaps
11. Financial Alert Radar
12. Finance DB Update
13. Acceptance Self-Check
14. 来源与关联

正文必须形成“证据链 → 反证 → 意义 → 判断 → 预测”闭环。跨笔记双链只放文末。

## Finance DB

使用一次性 JSON bundle + 单次事务导入：

```bash
python3 scripts/owl-finance-db.py import-json --file /tmp/owl-gold-YYYY-MM-DD.json --validate
```

最小写入：

- `report`: 标题包含“黄金三日预测”。
- `market_moves`: XAU/USD、COMEX Gold、中国金价、DXY/美元、实际利率或其缺口记录。
- `news_events`: 影响黄金的宏观/政策/地缘事件或明确数据缺口。
- `findings`: 至少 4 条逻辑链，sector 使用 `gold` 或 `黄金`。
- `thesis_checks`: 上一轮三日预测逐日回测；初次运行写 initial baseline。
- `scenarios`: base / bull / bear 至少 3 条。
- `watchlist`: 三个预测日期的验证变量和失效条件。
- `alerts`: 资金流、财政/政策、财报窗口、黑天鹅、技术极值五类各 1 条；必须有阈值、证据、影响、失效与下一检查。

每条 alert JSON 使用：`category, scope, status, severity, signal, threshold, observed_value, evidence, source_url, potential_impact, invalidation, next_check, expires_at`。状态只允许 `active/watch/clear`，严重度只允许 `critical/high/medium/low/none`。技术极值必须可复算，超买/超卖不能直接等同于涨跌预测。

注意：`validate --date` 可能同时看到其他金融任务的当日记录，因此还必须查询刚写入的报告标题和 run_id，确认黄金记录本身存在，不能借用综合金融任务数据通过验收。

## Runtime

- 0-2 分钟：查历史与定义日期，记录 `preflight`。
- 2-7 分钟：采集行情与五类驱动，记录 `collect`。
- 7-11 分钟：回测、逻辑链和三日预测，记录 `analyze`。
- 第 12 分钟停止新增搜索。
- 第 12-14 分钟直接运行 report、chart、alert、Finance DB 四个本地预检并立即修订；通过后才登记 artifact。
- 第 15 分钟前完成一次 task-service quality-check 和 complete/fail；不得等待重试窗口或留下 active run。
- 至少每 5 分钟调用 task-service `progress`。

## Acceptance

不得 `pass`：

- 三个自然日没有逐日预测，或没有标明交易时段/休市。
- 没有 XAU/USD/COMEX 与至少一个中国金价数据。
- 没有实际利率/利率、美元、资金流、避险、官方/实物需求五类驱动及缺口说明。
- 少于 4 条完整逻辑链，或缺少反证、替代解释、失效条件。
- 有历史预测但未回测，或删除失败预测。
- 预测没有日期、验证数据或失效条件。
- 无统计依据却给精确目标价/区间或伪精确概率。
- 未写入 Finance DB，或无法按报告标题/run_id 查询到黄金记录。
- Financial Alert Radar 缺类、无量化阈值/截至时间/来源，或 alert checker 未通过。
- 输出任何交易建议、仓位、杠杆或收益承诺。
