# Finance Skill Landscape

整理自 2026-06-07 的公开项目和用户 GitHub stars。用途是给 Owl 金融调研提供方法启发，不是运行依赖。

## Source Links

- `himself65/finance-skills`: https://github.com/himself65/finance-skills
- `anthropics/financial-services`: https://github.com/anthropics/financial-services
- `AI4Finance-Foundation/FinRobot`: https://github.com/AI4Finance-Foundation/FinRobot
- `ValueCell-ai/valuecell`: https://github.com/ValueCell-ai/valuecell
- `financial-deep-research` skill registry entry: https://eliteai.tools/agent-skills/financial-deep-research-4
- `The-AI-Alliance/deep-research-agent-for-finance`: https://github.com/The-AI-Alliance/deep-research-agent-for-finance
- `ginlix-ai/LangAlpha`: https://github.com/ginlix-ai/langalpha
- `virattt/dexter`: https://github.com/virattt/dexter
- `TauricResearch/TradingAgents`: https://github.com/TauricResearch/TradingAgents
- FinRobot paper: https://arxiv.org/html/2411.08804v1
- FinDeepResearch / HisRubric paper: https://arxiv.org/html/2510.13936v1

Do not auto-install external skills into Owl. Use them as patterns only unless the user explicitly approves dependency/tool installation.

## User-Starred Signal

- `himself65/finance-skills`: 用户已 star。仓库说明为 financial analysis and trading skills，包含 `finance-market-analysis`、`finance-social-readers`、`finance-data-providers` 等插件。
- 对 Owl 最有价值的 skill 类型：
  - `company-valuation`: DCF + relative + SOTP triangulation、WACC/terminal growth sensitivity、bull/base/bear scenarios。
  - `earnings-preview` / `earnings-recap`: consensus、beat/miss、price reaction、margin trend。
  - `estimate-analysis`: analyst revisions、growth projections、historical accuracy。
  - `stock-correlation` / `stock-liquidity`: sector peers、co-movement、volume/spread/market impact。
  - `yfinance-data`: prices、financials、options、dividends、earnings。
  - `finance-sentiment` / `opencli-reader`: Reddit/X/news sentiment as secondary evidence.

## Public Project Patterns

- FinSight / FinRobot style: multi-agent financial deep research should separate data collection, concept reasoning, thesis synthesis, and report generation.
- ValueCell style: A-share deep research should include fundamental documents, market analysis, stock selection context, and local data safety.
- Financial deep research skills: use Clarify -> Plan -> Act -> Verify -> Report; split statement analysis, market data, peer comparison, risk, and final synthesis.
- LangAlpha style: specialized financial skills should be dynamically loaded on demand, keeping the default agent context small.
- Dexter style: keep tool calls, retrieved financial data, and agent summaries traceable as separate evidence artifacts.
- Moat analysis agents: useful pattern for company-level work: business model, competitive advantage, industry structure, threats, and evidence-backed thesis.
- Research agent failures in finance: traceability and cross-artifact consistency are critical; staged retrieval and source citation before expanding context reduce hallucinated numbers.
- Anthropic financial-services style: separate workflows for market researcher, earnings reviewer, model builder, DCF/comps, and require human review; useful for keeping Owl's nightly brief separate from company-level valuation work.
- FinRobot style: split reasoning into Data-CoT, Concept-CoT, and Thesis-CoT. For Owl this maps to `Data Pack -> Sector Mechanism -> Thesis Ledger`.
- FinDeepResearch / HisRubric style: evaluate recognition, calculation, abstraction, and interpretation separately; non-English and China-market analysis needs extra precision checks.
- TradingAgents style: use opposing viewpoints. For Owl this should become Bull Case / Bear Case / Base Case instead of a single narrative.

## Owl Adaptation

Owl should not attempt full DCF for every nightly market brief. Use a tiered approach:

1. Daily market brief: indices, sectors, flows, macro, 2+ China sectors, attribution matrix.
2. Sector deep dive: industry chain, policy, price/profit variables, leading companies, catalysts/risks.
3. Company deep dive: only when explicitly triggered; then use valuation / estimates / peer comparison patterns.

Updated Owl tiering:

1. Daily market brief: Data Pack, Thesis Ledger, all four China sectors, 2+ sector deep dives, scenario forecast.
2. Sector deep dive: chain map, policy/price/profit variables, company basket, bull/base/bear cases, falsifiers.
3. Company deep dive: valuation/comps/estimates/earnings only when explicitly triggered; never force full DCF into the daily brief.
4. Risk review: if network/data quality is degraded, produce `needs-review` with a short data gap list, not an overconfident narrative.

## China Focus

Priority sectors:

- 医药: policy and product cycle first.
- 消费: household demand and price/margin first.
- 半导体: supply chain and export/control/capex cycle first.
- 新能源: capacity, price chain, overseas demand, and policy first.

## Quality Heuristic

High-quality finance output must answer:

- What moved?
- Why did it move?
- Which data supports that?
- What contradicts it?
- Which China sector variables changed?
- What should be checked in the next 24-48h?
- What did the previous thesis get right or wrong?
- What are the base / bull / bear scenarios?
- What data would falsify the current view?
- Which follow-up research task should be created if the signal persists?

If any answer is missing, mark `needs-review`.

## Integrated Patterns For Owl

Use these patterns in reports, not external code:

- Data-CoT: collect structured data first and cite the source type before writing explanations.
- Concept-CoT: convert raw moves into industry mechanisms: margin, demand, supply, policy, valuation, liquidity.
- Thesis-CoT: synthesize a clear thesis, then test it against counter evidence and falsifiers.
- Bull/Bear debate: write one concise bull case and bear case for the main sector call.
- Human-review gate: if the report contains data gaps, no primary/structured source, or only sentiment evidence, complete as `needs-review`.
