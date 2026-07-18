import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "owl-report-quality-gate.py"
SPEC = importlib.util.spec_from_file_location("owl_report_quality_gate", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


def analysis_report(*, body_link: bool = False) -> str:
    judgments = []
    for index in range(1, 4):
        judgments.append(
            f"""### 判断 {index}：结论 {index}

- **证据链 [S{index}]：** 事实 A 推导事实 B。
- **反证：** 存在相反信号。
- **意义：** 影响后续决策。
- **判断：** 更可能出现可观察结果。
"""
        )
    link = "[[Work/Research/forbidden]]" if body_link else ""
    filler = "有效分析内容。" * 800
    return f"""---
title: test
---
# Test

## 核心判断

{''.join(judgments)}
{link}
{filler}

## 预测与验证

| 时间范围 | 预测 | 置信度 | 验证信号 | 失效条件 |
|---|---|---|---|---|
| 1 天 | A | 中 | A1 | A2 |
| 7 天 | B | 中 | B1 | B2 |
| 4 周 | C | 低 | C1 | C2 |

## 来源与关联

- [S1] [[Work/Research/a]] — https://official.example/a
- [S2] [[Work/Research/b]] — https://community.example/b
- [S3] [[Work/Research/c]] — https://official.example/c
"""


class ReportQualityGateTests(unittest.TestCase):
    def validate(self, text: str):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "report.md"
            path.write_text(text, encoding="utf-8")
            return MODULE.validate(path)

    def test_accepts_substantive_analysis(self):
        result = self.validate(analysis_report())
        self.assertTrue(result["ok"], result["failures"])

    def test_rejects_cross_note_link_in_body(self):
        result = self.validate(analysis_report(body_link=True))
        self.assertFalse(result["ok"])
        self.assertIn("body_cross_links=1 must be 0", result["failures"])

    def test_rejects_undefined_source_id(self):
        report = analysis_report().replace("证据链 [S3]", "证据链 [S99]")
        result = self.validate(report)
        self.assertFalse(result["ok"])
        self.assertIn("undefined_source_ids=S99", result["failures"])

    def test_accepts_explicit_judgment_wording(self):
        report = analysis_report().replace("**反证：**", "**最强反证：**").replace("**判断：**", "**明确判断：**")
        result = self.validate(report)
        self.assertTrue(result["ok"], result["failures"])

    def test_rejects_status_contradiction(self):
        report = analysis_report().replace("# Test", "# Test\n\n夜间任务全部 pass，但存在 fail overdue。")
        result = self.validate(report)
        self.assertFalse(result["ok"])
        self.assertIn("status_contradiction=claims all pass while reporting fail/overdue", result["failures"])

    def test_rejects_expanded_duplicate_sections(self):
        report = analysis_report().replace("## 来源与关联", "## 分主题分析\n\n重复内容。\n\n## 来源与关联")
        result = self.validate(report)
        self.assertFalse(result["ok"])
        self.assertIn("forbidden_sections=分主题分析", result["failures"])

    def test_research_profile_requires_external_sources(self):
        report = "# Research 2026-07-09\n\n## 判断\n\n证据、反证、判断、预测。" + "分析。" * 1500
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "research-2026-07-09.md"
            path.write_text(report, encoding="utf-8")
            result = MODULE.validate(path, "research")
        self.assertFalse(result["ok"])
        self.assertIn("external_urls=0 below minimum 3", result["failures"])

    def test_research_profile_rejects_future_source_date(self):
        report = f"""# Research 2026-07-09

## Goal

最近 48h 的判断、证据、反证、预测和下一轮验证。

## 重大事件时间线

| 日期 | 事件 |
|---|---|
| 2026-07-10 | Future event |

## 来源

- https://official.example/a
- https://community.example/b
- https://official.example/c

{"分析、判断、证据、反证、预测。" * 500}
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "research-2026-07-09.md"
            path.write_text(report, encoding="utf-8")
            result = MODULE.validate(path, "research")
        self.assertFalse(result["ok"])
        self.assertIn("future_source_dates=1 must be 0", result["failures"])


if __name__ == "__main__":
    unittest.main()
