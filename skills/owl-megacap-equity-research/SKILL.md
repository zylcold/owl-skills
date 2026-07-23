---
name: owl-megacap-equity-research
description: Owl 重点科技公司股价与资讯跟踪技能。覆盖小米、Apple、NVIDIA、Alphabet，分析行情、公司事件、相对强弱并给出未来三个交易日可回测预测。
---

# Owl Megacap Equity Research

持续跟踪四家公司：

| 公司 | 主要代码 | 市场 | 基准 |
|------|----------|------|------|
| 小米集团 | `1810.HK` | HKEX | 恒生科技 / 恒生指数 |
| Apple | `AAPL` | NASDAQ | Nasdaq 100 / S&P 500 |
| NVIDIA | `NVDA` | NASDAQ | SOX / Nasdaq 100 |
| Alphabet / Google | `GOOGL`，必要时核对 `GOOG` | NASDAQ | Nasdaq 100 / S&P 500 |

只作研究与复盘，不构成投资建议。禁止买卖点、仓位、杠杆、目标收益或确定性承诺。

## Standalone Contract

本 skill 是重点公司任务的唯一主技能，自包含目标、历史查询、行情与事件、逻辑链、图表、预测、报告和自检。不要额外加载通用研究链。

## Historical Baseline

先查询 Finance DB 最近记录：

```bash
python3 scripts/owl-finance-db.py query --table reports --q "重点科技公司" --limit 3
python3 scripts/owl-finance-db.py query --table market_moves --q "1810.HK" --limit 10
python3 scripts/owl-finance-db.py query --table market_moves --q "AAPL" --limit 10
python3 scripts/owl-finance-db.py query --table market_moves --q "NVDA" --limit 10
python3 scripts/owl-finance-db.py query --table market_moves --q "GOOGL" --limit 10
python3 scripts/owl-finance-db.py query --table scenarios --q "科技公司" --limit 12
python3 scripts/owl-finance-db.py query --table alerts --limit 20
```

有历史预测时必须逐公司回测；初次运行写 `Megacap forecast baseline: initial run`。

## Data Requirements

每家公司至少覆盖最近 5 个交易日：

- 收盘/盘中价格、涨跌幅、成交量、近 5 日区间。
- 相对所属基准的超额表现。
- 可得时记录 20/50 日均线、ATR 或近 5 日真实波幅；必须注明计算窗口。
- 数据时间、时区、币种和市场状态。
- 休市时不得伪造行情，标记最后有效交易日。

数据优先级：交易所/公司 IR/公告 > 结构化行情 > 可靠财经媒体 > 社区情绪。

## Company Lenses

### 小米

- 手机份额与 ASP、IoT、互联网服务、毛利率。
- 小米汽车交付、订单、产能、定价与供应链。
- 中国消费、港股流动性、恒生科技风险偏好。
- 公司公告、港交所披露、产品发布和监管事件。

### Apple

- iPhone/设备周期、Services 增长与毛利率。
- 中国市场、供应链、汇率与关税。
- Apple Intelligence / Siri / 开发者生态。
- 回购、监管、App Store 与反垄断事件。

### NVIDIA

- 数据中心需求、AI capex、Blackwell/后续产品供给。
- 毛利率、订单可见度、云厂商资本开支。
- 出口管制、中国收入、竞争与定制芯片。
- SOX、利率、AI 估值拥挤度和供应链风险。

### Alphabet

- Search 广告、YouTube、Google Cloud。
- Gemini/AI 产品采用、推理成本与资本开支。
- AI 对搜索商业模式的替代风险。
- 反垄断、隐私监管和潜在业务结构调整。

## News And Event Analysis

每家公司至少 2 条最近 24-72 小时相关资讯；没有高质量新增时明确写“无重要新增”，不得用旧闻填充。

每条资讯必须区分：

```text
Confirmed fact -> Expected business effect -> Observed market reaction -> Alternative explanation -> Next validation
```

社交媒体只能作为情绪信号，不能单源支撑高置信度。

## Logic Chain

每家公司至少 2 条完整逻辑链：

```text
Fact/Data -> Earnings/Cash-flow or risk mechanism -> Relative valuation/positioning -> Expected price path -> Counter evidence -> Falsifier
```

必须包含：证据质量、方向权重 `+2/+1/0/-1/-2`、替代解释、置信度和可观察失效条件。

## Forecast Review

```md
## Previous Forecast Review

| Company | Forecast Date | Prior Direction | Actual Relative Move | Result | Error Source | Adjustment |
|---------|---------------|-----------------|----------------------|--------|--------------|------------|
```

`Result`: `hit / partial / miss / no-session / pending`。失败预测必须保留并解释。

## Three-Session Forecast

为每家公司给出未来三个有效交易日预测；港股和美股日期分别计算：

```md
| Company | Date | Session | Base Direction | Expected Range | Confidence | Logic Chain | Bull Trigger | Bear Trigger | Invalidation | Validation Data |
|---------|------|---------|----------------|----------------|------------|-------------|--------------|--------------|--------------|-----------------|
```

要求：

- `Base Direction`: `up / down / range / no-session`。
- 区间只能基于 ATR、历史波幅或明确统计；否则写 `n/a`。
- 每行至少引用 2 条逻辑链。
- 必须同时给 Base / Bull / Bear 情景。
- 第三日置信度原则上不高于第一日。
- 预测重点是相对基准路径，不只猜绝对涨跌。

## Cross-Company Synthesis

至少比较：

- AI capex 对 NVDA、GOOGL、AAPL 的不同传导。
- 中国消费/供应链对小米与 Apple 的相对影响。
- 利率、美元和风险偏好对四家公司估值的共同影响。
- 哪些变化是公司特异，哪些只是市场 beta。

