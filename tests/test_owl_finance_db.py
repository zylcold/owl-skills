import argparse
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "owl-finance-db.py"


def load_module():
    spec = importlib.util.spec_from_file_location("owl_finance_db", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FinanceDbTests(unittest.TestCase):
    def setUp(self):
        self.db = load_module()
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.db.init_db(self.conn)
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def bundle(self):
        alert_base = {
            "scope": "market",
            "status": "clear",
            "severity": "none",
            "signal": "trigger > 1",
            "evidence": "2026-07-23 [S1]",
            "potential_impact": "No immediate impact is confirmed",
            "invalidation": "Invalid if trigger > 1",
            "next_check": "Check 2026-07-24 close",
        }
        return {
            "date": "2026-07-23",
            "run_id": "run-1",
            "report": {"path": "Obsidian/Work/Research/finance.md", "title": "Finance"},
            "market_moves": [{"market": "CN", "instrument": "SSE"}],
            "news_events": [{"title": "Event"}],
            "findings": [{"claim": f"Finding {index}"} for index in range(5)],
            "thesis_checks": [{"prior_thesis": "Prior", "status": "unchanged"}],
            "scenarios": [{"name": name} for name in ["base", "bull", "bear"]],
            "watchlist": [{"variable": "flow"}],
            "alerts": [{**alert_base, "category": category} for category in sorted(self.db.ALERT_CATEGORIES)],
        }

    def import_bundle(self, payload):
        path = Path(self.temp.name) / "bundle.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return self.db.import_json(self.conn, argparse.Namespace(file=str(path)))

    def test_import_and_report_scoped_validation_include_alerts(self):
        payload = self.bundle()
        payload["alerts"][0]["status"] = "active"
        payload["alerts"][0]["severity"] = "high"
        imported = self.import_bundle(payload)
        result = self.db.cmd_validate(
            self.conn,
            argparse.Namespace(date="2026-07-23", report_path=imported["report"]["path"], run_id=None),
        )
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["counts"]["alerts"], 5)
        self.assertEqual(result["validation_scope"], "report")
        query = self.db.cmd_query(
            self.conn,
            argparse.Namespace(
                table="alerts",
                date=None,
                sector=None,
                status="active",
                severity="high",
                q=None,
                limit=10,
            ),
        )
        self.assertEqual(query["count"], 1)

    def test_import_rejects_missing_alert_categories(self):
        payload = self.bundle()
        payload["alerts"] = payload["alerts"][:4]
        with self.assertRaisesRegex(ValueError, "alerts must contain at least 5"):
            self.import_bundle(payload)

    def test_import_rejects_invalid_alert_status(self):
        payload = self.bundle()
        payload["alerts"][0]["status"] = "unknown"
        with self.assertRaisesRegex(ValueError, "invalid alert status"):
            self.import_bundle(payload)

    def test_latest_report_cannot_borrow_same_day_rows(self):
        self.import_bundle(self.bundle())
        self.db.upsert_report(
            self.conn,
            argparse.Namespace(
                date="2026-07-23",
                path="Obsidian/Work/Research/empty.md",
                run_id="run-2",
                task_id="gold-market-3day-forecast",
                title="Empty",
                verdict=None,
                confidence=None,
                data_quality=None,
                summary=None,
            ),
        )
        result = self.db.cmd_validate(
            self.conn,
            argparse.Namespace(date="2026-07-23", report_path=None, run_id=None),
        )
        self.assertEqual(result["report"]["path"], "Obsidian/Work/Research/empty.md")
        self.assertEqual(result["counts"]["market_moves"], 0)
        self.assertEqual(result["counts"]["alerts"], 0)
        self.assertEqual(result["status"], "fail")


if __name__ == "__main__":
    unittest.main()
