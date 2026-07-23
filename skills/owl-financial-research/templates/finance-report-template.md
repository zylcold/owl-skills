# 金融市场与中国重点行业调研 - YYYY-MM-DD

> 数据截至: YYYY-MM-DD HH:mm Asia/Shanghai
> 声明: 仅作研究和复盘，不构成投资建议；不提供买卖点、仓位或收益承诺。

## Executive View

- **判断:** 一句话说明市场主线，不复述涨跌列表。
- **相对上一轮:** confirmed / weakened / reversed / unchanged。
- **最强驱动 / 主要反证:** 各 1-2 条。
- **未来 1-3 个交易日:** base 情景、验证信号、失效条件。
- **置信度 / 数据质量:** high / medium / low；ok / degraded。

## 1. Cross-Market Dashboard

**Takeaway:** 先写 A/HK/US 与宏观资产的相对强弱及主要分化。

```chartsview
type: Column
data:
  - market: "上证指数"
    move: 0
  - market: "恒生指数"
    move: 0
  - market: "S&P 500"
    move: 0
  - market: "SOX"
    move: 0
options:
  xField: "market"
  yField: "move"
  label:
    position: "middle"
```

> Source: [S1]-[S4], captured YYYY-MM-DD HH:mm Asia/Shanghai; unit: percent unless noted.

| 市场/资产 | 日期与状态 | 涨跌/变化 | 成交/资金 | 核心来源 |
|---|---|---:|---:|---|
| A股 |  |  |  | [S1] |
| 港股 |  |  |  | [S2] |
| 美股 |  |  |  | [S3] |
| 汇率/利率/商品 |  |  |  | [S4] |

说明：

- 哪些变化是市场 beta，哪些是中国或行业特异信号。
- 交易日、时区、盘中/收盘、币种和数据缺口。

## 2. China Sector Dashboard

**Takeaway:** 写清医药、消费、半导体、新能源谁在升温、谁在反转，以及原因。

```chartsview
type: Bar
data:
  - sector: "医药"
    score: 0
  - sector: "消费"
    score: 0
  - sector: "半导体"
    score: 0
  - sector: "新能源"
    score: 0
options:
  xField: "score"
  yField: "sector"
  label:
    position: "right"
```

> Source: [S5]-[S8], captured YYYY-MM-DD HH:mm Asia/Shanghai; score definition must be stated.

| 行业 | 状态 | 核心变量 | 证据与反证 | 置信度/下次验证 |
|---|---|---|---|---|
| 医药 |  |  | [S] / [S] |  |
| 消费 |  |  | [S] / [S] |  |
| 半导体 |  |  | [S] / [S] |  |
| 新能源 |  |  | [S] / [S] |  |

### Sector Deep Dive A

- **Chain Map:** 上游 → 中游 → 下游 → 价格/需求/政策。
- **Liquidity / Macro:**
- **Industry Fundamentals:**
- **Market Structure:**
- **Bull / Base / Bear:** 概率、触发、失效条件。

### Sector Deep Dive B

- **Chain Map:** 上游 → 中游 → 下游 → 价格/需求/政策。
- **Liquidity / Macro:**
- **Industry Fundamentals:**
- **Market Structure:**
- **Bull / Base / Bear:** 概率、触发、失效条件。

## 3. Thesis Ledger

| 上期判断 | 本期新证据 | 状态 | 改变原因 | 下一验证 |
|---|---|---|---|---|
|  |  | confirmed / weakened / reversed / unchanged / needs-data |  |  |

## 4. Attribution And Scenario

**Takeaway:** 写清哪些因素真正解释了行情，权重代表解释力而不是交易评分。

```chartsview
type: Pie
data:
  - driver: "政策/监管"
    weight: 25
  - driver: "盈利/基本面"
    weight: 25
  - driver: "流动性/资金"
    weight: 25
  - driver: "海外/宏观"
    weight: 25
options:
  angleField: "weight"
  colorField: "driver"
  radius: 0.85
```

> Source: [S9]-[S12], captured YYYY-MM-DD HH:mm Asia/Shanghai; weights are explanatory, not trading scores.

| 驱动 | 权重 | Fact/Data | 传导机制 | 反证/替代解释 | Falsifier |
|---|---:|---|---|---|---|
|  | 1-5 | [S] |  |  |  |

| 情景 | 概率 | 触发条件 | 预期路径 | 风险/验证 |
|---|---:|---|---|---|
| Base |  |  |  |  |
| Bull |  |  |  |  |
| Bear |  |  |  |  |

## 5. Judgment, Forecast And Watchlist

- **判断:** 事实与推断分开写，说明意义和置信度。
- **未来 1-3 个交易日预测:** 方向/区间、逻辑链、失效条件。
- **Research Suggestions:** 只给待验证假设、数据补采和专题研究建议。
- **Watchlist:** 变量、触发阈值、预期含义、关联 thesis。

## 6. Financial Alert Radar

| Category | Status | Severity | Signal / Threshold | Evidence As Of | Potential Impact | Invalidation / Next Check |
|---|---|---|---|---|---|---|
| Capital Flow | active / watch / clear | critical / high / medium / low / none | 可测资金流/成交阈值 | YYYY-MM-DD HH:mm [S] | 资金如何传导到市场/行业 | 失效阈值；下次检查时间 |
| Fiscal Policy |  |  | 财政/货币/监管变化阈值 | YYYY-MM-DD [S] | 政策到盈利/估值链 |  |
| Earnings Window |  |  | 未来 7 天财报/业绩事件 | YYYY-MM-DD [S] | 预期差与行业映射 |  |
| Black Swan |  |  | 地缘/信用/流动性尾部阈值 | YYYY-MM-DD HH:mm [S] | 跨资产与行业冲击 |  |
| Technical Extreme |  |  | RSI14 / Stoch / 布林 / 分位阈值 | YYYY-MM-DD HH:mm [S] | 均值回归或拥挤风险 |  |

> `clear` 也必须写检查依据和状态改变阈值；预警不构成交易信号。

## 7. Data Quality And Finance DB

- Market data: ok / degraded / failed；缺口与影响。
- News / policy: ok / degraded / failed；缺口与影响。
- Flows / volume: ok / degraded / failed；缺口与影响。
- Finance DB: report / market_moves / news_events / findings / thesis_checks / scenarios / watchlist / alerts 数量。
- Validation: `python3 scripts/owl-finance-db.py validate --date YYYY-MM-DD --report-path <report>` 结果。
- Chart gate: `owl-chart-check --min-charts 3 --max-tables 6 --require-table-fallback` 结果。
- Alert gate: `python3 scripts/owl-finance-alert-check.py <report>` 结果。

## 8. Acceptance Self-Check

- [ ] 3+ valid `chartsview` blocks; no chart-like `yaml` fences.
- [ ] Markdown tables <= 6 and each chart has a compact fallback.
- [ ] Four China sectors and two deep dives completed.
- [ ] 5+ weighted attributions with counter evidence.
- [ ] Thesis Ledger and previous forecast review completed.
- [ ] Base/Bull/Bear and falsifiable watchlist completed.
- [ ] Five-category Financial Alert Radar passed; every row has threshold, evidence as-of, impact, invalidation and next check.
- [ ] Finance DB imported and validated.
- [ ] task-service quality-check returned `ok=true`.

## 来源与关联

- [S1] <specific external URL> - source date / captured time / metric
- [S2] <specific external URL> - source date / captured time / metric
- Previous: [[previous-report]]