## Chart Requirements

重点科技公司报告必须直接生成至少 2 个 ChartsView 图表：

1. 四家公司最近 5 个交易日相对各自基准的表现对比，或标准化价格走势。
2. 公司事件/驱动权重，或未来三交易日 Base/Bull/Bear 情景占比。

每个图表必须有 takeaway、ChartsView chart、最多 8 行的数据表 fallback、来源编号、时间戳、币种/市场状态和缺口说明；Mermaid 只作兼容兜底。正文普通表格原则上不超过 6 个，四家公司明细优先写入 Finance DB。ChartsView 必须使用官方 `type + data + options` 静态 schema，禁止 `labels/datasets`、`x-axis/series` 等 Chart.js/自造格式。图表 fence 必须是 ```` ```chartsview ````，普通 ```` ```yaml ```` 不算图表。完成后运行：

```bash
python3 skills/owl-chart/scripts/owl-chart-check.py "Obsidian/Work/Research/megacap-equities-3day-forecast-YYYY-MM-DD.md" --min-charts 2 --max-tables 6 --require-table-fallback
```

图表校验失败时不得 `pass`。

## Financial Alert Radar

每轮必须检查五类预警并运行 `python3 scripts/owl-finance-alert-check.py <report>`：

- `capital_flow`: 个股/ETF 大额成交、机构持仓或资金流代理、相对基准成交异常。
- `fiscal_policy`: 美国/中国财政、税收、补贴、出口管制、反垄断与监管变化。
- `earnings_window`: 未来 7 天四家公司及关键同业/供应链财报、指引和投资者活动，日期以 IR/交易所为准。
- `black_swan`: 地缘、供应链中断、监管禁令、会计/信用、云服务或交易中断。
- `technical_extreme`: 每家公司至少检查 RSI14、Stochastic、布林偏离或 20/60 日分位，记录最极端者和阈值。

固定表头：`Category | Status | Severity | Signal / Threshold | Evidence As Of | Potential Impact | Invalidation / Next Check`。状态只允许 `active/watch/clear`；每行必须有来源、截至时间、影响链和下次验证。预警不等于买卖信号。

任一 `active + high/critical` 预警必须额外调用 task-service `issue --type finance-alert --severity needs-review`，写清公司/市场、threshold、source 和 next_check，供晨报展示。

## Output

文件：`Obsidian/Work/Research/megacap-equities-3day-forecast-YYYY-MM-DD.md`

结构：Executive View、Previous Forecast Review、Timestamped Market Data、Charts And Company Dashboards、News/Event Matrix、Logic Chains、Cross-Company Synthesis、Base/Bull/Bear、Three-Session Forecast、Financial Alert Radar、Risks/Data Gaps、Finance DB Update、Acceptance Self-Check、来源与关联。

正文形成证据链、反证、意义、判断和预测闭环；双链只放文末。

四家公司每个最新价格必须标明交易日期、市场时区、盘中/收盘状态、币种和具体外部 URL。报告至少包含 3 个外部 URL、2 个独立域名及 1 个结构化行情/公司公告来源；估算价格只能进入 data gap，不得作为已确认收盘价。完成 artifact 登记后必须运行 `task-service quality-check --profile research`。

## Finance DB

使用一次性 bundle：

```bash
python3 scripts/owl-finance-db.py import-json --file /tmp/owl-megacap-YYYY-MM-DD.json --validate
```

最小要求：

- `report` 标题包含“重点科技公司三日预测”。
- `market_moves` 至少包含四只股票和对应基准。
- `news_events` 每家公司至少 1 条新事件或数据缺口记录。
- `findings` 每家公司至少 2 条逻辑链。
- `thesis_checks` 逐公司回测上一轮；首轮写 initial baseline。
- `scenarios` 至少记录总体 base/bull/bear，并在 finding/watchlist 中保留公司级路径。
- `watchlist` 包含四家公司三个交易日的验证变量。
- `alerts` 覆盖资金流、财政/政策、财报窗口、黑天鹅、技术极值五类并关联相关公司/市场。

每条 alert JSON 使用：`category, scope, status, severity, signal, threshold, observed_value, evidence, source_url, potential_impact, invalidation, next_check, expires_at`。状态只允许 `active/watch/clear`，严重度只允许 `critical/high/medium/low/none`。技术极值必须给窗口和可复算数值，不能把超买/超卖直接写成反转结论。
- 导入后按标题、代码和 run_id 回查，不能借用其他金融任务数据通过日期级 validate。

## Runtime

- 0-2 分钟：历史查询、日期与市场状态。
- 2-8 分钟：结构化行情、公司公告和高质量资讯。
- 8-12 分钟：逻辑链、回测、预测和报告。
- 第 12 分钟停止新增搜索；第 12-14 分钟直接运行 report、chart、alert、Finance DB 四个本地预检并立即修订，通过后才登记 artifact；第 15 分钟前一次 task-service quality-check 后 complete/fail 收口。
- 至少每 5 分钟 task-service progress。

## Acceptance

不得 `pass`：

- 任一公司缺少有效行情、基准或数据缺口说明。
- 任一公司少于 2 条逻辑链或缺少反证/失效条件。
- 没有区分港股与美股交易日期、时区和休市状态。
- 没有逐公司未来三个交易日预测。
- 有历史预测但未回测。
- 无统计依据却给精确目标价、区间或伪精确概率。
- 新闻只复述标题，没有业务机制与市场反应。
- 未写入并回查 Finance DB。
- Financial Alert Radar 缺类、缺量化阈值/截至时间/来源，或 alert checker 未通过。
- 包含交易建议、仓位、杠杆或收益承诺。
