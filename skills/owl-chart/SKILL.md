---
name: owl-chart
description: Owl charting skill for data-heavy research reports. Use when a report contains market data, finance data, time series, rankings, sector dashboards, scenario weights, or any numeric comparison that would be clearer as a chart. Supports Obsidian Charts View plugin code blocks, Mermaid fallback, and table fallback.
---

# Owl Chart

Use this skill to make data-heavy Owl reports easier to scan. Charts must clarify a real data relationship, not decorate the report.

## When To Use

Use this standalone skill only when a non-domain report needs complex chart design or an existing chart fails validation:

- Financial market, gold, equity, macro, sector, RSS metric, GitHub trending, dashboard, or benchmark reports.
- Any report with 3+ comparable numeric values, a time series, a scenario split, a ranking, or a driver/attribution weight matrix.

Finance, gold, and megacap primary skills already contain their chart contract and call the checker directly. Do not load this skill in addition to those primary skills unless the checker fails and the chart syntax needs diagnosis.

## Chart Contract

Every chart must have:

- A one-line takeaway before the chart.
- A `chartsview` block by default. Use Mermaid only when ChartsView cannot express the chart cleanly.
- A compact data table or bullet fallback immediately after the chart.
- A source note with source ids, timestamp, units, currency, and timezone when applicable.
- A limitation note if data is incomplete, stale, inferred, or mixed across trading sessions.

Do not chart:

- Unsourced numbers.
- Percentages that do not sum or have unclear denominators.
- Mixed units on one axis unless normalized.
- Pseudo-precise predictions. Forecast charts must label scenario / research hypothesis, not actual.

## Preferred Rendering

Owl reports should prefer [Obsidian Charts View plugin](https://github.com/caronchen/obsidian-chartsview-plugin) syntax:

````md
```chartsview
type: Column
data:
  - sector: "半导体"
    move: 3.2
  - sector: "医药"
    move: 1.1
options:
  xField: "sector"
  yField: "move"
  label:
    position: "middle"
```
````

Use static YAML data for Owl reports. Use DataviewJS only for vault metadata dashboards, not for market research facts.

Charts View is based on Ant Design Plots and its code-block contract is exact:

- `type` is case-sensitive and must be a supported component name such as `Column`, `Bar`, `Line`, `Pie`, or `Radar`.
- `data` is a list of records. Every record must contain the fields referenced by `options`.
- `options` maps fields with `xField/yField`, `angleField/colorField`, and optional `seriesField`.
- Titles and takeaways belong in Markdown outside the block, not as invented top-level chart keys.

Never emit these incompatible shapes:

- `type: line` with `x-axis` and `series`.
- Chart.js-style `labels` and `datasets`.
- Ad-hoc `x`, `y`, `colors`, `indicators`, or `takeaway` top-level keys.
- A block that merely looks plausible but has not passed `owl-chart-check.py`.

Mermaid is allowed as a compatibility fallback. A table fallback is always required.

## Preferred Chart Types

### Time Series

Use for index / stock / gold / macro moves across days or sessions.

```chartsview
type: Line
data:
  - date: "06-24"
    asset: "XAU/USD"
    value: 100
  - date: "06-24"
    asset: "DXY"
    value: 100
  - date: "06-25"
    asset: "XAU/USD"
    value: 101.2
  - date: "06-25"
    asset: "DXY"
    value: 99.7
options:
  xField: "date"
  yField: "value"
  seriesField: "asset"
  smooth: true
```

### Ranking / Comparison

Use for sector returns, company relative performance, issue counts, tool failure counts.

```chartsview
type: Bar
data:
  - sector: "半导体"
    move: 3.2
  - sector: "医药"
    move: 1.1
  - sector: "消费"
    move: -0.8
  - sector: "新能源"
    move: -2.4
options:
  xField: "move"
  yField: "sector"
  label:
    position: "right"
```

### Scenario / Allocation / Issue Mix

Use for scenario weight, status mix, or source quality distribution.

```chartsview
type: Pie
data:
  - scenario: "Base"
    weight: 55
  - scenario: "Bull"
    weight: 25
  - scenario: "Bear"
    weight: 20
options:
  angleField: "weight"
  colorField: "scenario"
  radius: 0.85
```

### Driver Weight

Use for finance attribution and thesis strength. Prefer ChartsView Column/Bar plus table fallback. If chart rendering is uncertain, use a table with inline bars.

```chartsview
type: Column
data:
  - driver: "Rates"
    weight: -4
  - driver: "Safe haven"
    weight: 3
  - driver: "ETF flow"
    weight: 2
options:
  xField: "driver"
  yField: "weight"
  label:
    position: "middle"
```

## Minimum Requirements By Report Type

### General Financial Market Report

Include at least 3 charts:

- Cross-market index/asset moves: A-share, HK, US, macro commodity/rates.
- China sector dashboard: 医药、消费、半导体、新能源 relative move or driver score.
- Scenario or attribution chart: Base/Bull/Bear or top driver weights.

### Gold 3-Day Forecast

Include at least 2 charts:

- Last 5 sessions gold vs rates/dollar or normalized gold cross-market chart.
- Three-day scenario / driver weight chart.

### Megacap Equity Forecast

Include at least 2 charts:

- Four-company relative performance vs benchmark.
- Company/event driver weight or three-session scenario mix.

## Placement

- Put charts near the section they explain, not only in an appendix.
- In comprehensive daily reports, include only the highest-signal 2-4 charts and link source reports for detailed charts.
- In source Research reports, place charts after `Data Pack`, `Driver Dashboard`, or `Company Dashboards`.

## Validation

Before marking `pass`, run:

```bash
python3 skills/owl-chart/scripts/owl-chart-check.py "Obsidian/Work/Research/<report>.md" --min-charts 2
```

Use a higher threshold for finance market reports:

```bash
python3 skills/owl-chart/scripts/owl-chart-check.py "Obsidian/Work/Research/<report>.md" --min-charts 3 --require-table-fallback
```

If chart validation fails but the report is otherwise complete, status must be `needs-review` and the issue must explain why charts could not be produced.

The checker validates renderable schema, not only fence counts. Its `metrics.valid_charts` must meet the threshold; `metrics.charts` alone is not evidence of success.
