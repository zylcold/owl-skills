---
name: owl-finance-db-query
description: Owl 金融研究库查询技能。用于回答任何金融、市场、A股/港股/美股、行业、个股、宏观联动、行情原因、历史回顾、研究复盘问题。必须优先查询本地 Finance Research Database，再决定是否需要实时数据或新调研。
---

# Owl Finance DB Query

用于把 Owl 已沉淀的金融研究库作为金融问题的第一参考源。

## When To Use

凡是问题涉及以下任一内容，必须先使用本 skill：

- 金融、市场、股票、指数、A股、港股、美股、中概股。
- 黄金、贵金属、XAU/USD、COMEX、黄金 ETF、实际利率和美元驱动。
- 小米 `1810.HK`、Apple `AAPL`、NVIDIA `NVDA`、Alphabet `GOOGL/GOOG` 等重点科技公司。
- 医药、消费、半导体、新能源等中国重点行业。
- “为什么涨/跌”“某天发生了什么”“行情和新闻原因”“后续怎么看”。
- 历史复盘、趋势变化、上一轮判断验证、watchlist 回顾。
- 金融预警回顾：重大资金流、财政/货币政策、财报窗口、黑天鹅和超买超卖信号。
- 用户没有明确要求实时最新数据，但问题可以从已有研究库回答。

## Database

- CLI: `python3 scripts/owl-finance-db.py`
- DB: `state/finance-research/finance.db`
- 主要表：
  - `reports`: 每日金融报告、结论、置信度、数据质量。
  - `market_moves`: 日期、市场、标的、涨跌幅、成交/资金、备注。
  - `news_events`: 新闻、公告、政策、事件和影响说明。
  - `findings`: 发现/归因、证据、反证、替代解释、置信度。
  - `thesis_checks`: 上一轮 thesis 复盘。
  - `scenarios`: base / bull / bear 情景预测。
  - `watchlist`: 下一轮观察变量、触发条件、验证动作。
  - `alerts`: 预警类别、状态、严重度、阈值、证据、影响、失效和下一检查时间。

## Query Workflow

### 1. Classify Question

先判断用户问的是：

- Date review: 某天行情、新闻、原因。
- Instrument lookup: 某个指数/股票/ETF/行业的历史记录。
- Sector review: 医药/消费/半导体/新能源等行业。
- Thesis review: 之前判断是否被验证。
- Forecast review: 情景预测、watchlist、后续建议。
- Data gap: 库里是否缺数据，是否需要新调研。

### 2. Always Start With DB

常用命令：

```bash
python3 scripts/owl-finance-db.py summary --date YYYY-MM-DD
python3 scripts/owl-finance-db.py query --table reports --date YYYY-MM-DD
python3 scripts/owl-finance-db.py query --table market_moves --date YYYY-MM-DD --q "中芯"
python3 scripts/owl-finance-db.py query --table market_moves --q "XAU" --limit 15
python3 scripts/owl-finance-db.py query --table market_moves --q "NVDA" --limit 15
python3 scripts/owl-finance-db.py query --table findings --q "黄金" --limit 15
python3 scripts/owl-finance-db.py query --table reports --q "重点科技公司" --limit 5
python3 scripts/owl-finance-db.py query --table findings --date YYYY-MM-DD --q "半导体"
python3 scripts/owl-finance-db.py query --table news_events --date YYYY-MM-DD --sector "半导体"
python3 scripts/owl-finance-db.py query --table scenarios --date YYYY-MM-DD
python3 scripts/owl-finance-db.py query --table watchlist --date YYYY-MM-DD
python3 scripts/owl-finance-db.py query --table alerts --date YYYY-MM-DD
python3 scripts/owl-finance-db.py query --table alerts --status active --limit 20
python3 scripts/owl-finance-db.py query --table alerts --severity high --limit 20
```

跨日期查询：

```bash
python3 scripts/owl-finance-db.py query --table reports --q "半导体" --limit 20
python3 scripts/owl-finance-db.py query --table findings --q "CXO" --limit 20
python3 scripts/owl-finance-db.py query --table market_moves --q "中芯国际" --limit 20
```

### 3. Answer With Provenance

回答必须说明：

- 使用了 Finance DB。
- 查询日期或范围。
- 命中的表：reports / market_moves / news_events / findings / thesis_checks / scenarios / watchlist / alerts。
- 数据质量：如果库中 news/scenario/watchlist/alerts 缺失，要明确说明。
- 是否需要补充实时数据。

推荐结构：

```md
基于 Finance DB（日期/范围：...）：

1. 行情：
2. 相关新闻/事件：
3. Owl 当时的归因：
4. 反证/不确定性：
5. 情景预测/后续验证：
6. 数据缺口：
```

## Fallback Rules

- 如果 Finance DB 有足够记录，优先基于 DB 回答，不要重新编造。
- 如果 DB 没有记录，先说“库内无记录”，再决定是否查 Research Markdown 或启动新调研。
- 如果用户问“最新/今天/现在”，Finance DB 只能作为历史参考；必须补充实时数据源或说明未联网验证。
- 如果 DB 和最新外部数据冲突，明确区分“历史库记录”和“最新数据”。
- 如果 DB 中 `news_events=0` 或 `data_quality=degraded`，不能把归因写成确定结论。

## Safety

- 不输出买卖建议、仓位、目标价或收益承诺。
- 建议只能是研究动作、观察变量、数据验证和后续调研方向。
- 金融结论必须保留置信度和反证。

## Quality Gate

回答前自检：

- 是否查询了 Finance DB？
- 是否说明查询日期/范围？
- 是否列出行情、新闻/事件、归因、反证或数据缺口？
- 是否区分历史记录和实时判断？
- 是否避免投资建议？

若任一项缺失，先补查或降低结论置信度。
