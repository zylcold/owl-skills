import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "owl-finance-alert-check.py"


def load_checker():
    spec = importlib.util.spec_from_file_location("owl_finance_alert_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FinanceAlertCheckTests(unittest.TestCase):
    def setUp(self):
        self.checker = load_checker()
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def validate(self, body):
        path = Path(self.temp.name) / "report.md"
        path.write_text(body, encoding="utf-8")
        return self.checker.validate(path)

    def valid_report(self):
        return """# Finance

## Financial Alert Radar

| Category | Status | Severity | Signal / Threshold | Evidence As Of | Potential Impact | Invalidation / Next Check |
|---|---|---|---|---|---|---|
| Capital Flow | watch | high | ETF net outflow > 5bn | 2026-07-23 15:00 [S1] Source | Liquidity may amplify index weakness | Clear if flow returns above 0; check 2026-07-24 |
| Fiscal Policy | clear | none | Trigger on budget change > 5% | 2026-07-23 [S2] Source | No new fiscal impulse is confirmed | Recheck official release on 2026-07-24 |
| Earnings Window | active | high | Earnings within < 7 days | 2026-07-23 [S3] Source | Guidance can reset forward estimates | Recheck after release at 20:00 |
| Black Swan | watch | medium | Escalate if oil > 100 | 2026-07-23 14:00 [S4] Source | Tail risk can raise volatility | Clear if oil < 90; check 2026-07-24 |
| Technical Extreme | active | medium | RSI14 < 30 oversold | 2026-07-23 15:00 [S5] Source RSI14=27 | Mean reversion risk is elevated | Invalid if RSI14 > 40; check next close |
"""

    def test_complete_alert_radar_passes(self):
        result = self.validate(self.valid_report())
        self.assertTrue(result["ok"], result["failures"])
        self.assertEqual(result["metrics"]["alert_rows"], 5)
        self.assertEqual(result["metrics"]["active_or_watch"], 4)

    def test_missing_category_and_unmeasurable_signal_fail(self):
        report = self.valid_report().replace(
            "| Technical Extreme | active | medium | RSI14 < 30 oversold | 2026-07-23 15:00 [S5] Source RSI14=27 | Mean reversion risk is elevated | Invalid if RSI14 > 40; check next close |\n",
            "",
        ).replace("ETF net outflow > 5bn", "flows look weak")
        result = self.validate(report)
        self.assertFalse(result["ok"])
        self.assertIn("missing_alert_categories=technical_extreme", result["failures"])
        self.assertIn("alert_row_1: measurable_trigger_missing", result["failures"])

    def test_missing_section_fails(self):
        result = self.validate("# Finance\n\nNo alerts.\n")
        self.assertFalse(result["ok"])
        self.assertIn("financial_alert_radar_missing", result["failures"])


if __name__ == "__main__":
    unittest.main()
