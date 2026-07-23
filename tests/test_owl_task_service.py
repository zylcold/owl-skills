import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "owl-task-service.py"


def load_service():
    spec = importlib.util.spec_from_file_location("owl_task_service", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TaskServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.service = load_service()
        self.service.WORKSPACE = root
        self.service.STATE_DIR = root / "state"
        self.service.RUNS_DIR = root / "state" / "runs"
        self.service.LOGS_DIR = root / "state" / "logs"
        self.service.TASKS_FILE = root / "state" / "tasks.json"
        self.service.ACTIVE_FILE = root / "state" / "active-run.json"
        self.service.NOTIFICATIONS_FILE = root / "state" / "notifications.json"
        self.service.LOCK_FILE = root / "state" / ".lock"
        self.service.MEMORY_DIR = root / "memory"
        self.service.REPORTS_DIR = root / "reports"
        self.service.QUALITY_GATE_SCRIPT = root / "scripts" / "owl-report-quality-gate.py"
        self.service.RUNS_DIR.mkdir(parents=True)
        self.service.LOGS_DIR.mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def write_events(self, date, events):
        path = self.service.RUNS_DIR / f"{date}.jsonl"
        path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")

    def test_monitor_events_do_not_reset_idle(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:30:00+08:00")
        events = [
            {"event": "run_started", "ts": "2026-06-20T01:01:00+08:00"},
            {"event": "progress", "ts": "2026-06-20T01:16:00+08:00"},
            {"event": "stale_watch", "ts": "2026-06-20T02:00:00+08:00"},
            {"event": "agent_push_requested", "ts": "2026-06-20T02:01:00+08:00"},
        ]
        active = self.service.enrich_active_run(
            {"run_id": "run-1", "started_at": "2026-06-20T01:01:00+08:00"}, events
        )
        self.assertEqual(active["idle_minutes"], 74)
        self.assertEqual(active["last_event"], "progress")

    def test_next_with_active_run_is_success(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:00:00+08:00")
        self.service.TASKS_FILE.write_text('{"version":1,"tasks":[]}', encoding="utf-8")
        self.service.ACTIVE_FILE.write_text(
            json.dumps({"run_id": "run-1", "started_at": "2026-06-20T01:00:00+08:00"}), encoding="utf-8"
        )
        self.write_events("2026-06-20", [{"event": "run_started", "run_id": "run-1", "ts": "2026-06-20T01:00:00+08:00"}])
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            self.service.cmd_next(type("Args", (), {"agent": "owl"})())
        self.assertEqual(stopped.exception.code, 0)
        self.assertTrue(json.loads(output.getvalue())["ok"])

    def test_completed_task_is_not_dispatched_twice_in_one_night(self):
        now = self.service.parse_time("2026-06-20T06:00:00+08:00")
        self.service.now = lambda: now
        self.write_events(
            "2026-06-20",
            [
                {"event": "run_started", "run_id": "run-1", "task_id": "task-a", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "run_completed", "run_id": "run-1", "status": "pass", "ts": "2026-06-20T01:05:00+08:00"},
            ],
        )
        task = {"id": "task-a", "agent": "owl", "status": "pass", "next_due": "2026-06-20T05:00:00+08:00"}
        snapshot = self.service.dispatch_snapshot([task], "owl")
        self.assertEqual(snapshot["ready_count"], 0)
        self.assertEqual(snapshot["completed_this_night"], ["task-a"])

    def test_research_registration_is_cross_date(self):
        path = "Obsidian/Work/Research/finance-2026-06-19.md"
        self.write_events(
            "2026-06-20",
            [{"event": "artifact_added", "artifact_type": "research", "path": path, "ts": "2026-06-20T01:10:00+08:00"}],
        )
        self.assertIn(path, self.service.registered_research_paths())

    def test_report_artifact_is_used_as_research_fallback(self):
        summary = self.service.event_summary(
            [
                {"event": "run_started", "run_id": "run-1"},
                {"event": "artifact_added", "artifact_type": "report", "path": "Obsidian/Work/Reports/report.md"},
            ]
        )
        self.assertEqual(summary["research"], "Obsidian/Work/Reports/report.md")

    def test_start_does_not_starve_already_completed_task(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T06:00:00+08:00")
        self.service.MEMORY_DIR = self.service.STATE_DIR / "memory"
        self.service.REPORTS_DIR = self.service.STATE_DIR / "reports"
        self.write_events(
            "2026-06-20",
            [
                {"event": "run_started", "run_id": "old", "task_id": "task-a", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "run_completed", "run_id": "old", "status": "pass", "ts": "2026-06-20T01:05:00+08:00"},
            ],
        )
        tasks = {
            "version": 1,
            "tasks": [
                {"id": "task-a", "title": "A", "agent": "owl", "status": "pass", "next_due": "2026-06-20T05:00:00+08:00", "skipped_cycles": 0},
                {"id": "task-b", "title": "B", "agent": "owl", "status": "ready", "next_due": "2026-06-20T05:00:00+08:00", "skipped_cycles": 0},
            ],
        }
        self.service.TASKS_FILE.write_text(json.dumps(tasks), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            self.service.cmd_start(type("Args", (), {"task_id": "task-b", "agent": "owl"})())
        saved = json.loads(self.service.TASKS_FILE.read_text(encoding="utf-8"))
        task_a = next(task for task in saved["tasks"] if task["id"] == "task-a")
        self.assertEqual(task_a["skipped_cycles"], 0)

    def test_stale_push_releases_lock_before_agent_call(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:00:00+08:00")
        self.service.ACTIVE_FILE.write_text(
            json.dumps({"run_id": "run-1", "task_id": "task-a", "agent": "owl", "started_at": "2026-06-20T01:00:00+08:00"}),
            encoding="utf-8",
        )
        self.write_events(
            "2026-06-20",
            [
                {"event": "run_started", "run_id": "run-1", "task_id": "task-a", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "progress", "run_id": "run-1", "ts": "2026-06-20T01:20:00+08:00"},
            ],
        )
        lock_was_available = []

        def fake_push(active, args):
            with self.service.locked():
                lock_was_available.append(True)
            return {"ok": True, "run_id": active["run_id"]}

        self.service.push_status_request = fake_push
        args = type(
            "Args",
            (),
            {
                "idle_minutes": 30,
                "fail_after_minutes": 50,
                "cooldown_minutes": 30,
                "max_pushes": 3,
                "agent": "owl",
                "push": True,
            },
        )()
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            self.service.cmd_watch_stale(args)
        self.assertEqual(stopped.exception.code, 0)
        self.assertEqual(lock_was_available, [True])

    def test_market_task_weight_is_reduced_on_approximate_non_trading_day(self):
        task = {"weight": 25, "market_sensitive": True}
        friday_session = self.service.parse_time("2026-06-20T02:00:00+08:00")
        saturday_session = self.service.parse_time("2026-06-20T22:00:00+08:00")
        self.assertEqual(self.service.effective_task_weight(task, friday_session), (25, "normal"))
        self.assertEqual(self.service.effective_task_weight(task, saturday_session), (6, "approx-non-trading-day"))

    def test_finance_skill_alone_does_not_mark_task_market_sensitive(self):
        task = {"weight": 25, "skills": ["owl-financial-research"]}
        saturday_session = self.service.parse_time("2026-06-20T22:00:00+08:00")
        self.assertEqual(self.service.effective_task_weight(task, saturday_session), (25, "normal"))

    def test_failed_task_is_due_for_retry_in_ten_minutes(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:00:00+08:00")
        self.service.TASKS_FILE.write_text(
            json.dumps({"version": 1, "tasks": [{"id": "task-a", "status": "ready", "fail_count": 0, "value_score": 3, "schedule": {"every_hours": 8}}]}),
            encoding="utf-8",
        )
        self.write_events(
            "2026-06-20",
            [{"event": "run_started", "run_id": "run-1", "task_id": "task-a", "ts": "2026-06-20T01:00:00+08:00"}],
        )
        task = self.service.update_task_after_finish("run-1", "fail", None, "failed")
        self.assertEqual(task["next_due"], "2026-06-20T02:10:00+08:00")

    def test_blocking_issue_downgrades_pass_to_needs_review(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:00:00+08:00")
        self.service.TASKS_FILE.write_text(
            json.dumps(
                {
                    "version": 1,
                    "tasks": [
                        {
                            "id": "task-a",
                            "title": "A",
                            "status": "ready",
                            "fail_count": 0,
                            "value_score": 3,
                            "schedule": {"every_hours": 8},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        self.service.ACTIVE_FILE.write_text("{}", encoding="utf-8")
        self.write_events(
            "2026-06-20",
            [
                {"event": "run_started", "run_id": "run-1", "task_id": "task-a", "task_title": "A", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "issue_added", "run_id": "run-1", "severity": "needs-review", "ts": "2026-06-20T01:10:00+08:00"},
            ],
        )
        args = type("Args", (), {"run_id": "run-1", "status": "pass", "value_score": 4, "summary": "done"})()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            self.service.cmd_complete(args)
        self.assertEqual(stopped.exception.code, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["requested_status"], "pass")
        self.assertEqual(result["status"], "needs-review")

    def test_missing_structured_quality_gate_downgrades_research_pass(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:00:00+08:00")
        self.service.TASKS_FILE.write_text(
            json.dumps(
                {
                    "version": 1,
                    "tasks": [
                        {
                            "id": "task-a",
                            "title": "A",
                            "status": "ready",
                            "fail_count": 0,
                            "value_score": 3,
                            "schedule": {"every_hours": 8},
                            "skills": ["owl-research", "owl-report"],
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        self.service.ACTIVE_FILE.write_text("{}", encoding="utf-8")
        self.write_events(
            "2026-06-20",
            [
                {"event": "run_started", "run_id": "run-1", "task_id": "task-a", "task_title": "A", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "artifact_added", "run_id": "run-1", "artifact_type": "research", "path": "report.md", "ts": "2026-06-20T01:10:00+08:00"},
            ],
        )
        args = type("Args", (), {"run_id": "run-1", "status": "pass", "value_score": 4, "summary": "done"})()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
            self.service.cmd_complete(args)
        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "needs-review")
        self.assertIn("no report-quality event", result["task"]["last_summary"])

    def test_task_add_initializes_runtime_fields(self):
        self.service.now = lambda: self.service.parse_time("2026-06-20T02:00:00+08:00")
        payload = {
            "id": "task-a",
            "title": "Task A",
            "description": "Test task",
            "priority": "P1",
            "schedule": {"every_hours": 24},
            "night_window": True,
            "sources": ["source"],
            "acceptance": ["accept"],
            "skills": ["skill"],
        }
        task = self.service.task_for_add(payload)
        self.assertEqual(task["status"], "ready")
        self.assertEqual(task["weight"], 25)
        self.assertEqual(task["next_due"], "2026-06-20T02:00:00+08:00")
        self.assertEqual(task["skipped_cycles"], self.service.FORCE_SKIPPED_CYCLES)

    def test_task_update_rejects_runtime_fields(self):
        patch_file = self.service.STATE_DIR / "patch.json"
        patch_file.write_text(json.dumps({"last_run": "2026-06-20T00:00:00+08:00"}), encoding="utf-8")
        args = type("Args", (), {"task_id": "task-a", "file": str(patch_file)})()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            self.service.cmd_task_update(args)
        self.assertEqual(stopped.exception.code, 1)
        self.assertIn("runtime/id fields require dedicated commands", output.getvalue())

    def test_quality_gate_must_follow_latest_artifact(self):
        artifact = {"event": "artifact_added", "artifact_type": "research", "path": "report.md"}
        events = [
            {"event": "quality_gate", "gate": "report-quality", "artifact": "report.md", "status": "pass"},
            artifact,
        ]
        ok, reason = self.service.quality_gate_state(events, artifact)
        self.assertFalse(ok)
        self.assertIn("after the latest artifact", reason)
        events.append({"event": "quality_gate", "gate": "report-quality", "artifact": "report.md", "status": "pass"})
        ok, reason = self.service.quality_gate_state(events, artifact)
        self.assertTrue(ok)
        self.assertEqual(reason, "report-quality pass")

    def test_chart_requirement_uses_primary_finance_skill(self):
        self.assertEqual(
            self.service.chart_requirement({"skills": ["owl-financial-research"]}),
            3,
        )
        self.assertEqual(
            self.service.chart_requirement({"skills": ["owl-gold-research"]}),
            2,
        )
        self.assertEqual(self.service.chart_requirement({"skills": ["owl-research"]}), 0)
        self.assertEqual(
            self.service.chart_table_limit({"skills": ["owl-financial-research"]}),
            6,
        )
        self.assertIsNone(self.service.chart_table_limit({"skills": ["owl-research"]}))

    def test_finance_alert_gate_uses_finance_primary_skills(self):
        for skill in ["owl-financial-research", "owl-gold-research", "owl-megacap-equity-research"]:
            with self.subTest(skill=skill):
                self.assertTrue(self.service.finance_alert_required({"skills": [skill]}))
        self.assertFalse(self.service.finance_alert_required({"skills": ["owl-research"]}))

    def test_source_health_opens_after_three_consecutive_failures(self):
        self.write_events(
            "2026-06-20",
            [
                {"event": "source_status", "source": "twitter", "status": "unavailable", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "source_status", "source": "x/twitter", "status": "failed", "ts": "2026-06-20T02:00:00+08:00"},
                {"event": "source_status", "source": "x.com", "status": "unavailable", "ts": "2026-06-20T03:00:00+08:00"},
            ],
        )
        health = self.service.source_health("x-twitter", 3)
        self.assertEqual(health["sources"][0]["circuit"], "open")
        self.assertEqual(health["sources"][0]["consecutive_failures"], 3)

    def test_source_health_closes_after_success(self):
        self.write_events(
            "2026-06-20",
            [
                {"event": "source_status", "source": "reddit", "status": "unavailable", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "source_status", "source": "reddit", "status": "unavailable", "ts": "2026-06-20T02:00:00+08:00"},
                {"event": "source_status", "source": "reddit", "status": "ok", "ts": "2026-06-20T03:00:00+08:00"},
            ],
        )
        health = self.service.source_health("reddit", 3)
        self.assertEqual(health["sources"][0]["circuit"], "closed")
        self.assertEqual(health["sources"][0]["consecutive_failures"], 0)

    def test_source_health_bootstraps_legacy_issue_notes(self):
        self.write_events(
            "2026-06-20",
            [
                {"event": "issue_added", "note": "X/Twitter login wall", "ts": "2026-06-20T01:00:00+08:00"},
                {"event": "issue_added", "note": "twitter search failed", "ts": "2026-06-20T02:00:00+08:00"},
                {"event": "issue_added", "note": "x.com unavailable", "ts": "2026-06-20T03:00:00+08:00"},
            ],
        )
        health = self.service.source_health("x-twitter", 3)
        self.assertEqual(health["sources"][0]["circuit"], "open")


if __name__ == "__main__":
    unittest.main()
