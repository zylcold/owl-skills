# 金融市场与中国重点行业调研 - YYYY-MM-DD

> 数据截至: YYYY-MM-DD HH:mm Asia/Shanghai
> 声明: 本报告仅作研究和复盘用途，不构成投资建议；不提供买卖点、仓位建议或收益承诺。

## Executive View

- Verdict:
- What changed vs prior run:
- Prior thesis check:
- Confidence:
- Data quality:

## Thesis Ledger

| Prior Thesis | New Evidence | Status | Why It Changed | Next Check |
|--------------|--------------|--------|----------------|------------|
|  |  | confirmed / weakened / reversed / unchanged / needs-data |  |  |

## Data Pack

### Index / Cross-Market

| Market | Instrument | Move | Volume / Flow | Source Type | Note |
|--------|------------|------|---------------|-------------|------|
| A-share | 上证 / 深证 / 创业板 / 科创50 |  |  | structured |  |
| HK | 恒指 / 恒科 / 重点中概映射 |  |  | structured |  |
| US | S&P 500 / Nasdaq / Dow / SOX or SMH |  |  | structured |  |
| Macro | USD/CNY / oil / gold / rates |  |  | structured/secondary |  |

### Leading / Lagging Themes

| Theme | Move | Evidence | Source Type | Initial Read |
|-------|------|----------|-------------|--------------|

## China Sector Dashboard

| Sector | State | Key Variable | Evidence | Counter Evidence | Confidence | Next Validation |
|--------|-------|--------------|----------|------------------|------------|-----------------|
| 医药 |  | 政策 / 创新药 / CXO / 器械 / 港股 Biotech |  |  |  |  |
| 消费 |  | 社零 / CPI / 白酒 / 食品饮料 / 电商 / 居民预期 |  |  |  |  |
| 半导体 |  | 设备 / 材料 / 晶圆 / 存储 / 封装 / 出口管制 / AI算力 |  |  |  |  |
| 新能源 |  | 光伏 / 锂电 / 储能 / 整车 / 价格链 / 产能出清 |  |  |  |  |

## Sector Deep Dives

### Sector 1

#### Chain Map

- Upstream:
- Midstream:
- Downstream:
- Key price / policy / demand variable:

#### Three-Layer Analysis

- Liquidity / Macro:
- Industry Fundamentals:
- Market Structure:

#### Bull / Base / Bear

| Case | Probability | Evidence | Trigger | Falsifier |
|------|-------------|----------|---------|-----------|
| Bull |  |  |  |  |
| Base |  |  |  |  |
| Bear |  |  |  |  |

### Sector 2

#### Chain Map

- Upstream:
- Midstream:
- Downstream:
- Key price / policy / demand variable:

#### Three-Layer Analysis

- Liquidity / Macro:
- Industry Fundamentals:
- Market Structure:

#### Bull / Base / Bear

| Case | Probability | Evidence | Trigger | Falsifier |
|------|-------------|----------|---------|-----------|
| Bull |  |  |  |  |
| Base |  |  |  |  |
| Bear |  |  |  |  |

## Attribution Matrix With Evidence Weight

| Claim | Weight | Fact/Data | Market Reaction | Mechanism | Counter Evidence | Alternative Explanation | Falsifier | Confidence |
|-------|--------|-----------|-----------------|-----------|------------------|-------------------------|-----------|------------|
|  | 1-5 |  |  |  |  |  |  | high / medium / low |

## A股 / 港股 / 美股联动

| Link | Evidence | Mechanism | Strength | What Would Change It |
|------|----------|-----------|----------|----------------------|
| US -> A |  |  | strong / medium / weak |  |
| A -> HK |  |  | strong / medium / weak |  |
| HK -> A |  |  | strong / medium / weak |  |
| Macro -> China sectors |  |  | strong / medium / weak |  |

## Scenario Forecast

| Scenario | Probability | Trigger | Expected Market Path | Key Risks | Validation |
|----------|-------------|---------|----------------------|-----------|------------|
| Base |  |  |  |  |  |
| Bull |  |  |  |  |  |
| Bear |  |  |  |  |  |

## Research Suggestions

- Next data to verify:
- Sectors worth deeper follow-up:
- Signals to ignore unless confirmed:
- Possible follow-up task:

## Watchlist For Next 24-48h

| Variable | Trigger | Expected Meaning | Related Thesis | Next Action |
|----------|---------|------------------|----------------|-------------|
|  |  |  |  |  |

## Data Quality

| Area | Status | Source Type | Gap | Impact |
|------|--------|-------------|-----|--------|
| Market data | ok / degraded / failed |  |  |  |
| News / policy | ok / degraded / failed |  |  |  |
| Flows / volume | ok / degraded / failed |  |  |  |
| Macro / commodities | ok / degraded / failed |  |  |  |

## Finance DB Update

| Item | Count / Status | Note |
|------|----------------|------|
| report |  | `python3 scripts/owl-finance-db.py add-report ...` or `import-json` |
| market_moves |  | required > 0 |
| news_events |  | required > 0; if unavailable, record data-gap event |
| findings |  | required >= 5 |
| thesis_checks |  | required >= 1 |
| scenarios |  | required >= 3 |
| watchlist |  | required >= 1 |
| validation_check |  | `python3 scripts/owl-finance-db.py validate --date YYYY-MM-DD` |

## Acceptance Self-Check

- Structured data present:
- Four China sectors covered:
- Two sector deep dives:
- Thesis Ledger completed:
- 5+ weighted attributions:
- Scenario forecast with probabilities:
- Research suggestions are non-trading actions:
- Finance DB updated and summary checked:
- Final status: pass / needs-review / fail
- value_score:
