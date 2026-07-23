#!/usr/bin/env python3
"""Local finance research database for Owl.

Stores market moves, news/events, findings, thesis checks, scenarios, alerts,
and watchlist items in SQLite so finance reports can be reviewed across days.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any


WORKSPACE = Path(__file__).resolve().parents[1]
STATE_DIR = WORKSPACE / "state" / "finance-research"
DB_FILE = STATE_DIR / "finance.db"
TZ = dt.timezone(dt.timedelta(hours=8))
ALERT_CATEGORIES = {"capital_flow", "fiscal_policy", "earnings_window", "black_swan", "technical_extreme"}
ALERT_STATUSES = {"active", "watch", "clear"}
ALERT_SEVERITIES = {"critical", "high", "medium", "low", "none"}
ALERT_REQUIRED_FIELDS = {"category", "status", "severity", "signal", "evidence", "potential_impact", "invalidation", "next_check"}


def now_iso() -> str:
    return dt.datetime.now(TZ).replace(microsecond=0).isoformat()


def json_out(payload: dict[str, Any], code: int = 0) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    raise SystemExit(code)


def connect() -> sqlite3.Connection:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS reports (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          run_id TEXT,
          task_id TEXT DEFAULT 'finance-market-china-sectors',
          path TEXT,
          title TEXT,
          verdict TEXT,
          confidence TEXT,
          data_quality TEXT,
          summary TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(date, path)
        );

        CREATE TABLE IF NOT EXISTS market_moves (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          market TEXT NOT NULL,
          instrument TEXT NOT NULL,
          name TEXT,
          move_pct REAL,
          close_value TEXT,
          volume TEXT,
          flow TEXT,
          source TEXT,
          source_type TEXT,
          note TEXT,
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS news_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          title TEXT NOT NULL,
          source TEXT,
          url TEXT,
          source_type TEXT,
          sector TEXT,
          related_symbols TEXT,
          event_type TEXT,
          summary TEXT,
          why_it_matters TEXT,
          evidence_quality TEXT,
          confidence TEXT,
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS findings (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          sector TEXT,
          theme TEXT,
          claim TEXT NOT NULL,
          reason TEXT,
          evidence TEXT,
          counter_evidence TEXT,
          alternative TEXT,
          falsifier TEXT,
          confidence TEXT,
          weight INTEGER,
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS thesis_checks (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          prior_thesis TEXT NOT NULL,
          new_evidence TEXT,
          status TEXT NOT NULL,
          why_changed TEXT,
          next_check TEXT,
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scenarios (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          name TEXT NOT NULL,
          probability TEXT,
          trigger TEXT,
          expected_path TEXT,
          risks TEXT,
          validation TEXT,
          confidence TEXT,
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS watchlist (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          variable TEXT NOT NULL,
          trigger TEXT,
          expected_meaning TEXT,
          related_thesis TEXT,
          next_action TEXT,
          status TEXT DEFAULT 'open',
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS alerts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          date TEXT NOT NULL,
          category TEXT NOT NULL,
          scope TEXT,
          status TEXT NOT NULL,
          severity TEXT NOT NULL,
          signal TEXT NOT NULL,
          threshold TEXT,
          observed_value TEXT,
          evidence TEXT NOT NULL,
          source_url TEXT,
          potential_impact TEXT NOT NULL,
          invalidation TEXT NOT NULL,
          next_check TEXT NOT NULL,
          expires_at TEXT,
          report_id INTEGER REFERENCES reports(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_reports_date ON reports(date);
        CREATE INDEX IF NOT EXISTS idx_market_date ON market_moves(date);
        CREATE INDEX IF NOT EXISTS idx_market_instrument ON market_moves(instrument);
        CREATE INDEX IF NOT EXISTS idx_news_date_sector ON news_events(date, sector);
        CREATE INDEX IF NOT EXISTS idx_findings_date_sector ON findings(date, sector);
        CREATE INDEX IF NOT EXISTS idx_thesis_date ON thesis_checks(date);
        CREATE INDEX IF NOT EXISTS idx_scenarios_date ON scenarios(date);
        CREATE INDEX IF NOT EXISTS idx_watchlist_date ON watchlist(date);
        CREATE INDEX IF NOT EXISTS idx_alerts_date_category ON alerts(date, category);
        CREATE INDEX IF NOT EXISTS idx_alerts_status_severity ON alerts(status, severity);
        """
    )
    conn.commit()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def resolve_report_id(conn: sqlite3.Connection, date: str, report_id: int | None, path: str | None) -> int | None:
    if report_id:
        return report_id
    if path:
        row = conn.execute("SELECT id FROM reports WHERE date=? AND path=?", (date, path)).fetchone()
        if row:
            return int(row["id"])
    row = conn.execute("SELECT id FROM reports WHERE date=? ORDER BY id DESC LIMIT 1", (date,)).fetchone()
    return int(row["id"]) if row else None


def upsert_report(conn: sqlite3.Connection, args: argparse.Namespace, *, commit: bool = True) -> dict[str, Any]:
    ts = now_iso()
    path = args.path or ""
    existing = conn.execute("SELECT id FROM reports WHERE date=? AND path=?", (args.date, path)).fetchone()
    if existing:
        report_id = int(existing["id"])
        conn.execute(
            """
            UPDATE reports
            SET run_id=COALESCE(?, run_id), task_id=COALESCE(?, task_id), title=COALESCE(?, title),
                verdict=COALESCE(?, verdict), confidence=COALESCE(?, confidence),
                data_quality=COALESCE(?, data_quality), summary=COALESCE(?, summary), updated_at=?
            WHERE id=?
            """,
            (
                args.run_id,
                args.task_id,
                args.title,
                args.verdict,
                args.confidence,
                args.data_quality,
                args.summary,
                ts,
                report_id,
            ),
        )
    else:
        cur = conn.execute(
            """
            INSERT INTO reports(date, run_id, task_id, path, title, verdict, confidence, data_quality, summary, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                args.date,
                args.run_id,
                args.task_id,
                path,
                args.title,
                args.verdict,
                args.confidence,
                args.data_quality,
                args.summary,
                ts,
                ts,
            ),
        )
        report_id = int(cur.lastrowid)
    if commit:
        conn.commit()
    return dict(conn.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone())


def add_row(conn: sqlite3.Connection, table: str, fields: dict[str, Any], *, commit: bool = True) -> dict[str, Any]:
    fields = {key: value for key, value in fields.items() if value is not None}
    fields["created_at"] = now_iso()
    cols = ", ".join(fields)
    placeholders = ", ".join("?" for _ in fields)
    cur = conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})", tuple(fields.values()))
    if commit:
        conn.commit()
    return dict(conn.execute(f"SELECT * FROM {table} WHERE id=?", (cur.lastrowid,)).fetchone())


def clear_report_children(conn: sqlite3.Connection, report_id: int, *, commit: bool = True) -> None:
    for table in ["market_moves", "news_events", "findings", "thesis_checks", "scenarios", "watchlist", "alerts"]:
        conn.execute(f"DELETE FROM {table} WHERE report_id=?", (report_id,))
    if commit:
        conn.commit()


def extract_line(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else None


def parse_markdown_table(section: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in section.splitlines():
        raw = line.strip()
        if not raw.startswith("|") or set(raw.replace("|", "").strip()) <= {"-", ":"}:
            continue
        cells = [cell.strip().strip("*") for cell in raw.strip("|").split("|")]
        if cells:
            rows.append(cells)
    return rows


def section_between(text: str, start_heading: str, next_heading_level: str = "## ") -> str:
    start = text.find(start_heading)
    if start < 0:
        return ""
    rest = text[start + len(start_heading) :]
    next_idx = rest.find("\n" + next_heading_level)
    return rest[:next_idx] if next_idx >= 0 else rest


def ingest_markdown(conn: sqlite3.Connection, args: argparse.Namespace) -> dict[str, Any]:
    path = Path(args.path).expanduser()
    if not path.is_absolute():
        path = WORKSPACE / path
    text = path.read_text(encoding="utf-8")
    date = args.date or extract_line(r"# .*?(\d{4}-\d{2}-\d{2})", text) or path.stem[-10:]
    verdict = extract_line(r"- \*\*Verdict\*\*:\s*(.+)", text)
    confidence = extract_line(r"- \*\*Confidence\*\*:\s*(.+)", text)
    data_quality = extract_line(r"- \*\*整体质量\*\*:\s*(.+)", text) or extract_line(r"- Data quality:\s*(.+)", text)
    title = extract_line(r"^#\s+(.+)$", text)
    report_args = argparse.Namespace(
        date=date,
        path=str(path.relative_to(WORKSPACE)) if path.is_relative_to(WORKSPACE) else str(path),
        run_id=args.run_id,
        task_id="finance-market-china-sectors",
        title=title,
        verdict=verdict,
        confidence=confidence,
        data_quality=data_quality,
        summary=args.summary or verdict,
    )
    report = upsert_report(conn, report_args)
    report_id = int(report["id"])
    clear_report_children(conn, report_id)

    added: dict[str, int] = {"market_moves": 0, "findings": 0}

    market_section = section_between(text, "## Market Data")
    for cells in parse_markdown_table(market_section):
        if len(cells) < 3 or cells[0] in {"指数", "品种", "排名", "Market", "Instrument"}:
            continue
        if re.search(r"[+-]?\d+(?:\.\d+)?%", " ".join(cells)):
            move_text = next((cell for cell in cells if "%" in cell), "")
            match = re.search(r"([+-]?\d+(?:\.\d+)?)%", move_text)
            move_pct = float(match.group(1)) if match else None
            instrument = cells[1] if cells[0].isdigit() and len(cells) > 1 else cells[0]
            close_value = cells[2] if cells[0].isdigit() and len(cells) > 2 else (cells[1] if len(cells) > 1 else None)
            note_start = 2 if cells[0].isdigit() else 2
            add_row(
                conn,
                "market_moves",
                {
                    "date": date,
                    "market": "unknown",
                    "instrument": instrument,
                    "name": instrument,
                    "move_pct": move_pct,
                    "close_value": close_value,
                    "note": " | ".join(cells[note_start:]),
                    "source_type": "structured",
                    "source": "markdown-ingest",
                    "report_id": report_id,
                },
            )
            added["market_moves"] += 1

    attribution_section = section_between(text, "## Attribution Matrix")
    for cells in parse_markdown_table(attribution_section):
        if len(cells) < 6 or cells[0] in {"#", "Claim"}:
            continue
        add_row(
            conn,
            "findings",
            {
                "date": date,
                "theme": cells[1] if len(cells) > 1 else None,
                "claim": cells[1] if len(cells) > 1 else cells[0],
                "evidence": cells[2] if len(cells) > 2 else None,
                "reason": cells[4] if len(cells) > 4 else None,
                "counter_evidence": cells[5] if len(cells) > 5 else None,
                "confidence": cells[6] if len(cells) > 6 else None,
                "report_id": report_id,
            },
        )
        added["findings"] += 1

    return {"report": report, "added": added}


def import_json(conn: sqlite3.Connection, args: argparse.Namespace) -> dict[str, Any]:
    path = Path(args.file).expanduser()
    payload = json.loads(path.read_text(encoding="utf-8"))
    date = payload.get("date")
    if not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("bundle.date must use YYYY-MM-DD")

    required_lists = {
        "market_moves": 1,
        "findings": 5,
        "scenarios": 3,
        "watchlist": 1,
        "alerts": 5,
    }
    errors = []
    for key, minimum in required_lists.items():
        value = payload.get(key)
        if not isinstance(value, list) or len(value) < minimum:
            errors.append(f"{key} must contain at least {minimum} item(s)")
    for key in ["news_events", "thesis_checks"]:
        if not isinstance(payload.get(key), list):
            errors.append(f"{key} must be a list")
    if errors:
        raise ValueError("invalid finance bundle: " + "; ".join(errors))

    report_payload = payload.get("report", {})
    if not isinstance(report_payload, dict) or not report_payload.get("path"):
        raise ValueError("bundle.report.path is required")
    report_args = argparse.Namespace(
        date=date,
        path=report_payload.get("path", ""),
        run_id=payload.get("run_id") or report_payload.get("run_id"),
        task_id=report_payload.get("task_id", "finance-market-china-sectors"),
        title=report_payload.get("title"),
        verdict=report_payload.get("verdict"),
        confidence=report_payload.get("confidence"),
        data_quality=report_payload.get("data_quality"),
        summary=report_payload.get("summary"),
    )
    mapping = {
        "market_moves": "market_moves",
        "news_events": "news_events",
        "findings": "findings",
        "thesis_checks": "thesis_checks",
        "scenarios": "scenarios",
        "watchlist": "watchlist",
        "alerts": "alerts",
    }
    counts: dict[str, int] = {}
    try:
        conn.execute("BEGIN IMMEDIATE")
        report = upsert_report(conn, report_args, commit=False)
        report_id = int(report["id"])
        clear_report_children(conn, report_id, commit=False)
        for key, table in mapping.items():
            counts[key] = 0
            for raw_item in payload.get(key, []):
                if not isinstance(raw_item, dict):
                    raise ValueError(f"{key} entries must be objects")
                item = dict(raw_item)
                if key == "alerts":
                    missing = sorted(field for field in ALERT_REQUIRED_FIELDS if not item.get(field))
                    if missing:
                        raise ValueError("alert missing required fields: " + ", ".join(missing))
                    if item.get("category") not in ALERT_CATEGORIES:
                        raise ValueError(f"invalid alert category: {item.get('category')}")
                    if item.get("status") not in ALERT_STATUSES:
                        raise ValueError(f"invalid alert status: {item.get('status')}")
                    if item.get("severity") not in ALERT_SEVERITIES:
                        raise ValueError(f"invalid alert severity: {item.get('severity')}")
                item.setdefault("date", date)
                item.setdefault("report_id", report_id)
                add_row(conn, table, item, commit=False)
                counts[key] += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"report": report, "imported": counts}


def cmd_summary(conn: sqlite3.Connection, args: argparse.Namespace) -> dict[str, Any]:
    date = args.date
    report = row_to_dict(conn.execute("SELECT * FROM reports WHERE date=? ORDER BY id DESC LIMIT 1", (date,)).fetchone())
    counts = {
        table: conn.execute(f"SELECT COUNT(*) c FROM {table} WHERE date=?", (date,)).fetchone()["c"]
        for table in ["market_moves", "news_events", "findings", "thesis_checks", "scenarios", "watchlist", "alerts"]
    }
    top_moves = rows_to_dicts(
        conn.execute(
            """
            SELECT market, instrument, name, move_pct, note
            FROM market_moves
            WHERE date=? AND move_pct IS NOT NULL
            ORDER BY ABS(move_pct) DESC
            LIMIT ?
            """,
            (date, args.limit),
        ).fetchall()
    )
    findings = rows_to_dicts(
        conn.execute(
            "SELECT sector, theme, claim, confidence, weight FROM findings WHERE date=? ORDER BY COALESCE(weight, 0) DESC, id LIMIT ?",
            (date, args.limit),
        ).fetchall()
    )
    news = rows_to_dicts(
        conn.execute(
            "SELECT sector, title, source, confidence, why_it_matters FROM news_events WHERE date=? ORDER BY id LIMIT ?",
            (date, args.limit),
        ).fetchall()
    )
    alerts = rows_to_dicts(
        conn.execute(
            """
            SELECT category, scope, status, severity, signal, observed_value, potential_impact, next_check
            FROM alerts
            WHERE date=?
            ORDER BY CASE severity WHEN 'critical' THEN 4 WHEN 'high' THEN 3 WHEN 'medium' THEN 2 WHEN 'low' THEN 1 ELSE 0 END DESC, id
            LIMIT ?
            """,
            (date, args.limit),
        ).fetchall()
    )
    return {"ok": True, "date": date, "db": str(DB_FILE), "report": report, "counts": counts, "top_moves": top_moves, "findings": findings, "news": news, "alerts": alerts}


def cmd_validate(conn: sqlite3.Connection, args: argparse.Namespace) -> dict[str, Any]:
    report_path = getattr(args, "report_path", None)
    run_id = getattr(args, "run_id", None)
    if report_path:
        report = row_to_dict(conn.execute("SELECT * FROM reports WHERE date=? AND path=? ORDER BY id DESC LIMIT 1", (args.date, report_path)).fetchone())
    elif run_id:
        report = row_to_dict(conn.execute("SELECT * FROM reports WHERE date=? AND run_id=? ORDER BY id DESC LIMIT 1", (args.date, run_id)).fetchone())
    else:
        report = row_to_dict(conn.execute("SELECT * FROM reports WHERE date=? ORDER BY id DESC LIMIT 1", (args.date,)).fetchone())
    report_id = int(report["id"]) if report else None
    counts = {
        table: (
            conn.execute(f"SELECT COUNT(*) c FROM {table} WHERE report_id=?", (report_id,)).fetchone()["c"]
            if report_id is not None
            else 0
        )
        for table in ["market_moves", "news_events", "findings", "thesis_checks", "scenarios", "watchlist", "alerts"]
    }
    checks = [
        {
            "name": "report",
            "ok": bool(report),
            "expected": ">= 1",
            "actual": 1 if report else 0,
            "severity": "fail",
        },
        {
            "name": "market_moves",
            "ok": counts["market_moves"] > 0,
            "expected": "> 0",
            "actual": counts["market_moves"],
            "severity": "fail",
        },
        {
            "name": "findings",
            "ok": counts["findings"] >= 5,
            "expected": ">= 5",
            "actual": counts["findings"],
            "severity": "fail",
        },
        {
            "name": "news_events",
            "ok": counts["news_events"] > 0,
            "expected": "> 0 or explicit data-gap event",
            "actual": counts["news_events"],
            "severity": "needs-review",
        },
        {
            "name": "thesis_checks",
            "ok": counts["thesis_checks"] > 0,
            "expected": ">= 1",
            "actual": counts["thesis_checks"],
            "severity": "needs-review",
        },
        {
            "name": "scenarios",
            "ok": counts["scenarios"] >= 3,
            "expected": ">= 3",
            "actual": counts["scenarios"],
            "severity": "needs-review",
        },
        {
            "name": "watchlist",
            "ok": counts["watchlist"] > 0,
            "expected": ">= 1",
            "actual": counts["watchlist"],
            "severity": "needs-review",
        },
        {
            "name": "alerts",
            "ok": counts["alerts"] >= 5,
            "expected": ">= 5 required categories for this report",
            "actual": counts["alerts"],
            "severity": "fail",
        },
    ]
    failed = [item for item in checks if not item["ok"] and item["severity"] == "fail"]
    review = [item for item in checks if not item["ok"] and item["severity"] == "needs-review"]
    if failed:
        status = "fail"
    elif review:
        status = "needs-review"
    else:
        status = "pass"
    return {
        "ok": True,
        "date": args.date,
        "status": status,
        "db": str(DB_FILE),
        "checks": checks,
        "failed": failed,
        "needs_review": review,
        "counts": counts,
        "report": report,
        "validation_scope": "report",
    }


def cmd_query(conn: sqlite3.Connection, args: argparse.Namespace) -> dict[str, Any]:
    clauses = []
    params: list[Any] = []
    if args.date:
        clauses.append("date=?")
        params.append(args.date)
    if args.sector and args.table in {"findings", "news_events"}:
        clauses.append("sector=?")
        params.append(args.sector)
    if getattr(args, "status", None) and args.table == "alerts":
        clauses.append("status=?")
        params.append(args.status)
    if getattr(args, "severity", None) and args.table == "alerts":
        clauses.append("severity=?")
        params.append(args.severity)
    if args.q:
        text_cols = {
            "market_moves": ["instrument", "name", "note"],
            "news_events": ["title", "summary", "why_it_matters", "related_symbols"],
            "findings": ["claim", "reason", "evidence", "counter_evidence", "theme"],
            "thesis_checks": ["prior_thesis", "new_evidence", "why_changed", "next_check"],
            "scenarios": ["name", "trigger", "expected_path", "risks", "validation"],
            "watchlist": ["variable", "trigger", "expected_meaning", "related_thesis", "next_action"],
            "alerts": ["category", "scope", "status", "severity", "signal", "threshold", "observed_value", "evidence", "potential_impact", "invalidation", "next_check"],
            "reports": ["title", "verdict", "summary", "data_quality"],
        }[args.table]
        clauses.append("(" + " OR ".join(f"{col} LIKE ?" for col in text_cols) + ")")
        params.extend([f"%{args.q}%"] * len(text_cols))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = rows_to_dicts(conn.execute(f"SELECT * FROM {args.table}{where} ORDER BY date DESC, id DESC LIMIT ?", (*params, args.limit)).fetchall())
    return {"ok": True, "table": args.table, "count": len(rows), "rows": rows}


def cmd_export_md(conn: sqlite3.Connection, args: argparse.Namespace) -> str:
    payload = cmd_summary(conn, argparse.Namespace(date=args.date, limit=args.limit))
    lines = [f"# Finance Research DB | {args.date}", "", f"- DB: `{DB_FILE}`"]
    report = payload["report"] or {}
    if report:
        lines.extend(["", "## Report", "", f"- Path: `{report.get('path')}`", f"- Verdict: {report.get('verdict')}", f"- Confidence: {report.get('confidence')}", f"- Data quality: {report.get('data_quality')}"])
    lines.extend(["", "## Counts", ""])
    for key, value in payload["counts"].items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Top Moves", ""])
    for row in payload["top_moves"]:
        lines.append(f"- {row.get('instrument')}: {row.get('move_pct')}% — {row.get('note') or ''}")
    lines.extend(["", "## Findings", ""])
    for row in payload["findings"]:
        lines.append(f"- [{row.get('sector') or 'n/a'}] {row.get('claim')} ({row.get('confidence') or 'n/a'})")
    lines.extend(["", "## News", ""])
    for row in payload["news"]:
        lines.append(f"- [{row.get('sector') or 'n/a'}] {row.get('title')} — {row.get('why_it_matters') or ''}")
    lines.extend(["", "## Alerts", ""])
    for row in payload["alerts"]:
        lines.append(
            f"- [{row.get('severity')}/{row.get('status')}] {row.get('category')}: "
            f"{row.get('signal')} — {row.get('potential_impact')}"
        )
    return "\n".join(lines) + "\n"


def add_common_report_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--report-id", type=int)
    parser.add_argument("--report-path")


def pick(args: argparse.Namespace, *names: str) -> dict[str, Any]:
    return {name: getattr(args, name) for name in names}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Owl finance research database")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")

    report = sub.add_parser("add-report")
    report.add_argument("--date", required=True)
    report.add_argument("--path", default="")
    report.add_argument("--run-id")
    report.add_argument("--task-id", default="finance-market-china-sectors")
    report.add_argument("--title")
    report.add_argument("--verdict")
    report.add_argument("--confidence")
    report.add_argument("--data-quality")
    report.add_argument("--summary")

    ingest = sub.add_parser("ingest-markdown")
    ingest.add_argument("--path", required=True)
    ingest.add_argument("--date")
    ingest.add_argument("--run-id")
    ingest.add_argument("--summary")

    imp = sub.add_parser("import-json")
    imp.add_argument("--file", required=True)
    imp.add_argument("--validate", action="store_true", help="run the finance quality gate after import")

    market = sub.add_parser("add-market")
    market.add_argument("--date", required=True)
    market.add_argument("--market", required=True)
    market.add_argument("--instrument", required=True)
    market.add_argument("--name")
    market.add_argument("--move-pct", type=float)
    market.add_argument("--close-value")
    market.add_argument("--volume")
    market.add_argument("--flow")
    market.add_argument("--source")
    market.add_argument("--source-type")
    market.add_argument("--note")
    add_common_report_args(market)

    news = sub.add_parser("add-news")
    news.add_argument("--date", required=True)
    news.add_argument("--title", required=True)
    news.add_argument("--source")
    news.add_argument("--url")
    news.add_argument("--source-type")
    news.add_argument("--sector")
    news.add_argument("--related-symbols")
    news.add_argument("--event-type")
    news.add_argument("--summary")
    news.add_argument("--why-it-matters")
    news.add_argument("--evidence-quality")
    news.add_argument("--confidence")
    add_common_report_args(news)

    finding = sub.add_parser("add-finding")
    finding.add_argument("--date", required=True)
    finding.add_argument("--sector")
    finding.add_argument("--theme")
    finding.add_argument("--claim", required=True)
    finding.add_argument("--reason")
    finding.add_argument("--evidence")
    finding.add_argument("--counter-evidence")
    finding.add_argument("--alternative")
    finding.add_argument("--falsifier")
    finding.add_argument("--confidence")
    finding.add_argument("--weight", type=int)
    add_common_report_args(finding)

    thesis = sub.add_parser("add-thesis")
    thesis.add_argument("--date", required=True)
    thesis.add_argument("--prior-thesis", required=True)
    thesis.add_argument("--new-evidence")
    thesis.add_argument("--status", required=True, choices=["confirmed", "weakened", "reversed", "unchanged", "needs-data"])
    thesis.add_argument("--why-changed")
    thesis.add_argument("--next-check")
    add_common_report_args(thesis)

    scenario = sub.add_parser("add-scenario")
    scenario.add_argument("--date", required=True)
    scenario.add_argument("--name", required=True)
    scenario.add_argument("--probability")
    scenario.add_argument("--trigger")
    scenario.add_argument("--expected-path")
    scenario.add_argument("--risks")
    scenario.add_argument("--validation")
    scenario.add_argument("--confidence")
    add_common_report_args(scenario)

    watch = sub.add_parser("add-watch")
    watch.add_argument("--date", required=True)
    watch.add_argument("--variable", required=True)
    watch.add_argument("--trigger")
    watch.add_argument("--expected-meaning")
    watch.add_argument("--related-thesis")
    watch.add_argument("--next-action")
    watch.add_argument("--status", default="open")
    add_common_report_args(watch)

    alert = sub.add_parser("add-alert")
    alert.add_argument("--date", required=True)
    alert.add_argument("--category", required=True, choices=["capital_flow", "fiscal_policy", "earnings_window", "black_swan", "technical_extreme"])
    alert.add_argument("--scope")
    alert.add_argument("--status", required=True, choices=["active", "watch", "clear"])
    alert.add_argument("--severity", required=True, choices=["critical", "high", "medium", "low", "none"])
    alert.add_argument("--signal", required=True)
    alert.add_argument("--threshold")
    alert.add_argument("--observed-value")
    alert.add_argument("--evidence", required=True)
    alert.add_argument("--source-url")
    alert.add_argument("--potential-impact", required=True)
    alert.add_argument("--invalidation", required=True)
    alert.add_argument("--next-check", required=True)
    alert.add_argument("--expires-at")
    add_common_report_args(alert)

    summary = sub.add_parser("summary")
    summary.add_argument("--date", required=True)
    summary.add_argument("--limit", type=int, default=10)

    validate = sub.add_parser("validate")
    validate.add_argument("--date", required=True)
    validate.add_argument("--report-path")
    validate.add_argument("--run-id")

    query = sub.add_parser("query")
    query.add_argument("--table", required=True, choices=["reports", "market_moves", "news_events", "findings", "thesis_checks", "scenarios", "watchlist", "alerts"])
    query.add_argument("--date")
    query.add_argument("--sector")
    query.add_argument("--status", choices=["active", "watch", "clear"])
    query.add_argument("--severity", choices=["critical", "high", "medium", "low", "none"])
    query.add_argument("--q")
    query.add_argument("--limit", type=int, default=25)

    export = sub.add_parser("export-md")
    export.add_argument("--date", required=True)
    export.add_argument("--limit", type=int, default=20)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    conn = connect()
    init_db(conn)
    if args.cmd == "init":
        json_out({"ok": True, "db": str(DB_FILE)})
    if args.cmd == "add-report":
        json_out({"ok": True, "report": upsert_report(conn, args)})
    if args.cmd == "ingest-markdown":
        json_out({"ok": True, **ingest_markdown(conn, args)})
    if args.cmd == "import-json":
        try:
            result = {"ok": True, **import_json(conn, args)}
        except (ValueError, json.JSONDecodeError, sqlite3.Error) as exc:
            json_out({"ok": False, "error": str(exc)}, 1)
        if args.validate:
            result["validation"] = cmd_validate(
                conn,
                argparse.Namespace(
                    date=result["report"]["date"],
                    report_path=result["report"]["path"],
                    run_id=result["report"].get("run_id"),
                ),
            )
        json_out(result)
    if args.cmd == "add-market":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "market_moves",
            {
                **pick(args, "date", "market", "instrument", "name", "move_pct", "close_value", "volume", "flow", "source", "source_type", "note"),
                "report_id": report_id,
            },
        )
        json_out({"ok": True, "market_move": row})
    if args.cmd == "add-news":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "news_events",
            {
                **pick(
                    args,
                    "date",
                    "title",
                    "source",
                    "url",
                    "source_type",
                    "sector",
                    "related_symbols",
                    "event_type",
                    "summary",
                    "why_it_matters",
                    "evidence_quality",
                    "confidence",
                ),
                "report_id": report_id,
            },
        )
        json_out({"ok": True, "news_event": row})
    if args.cmd == "add-finding":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "findings",
            {
                **pick(
                    args,
                    "date",
                    "sector",
                    "theme",
                    "claim",
                    "reason",
                    "evidence",
                    "counter_evidence",
                    "alternative",
                    "falsifier",
                    "confidence",
                    "weight",
                ),
                "report_id": report_id,
            },
        )
        json_out({"ok": True, "finding": row})
    if args.cmd == "add-thesis":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "thesis_checks",
            {**pick(args, "date", "prior_thesis", "new_evidence", "status", "why_changed", "next_check"), "report_id": report_id},
        )
        json_out({"ok": True, "thesis_check": row})
    if args.cmd == "add-scenario":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "scenarios",
            {**pick(args, "date", "name", "probability", "trigger", "expected_path", "risks", "validation", "confidence"), "report_id": report_id},
        )
        json_out({"ok": True, "scenario": row})
    if args.cmd == "add-watch":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "watchlist",
            {**pick(args, "date", "variable", "trigger", "expected_meaning", "related_thesis", "next_action", "status"), "report_id": report_id},
        )
        json_out({"ok": True, "watch": row})
    if args.cmd == "add-alert":
        report_id = resolve_report_id(conn, args.date, args.report_id, args.report_path)
        row = add_row(
            conn,
            "alerts",
            {
                **pick(
                    args,
                    "date",
                    "category",
                    "scope",
                    "status",
                    "severity",
                    "signal",
                    "threshold",
                    "observed_value",
                    "evidence",
                    "source_url",
                    "potential_impact",
                    "invalidation",
                    "next_check",
                    "expires_at",
                ),
                "report_id": report_id,
            },
        )
        json_out({"ok": True, "alert": row})
    if args.cmd == "summary":
        json_out(cmd_summary(conn, args))
    if args.cmd == "validate":
        json_out(cmd_validate(conn, args))
    if args.cmd == "query":
        json_out(cmd_query(conn, args))
    if args.cmd == "export-md":
        sys.stdout.write(cmd_export_md(conn, args))
        raise SystemExit(0)


if __name__ == "__main__":
    main()
