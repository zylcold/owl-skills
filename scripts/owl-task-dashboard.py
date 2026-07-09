#!/usr/bin/env python3
"""Read-only web dashboard for Owl task-service execution analytics."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import subprocess
import struct
import tempfile
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


WORKSPACE = Path(__file__).resolve().parents[1]
OPENCLAW_ROOT = WORKSPACE.parents[2]
STATE_DIR = WORKSPACE / "state" / "task-service"
RUNS_DIR = STATE_DIR / "runs"
TASKS_FILE = STATE_DIR / "tasks.json"
ACTIVE_FILE = STATE_DIR / "active-run.json"
TASK_SERVICE = WORKSPACE / "scripts" / "owl-task-service.py"
VENDOR_DIR = WORKSPACE / "web" / "vendor"
OBSIDIAN_WORK = Path.home() / "Documents" / "Obsidian" / "Work"
OPENCLAW_OBSIDIAN_WORK = OPENCLAW_ROOT / "workspace" / "Obsidian" / "Work"
TZ = dt.timezone(dt.timedelta(hours=8))
TERMINAL_EVENTS = {"run_completed", "run_failed"}
PRIORITY_WEIGHTS = {"P0": 60, "P1": 25, "P2": 10, "P3": 5}


def now() -> dt.datetime:
    return dt.datetime.now(TZ).replace(microsecond=0)


def parse_time(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=TZ)
    return parsed.astimezone(TZ)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def read_events(date: str) -> list[dict[str, Any]]:
    path = RUNS_DIR / f"{date}.jsonl"
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            events.append({"event": "parse_error", "raw": line, "ts": f"{date}T00:00:00+08:00"})
    return events


def available_dates(limit: int | None = None) -> list[str]:
    dates = sorted(path.stem for path in RUNS_DIR.glob("*.jsonl"))
    return dates[-limit:] if limit else dates


def group_runs(events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    runs: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        run_id = event.get("run_id")
        if run_id:
            runs.setdefault(run_id, []).append(event)
    return runs


def summarize_run(run_id: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    start = next((e for e in events if e.get("event") == "run_started"), {})
    terminal = next((e for e in reversed(events) if e.get("event") in TERMINAL_EVENTS), {})
    progress = [e for e in events if e.get("event") == "progress"]
    artifacts = [e for e in events if e.get("event") == "artifact_added"]
    issues = [e for e in events if e.get("event") == "issue_added"]
    repaired = [e for e in events if e.get("event") == "delivery_repaired"]
    last_event = events[-1] if events else {}
    started = parse_time(start.get("ts"))
    ended = parse_time(terminal.get("ts"))
    last_at = parse_time(last_event.get("ts"))
    duration_minutes = int((ended - started).total_seconds() // 60) if started and ended else None
    idle_minutes = int((now() - (last_at or started)).total_seconds() // 60) if started and not terminal else None
    research = next((e.get("path") for e in artifacts if e.get("artifact_type") == "research"), "n/a")
    tools = sorted({e.get("tool") for e in progress if e.get("tool")})
    targets = sorted({e.get("target") for e in progress if e.get("target")})
    return {
        "run_id": run_id,
        "task_id": start.get("task_id"),
        "task_title": start.get("task_title"),
        "agent": start.get("agent"),
        "start": start.get("ts"),
        "end": terminal.get("ts"),
        "status": terminal.get("status") or ("running" if start else "unknown"),
        "duration_minutes": duration_minutes,
        "idle_minutes": idle_minutes,
        "last_event": last_event.get("event"),
        "last_event_at": last_event.get("ts"),
        "progress_count": len(progress),
        "issue_count": len(issues),
        "repair_count": len(repaired),
        "tools": tools,
        "targets": targets,
        "research": research,
        "summary": terminal.get("summary") or terminal.get("reason"),
    }


def day_summary(date: str, include_runs: bool = False) -> dict[str, Any]:
    runs = [summarize_run(run_id, events) for run_id, events in group_runs(read_events(date)).items()]
    runs.sort(key=lambda item: item.get("start") or "")
    terminal = [run for run in runs if run["status"] not in {"running", "unknown"}]
    passed = [run for run in terminal if run["status"] == "pass"]
    failed = [run for run in terminal if run["status"] not in {"pass", "skipped"}]
    durations = [run["duration_minutes"] for run in terminal if run["duration_minutes"] is not None]
    tools = sorted({tool for run in runs for tool in run["tools"]})
    research_count = sum(1 for run in runs if run["research"] != "n/a")
    result = {
        "date": date,
        "run_count": len(runs),
        "completed_count": len(terminal),
        "pass_count": len(passed),
        "fail_count": len(failed),
        "running_count": sum(1 for run in runs if run["status"] == "running"),
        "issue_count": sum(run["issue_count"] for run in runs),
        "repair_count": sum(run["repair_count"] for run in runs),
        "research_count": research_count,
        "avg_duration_minutes": round(sum(durations) / len(durations), 1) if durations else 0,
        "tools": tools,
    }
    if include_runs:
        result["runs"] = runs
    return result


def is_due_task(task: dict[str, Any], ts: dt.datetime) -> bool:
    if task.get("status") in {"paused", "broken", "disabled"}:
        return False
    due = parse_time(task.get("next_due"))
    return due is None or due <= ts


def task_dispatch_state(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    ts = now()
    candidates = [
        task for task in tasks
        if task.get("agent", "owl") == "owl" and task.get("status") not in {"paused", "broken", "disabled"}
    ]
    ready = [task for task in candidates if is_due_task(task, ts)]
    starved = [task for task in ready if int(task.get("skipped_cycles") or 0) >= 5]

    def compact(task: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": task.get("id"),
            "title": task.get("title"),
            "priority": task.get("priority"),
            "status": task.get("status"),
            "next_due": task.get("next_due"),
            "last_run": task.get("last_run"),
            "skipped_cycles": int(task.get("skipped_cycles") or 0),
            "value_score": task.get("value_score"),
        }

    return {
        "candidate_count": len(candidates),
        "ready_count": len(ready),
        "starved_count": len(starved),
        "ready_tasks": sorted(
            [compact(task) for task in ready],
            key=lambda item: (-item["skipped_cycles"], item.get("next_due") or "", item.get("id") or ""),
        ),
        "starved_tasks": sorted(
            [compact(task) for task in starved],
            key=lambda item: (-item["skipped_cycles"], item.get("next_due") or "", item.get("id") or ""),
        ),
    }


def night_coverage_for_dates(dates: list[str]) -> dict[str, Any]:
    if not dates:
        return {"slots": [], "missing_count": 0, "filled_count": 0, "expected_count": 0}
    latest = dates[-1]
    previous = (parse_time(f"{latest}T00:00:00+08:00") - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    by_date = {date: day_summary(date, include_runs=True) for date in {previous, latest}}
    expected = [(previous, "22"), (previous, "23")] + [(latest, f"{hour:02d}") for hour in range(0, 8)]
    run_by_slot: dict[tuple[str, str], dict[str, Any]] = {}
    for date_label in {previous, latest}:
        for run in by_date.get(date_label, {}).get("runs", []):
            start = run.get("start") or ""
            if len(start) >= 13:
                run_by_slot[(date_label, start[11:13])] = run
    slots = []
    for date_label, hour in expected:
        run = run_by_slot.get((date_label, hour))
        slots.append(
            {
                "date": date_label,
                "hour": hour,
                "status": "filled" if run else "missing",
                "task_id": run.get("task_id") if run else None,
                "task_title": run.get("task_title") if run else None,
                "run_status": run.get("status") if run else None,
            }
        )
    return {
        "slots": slots,
        "missing_count": sum(1 for slot in slots if slot["status"] == "missing"),
        "filled_count": sum(1 for slot in slots if slot["status"] == "filled"),
        "expected_count": len(slots),
    }


def runs_window(days: int) -> list[dict[str, Any]]:
    dates = available_dates(days)
    all_runs = []
    for date in dates:
        for run in day_summary(date, include_runs=True)["runs"]:
            all_runs.append({**run, "date": date})
    all_runs.sort(key=lambda item: item.get("start") or "", reverse=True)
    return all_runs


def timeline_run(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": run.get("run_id"),
        "task_id": run.get("task_id"),
        "task_title": run.get("task_title"),
        "start": run.get("start"),
        "end": run.get("end"),
        "status": run.get("status"),
        "duration_minutes": run.get("duration_minutes"),
        "issue_count": run.get("issue_count"),
        "tools": run.get("tools") or [],
        "research": run.get("research"),
    }


def paginated_runs(days: int, offset: int = 0, limit: int = 30, task_id: str | None = None, status: str | None = None, detail: bool = False) -> dict[str, Any]:
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    runs = runs_window(days)
    if task_id:
        runs = [run for run in runs if run.get("task_id") == task_id]
    if status:
        runs = [run for run in runs if run.get("status") == status]
    raw_page = runs[offset:offset + limit]
    page = raw_page if detail else [timeline_run(run) for run in raw_page]
    return {
        "ok": True,
        "days": days,
        "offset": offset,
        "limit": limit,
        "total": len(runs),
        "has_more": offset + limit < len(runs),
        "runs": page,
    }


def chart_run_sample(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": run.get("run_id"),
        "task_id": run.get("task_id"),
        "task_title": run.get("task_title"),
        "start": run.get("start"),
        "status": run.get("status"),
        "duration_minutes": run.get("duration_minutes"),
        "issue_count": run.get("issue_count"),
    }


def resolve_markdown_path(stored_path: str | None) -> Path | None:
    if not stored_path or stored_path == "n/a":
        return None
    raw = Path(stored_path)
    candidates = [raw] if raw.is_absolute() else [
        WORKSPACE / raw,
        OPENCLAW_ROOT / "workspace" / raw,
        Path.home() / raw,
        Path.home() / "Documents" / raw,
    ]
    allowed_roots = [WORKSPACE.resolve(), OPENCLAW_OBSIDIAN_WORK.resolve(), OBSIDIAN_WORK.resolve()]
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved.suffix.lower() != ".md" or not resolved.exists() or not resolved.is_file():
            continue
        if any(resolved.is_relative_to(root) for root in allowed_roots):
            return resolved
    return None


def find_run(run_id: str) -> dict[str, Any] | None:
    for date in reversed(available_dates()):
        for run in day_summary(date, include_runs=True).get("runs", []):
            if run.get("run_id") == run_id:
                return {**run, "date": date}
    return None


def run_detail(run_id: str) -> dict[str, Any]:
    run = find_run(run_id)
    if not run:
        return {"ok": False, "error": "run-not-found", "run_id": run_id}
    markdown_path = resolve_markdown_path(run.get("research"))
    markdown = ""
    if markdown_path:
        markdown = markdown_path.read_text(encoding="utf-8", errors="replace")
        if len(markdown) > 240_000:
            markdown = markdown[:240_000] + "\n\n<!-- truncated by dashboard -->"
    return {
        "ok": True,
        "run": timeline_run(run),
        "summary": run.get("summary"),
        "research": run.get("research"),
        "markdown": markdown,
        "markdown_found": markdown_path is not None,
    }


def task_action(payload: dict[str, Any]) -> dict[str, Any]:
    task_id = str(payload.get("task_id") or "").strip()
    action = str(payload.get("action") or "").strip()
    if not task_id:
        return {"ok": False, "error": "missing-task-id"}
    if action == "priority":
        priority = str(payload.get("priority") or "").strip()
        if priority not in PRIORITY_WEIGHTS:
            return {"ok": False, "error": "invalid-priority", "allowed": sorted(PRIORITY_WEIGHTS)}
        patch = {"priority": priority, "weight": PRIORITY_WEIGHTS[priority]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=True, encoding="utf-8") as tmp:
            json.dump(patch, tmp, ensure_ascii=False)
            tmp.flush()
            result = subprocess.run(
                ["python3", str(TASK_SERVICE), "task-update", "--task-id", task_id, "--file", tmp.name],
                cwd=str(WORKSPACE),
                text=True,
                capture_output=True,
                timeout=20,
                check=False,
            )
    elif action in {"pause", "resume"}:
        status = "paused" if action == "pause" else "ready"
        cmd = [
            "python3",
            str(TASK_SERVICE),
            "task-status",
            "--task-id",
            task_id,
            "--status",
            status,
            "--reason",
            f"dashboard {action}",
        ]
        if action == "resume":
            cmd.append("--due-now")
        result = subprocess.run(cmd, cwd=str(WORKSPACE), text=True, capture_output=True, timeout=20, check=False)
    else:
        return {"ok": False, "error": "invalid-action", "allowed": ["priority", "pause", "resume"]}
    try:
        parsed = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        parsed = {"ok": False, "error": "invalid-task-service-json", "stdout": result.stdout}
    if result.returncode != 0:
        parsed.setdefault("ok", False)
        parsed.setdefault("error", "task-service-failed")
        parsed["stderr"] = result.stderr[-2000:]
    return parsed


def replace_note(notes: list[Any], prefix: str, value: str) -> list[str]:
    rendered = f"{prefix}{value}"
    output = [str(note) for note in notes if not str(note).startswith(prefix)]
    output.append(rendered)
    return output


def run_task_update(task_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=True, encoding="utf-8") as tmp:
        json.dump(patch, tmp, ensure_ascii=False)
        tmp.flush()
        result = subprocess.run(
            ["python3", str(TASK_SERVICE), "task-update", "--task-id", task_id, "--file", tmp.name],
            cwd=str(WORKSPACE),
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
    try:
        parsed = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        parsed = {"ok": False, "error": "invalid-task-service-json", "stdout": result.stdout}
    if result.returncode != 0:
        parsed.setdefault("ok", False)
        parsed.setdefault("error", "task-service-failed")
        parsed["stderr"] = result.stderr[-2000:]
    return parsed


def current_focus_settings() -> dict[str, Any]:
    tasks = read_json(TASKS_FILE, {"tasks": []}).get("tasks", [])
    by_id = {task.get("id"): task for task in tasks}
    company_task = by_id.get("megacap-equities-3day-forecast") or {}
    finance_task = by_id.get("finance-market-china-sectors") or {}

    def note_value(task: dict[str, Any], prefix: str, fallback: str) -> str:
        for note in task.get("notes") or []:
            raw = str(note)
            if raw.startswith(prefix):
                return raw[len(prefix):].strip()
        return fallback

    return {
        "ok": True,
        "companies": note_value(company_task, "focus-companies:", "小米集团 1810.HK\nApple AAPL\nNVIDIA NVDA\nAlphabet GOOGL/GOOG"),
        "focus_modules": note_value(finance_task, "focus-modules:", "医药\n消费\n半导体\n新能源"),
        "company_task": "megacap-equities-3day-forecast",
        "finance_task": "finance-market-china-sectors",
    }


def save_focus_settings(payload: dict[str, Any]) -> dict[str, Any]:
    companies = "\n".join(line.strip() for line in str(payload.get("companies") or "").replace(",", "\n").splitlines() if line.strip())
    focus_modules = "\n".join(line.strip() for line in str(payload.get("focus_modules") or "").replace(",", "\n").splitlines() if line.strip())
    if not companies and not focus_modules:
        return {"ok": False, "error": "empty-focus-settings"}
    tasks = read_json(TASKS_FILE, {"tasks": []}).get("tasks", [])
    by_id = {task.get("id"): task for task in tasks}
    results: dict[str, Any] = {"ok": True, "updated": []}
    if companies:
        task = by_id.get("megacap-equities-3day-forecast")
        if not task:
            return {"ok": False, "error": "missing-megacap-task"}
        notes = replace_note(task.get("notes") or [], "focus-companies:", companies)
        result = run_task_update("megacap-equities-3day-forecast", {"notes": notes})
        results["updated"].append({"task_id": "megacap-equities-3day-forecast", "ok": result.get("ok"), "result": result})
        if not result.get("ok"):
            results["ok"] = False
    if focus_modules:
        task = by_id.get("finance-market-china-sectors")
        if not task:
            return {"ok": False, "error": "missing-finance-task"}
        notes = replace_note(task.get("notes") or [], "focus-modules:", focus_modules)
        result = run_task_update("finance-market-china-sectors", {"notes": notes})
        results["updated"].append({"task_id": "finance-market-china-sectors", "ok": result.get("ok"), "result": result})
        if not result.get("ok"):
            results["ok"] = False
    results["settings"] = current_focus_settings()
    return results


def build_grid_data(all_runs: list[dict[str, Any]], max_tasks: int = 20, max_builds: int = 8) -> list[dict[str, Any]]:
    by_task: dict[str, dict[str, Any]] = {}
    for run in all_runs:
        task_id = run.get("task_id") or "unknown"
        row = by_task.setdefault(
            task_id,
            {
                "task_id": task_id,
                "task_title": run.get("task_title") or task_id,
                "latest_start": run.get("start") or "",
                "builds": [],
                "fail": 0,
                "issues": 0,
            },
        )
        if (run.get("start") or "") > (row.get("latest_start") or ""):
            row["latest_start"] = run.get("start") or ""
            row["task_title"] = run.get("task_title") or row["task_title"]
        if run.get("status") not in {"pass", "running", "unknown", "skipped"}:
            row["fail"] += 1
        row["issues"] += int(run.get("issue_count") or 0)
        if len(row["builds"]) < max_builds:
            row["builds"].append(
                {
                    "run_id": run.get("run_id"),
                    "status": run.get("status"),
                    "start": run.get("start"),
                    "duration_minutes": run.get("duration_minutes"),
                    "issue_count": run.get("issue_count"),
                }
            )
    rows = sorted(
        by_task.values(),
        key=lambda item: (-int(item.get("fail") or 0), -int(item.get("issues") or 0), item.get("task_id") or ""),
    )
    return rows[:max_tasks]


def schedule_board_data(all_runs: list[dict[str, Any]], dates: list[str], max_nights: int = 30) -> dict[str, Any]:
    nights = dates[-max_nights:]
    slot_hours = ["22", "23"] + [f"{hour:02d}" for hour in range(0, 8)]
    cells: dict[str, dict[str, list[dict[str, Any]]]] = {
        night: {hour: [] for hour in slot_hours}
        for night in nights
    }
    for run in all_runs:
        started = parse_time(run.get("start"))
        if not started:
            continue
        hour = f"{started.hour:02d}"
        if started.hour >= 22:
            night = (started + dt.timedelta(days=1)).strftime("%Y-%m-%d")
        elif started.hour < 8:
            night = started.strftime("%Y-%m-%d")
        else:
            continue
        if night not in cells or hour not in cells[night]:
            continue
        cells[night][hour].append(
            {
                "run_id": run.get("run_id"),
                "task_id": run.get("task_id"),
                "task_title": run.get("task_title"),
                "status": run.get("status"),
                "start": run.get("start"),
                "duration_minutes": run.get("duration_minutes"),
                "issue_count": run.get("issue_count"),
                "research": run.get("research"),
            }
        )
    return {
        "nights": nights,
        "slots": slot_hours,
        "cells": cells,
    }


def dashboard_data(days: int) -> dict[str, Any]:
    dates = available_dates(days)
    daily = [day_summary(date, include_runs=False) for date in dates]
    all_runs = runs_window(days)
    schedule_dates = available_dates(days)
    schedule_runs = runs_window(days)
    tasks = read_json(TASKS_FILE, {"tasks": []}).get("tasks", [])
    active = read_json(ACTIVE_FILE, None)
    by_status: dict[str, int] = {}
    by_task: dict[str, dict[str, Any]] = {}
    for run in all_runs:
        by_status[run["status"]] = by_status.get(run["status"], 0) + 1
        task_id = run.get("task_id") or "unknown"
        item = by_task.setdefault(task_id, {"task_id": task_id, "task_title": run.get("task_title"), "runs": 0, "pass": 0, "fail": 0, "issues": 0, "avg_duration_minutes": 0, "_durations": []})
        item["runs"] += 1
        item["issues"] += run["issue_count"]
        if run["status"] == "pass":
            item["pass"] += 1
        elif run["status"] not in {"running", "unknown", "skipped"}:
            item["fail"] += 1
        if run["duration_minutes"] is not None:
            item["_durations"].append(run["duration_minutes"])
    for item in by_task.values():
        durations = item.pop("_durations")
        item["avg_duration_minutes"] = round(sum(durations) / len(durations), 1) if durations else 0
        item["pass_rate"] = round(item["pass"] / item["runs"] * 100, 1) if item["runs"] else 0
    return {
        "generated_at": now().isoformat(),
        "workspace": str(WORKSPACE),
        "days": days,
        "dates": dates,
        "daily": daily,
        "totals": {
            "runs": len(all_runs),
            "completed": sum(day["completed_count"] for day in daily),
            "pass": sum(day["pass_count"] for day in daily),
            "fail": sum(day["fail_count"] for day in daily),
            "running": sum(day["running_count"] for day in daily),
            "issues": sum(day["issue_count"] for day in daily),
            "repairs": sum(day["repair_count"] for day in daily),
            "research": sum(day["research_count"] for day in daily),
        },
        "by_status": by_status,
        "by_task": sorted(by_task.values(), key=lambda item: (-item["fail"], -item["issues"], item["task_id"])),
        "duration_samples": [chart_run_sample(run) for run in all_runs if run.get("duration_minutes") is not None][:40],
        "schedule_board": schedule_board_data(schedule_runs, schedule_dates, max_nights=days),
        "dispatch": task_dispatch_state(tasks),
        "night_coverage": night_coverage_for_dates(dates),
        "active_run": active,
    }


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def pwa_manifest() -> dict[str, Any]:
    return {
        "name": "Owl Task Analytics",
        "short_name": "Owl",
        "description": "Owl task-service analytics and research dashboard",
        "start_url": "/?source=pwa",
        "scope": "/",
        "display": "standalone",
        "display_override": ["window-controls-overlay", "standalone", "browser"],
        "background_color": "#07111f",
        "theme_color": "#07111f",
        "orientation": "portrait",
        "icons": [
            {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"},
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
        "shortcuts": [
            {"name": "Dashboard", "url": "/", "description": "Open Owl dashboard"},
            {"name": "Health", "url": "/api/health", "description": "Check dashboard health"},
        ],
    }


def pwa_icon_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <radialGradient id="g" cx="35%" cy="20%" r="85%">
      <stop offset="0%" stop-color="#56ccf2"/>
      <stop offset="55%" stop-color="#0d1b2f"/>
      <stop offset="100%" stop-color="#07111f"/>
    </radialGradient>
    <filter id="glow"><feGaussianBlur stdDeviation="6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <rect width="512" height="512" rx="112" fill="url(#g)"/>
  <path d="M128 278c0-86 53-148 128-148s128 62 128 148c0 67-51 116-128 116s-128-49-128-116Z" fill="#081525" stroke="#56ccf2" stroke-width="18"/>
  <circle cx="206" cy="258" r="42" fill="#eaf6ff"/>
  <circle cx="306" cy="258" r="42" fill="#eaf6ff"/>
  <circle cx="218" cy="266" r="18" fill="#07111f"/>
  <circle cx="294" cy="266" r="18" fill="#07111f"/>
  <path d="M236 318h40l-20 28-20-28Z" fill="#36f5a2" filter="url(#glow)"/>
  <path d="M156 154l-34-58 78 30M356 154l34-58-78 30" fill="none" stroke="#36f5a2" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


def pwa_icon_png(size: int = 512) -> bytes:
    size = 192 if size <= 192 else 512
    pixels = bytearray()
    center = (size - 1) / 2
    for y in range(size):
        pixels.append(0)
        for x in range(size):
            nx = (x - center) / center
            ny = (y - center) / center
            r2 = nx * nx + ny * ny
            corner = max(abs(nx), abs(ny))
            bg = (
                max(7, int(7 + 55 * max(0, 1 - r2))),
                max(17, int(17 + 80 * max(0, 1 - r2))),
                max(31, int(31 + 115 * max(0, 1 - r2))),
                255,
            )
            # Rounded-square mask for a native-looking app icon.
            if corner > 0.93 and r2 > 1.55:
                rgba = (7, 17, 31, 255)
            else:
                rgba = bg
            # Owl head/body.
            body = ((x - center) / (size * 0.30)) ** 2 + ((y - size * 0.55) / (size * 0.26)) ** 2
            if body <= 1:
                rgba = (8, 21, 37, 255)
            # Neon outline approximation.
            if 0.95 < body <= 1.08:
                rgba = (86, 204, 242, 255)
            # Eyes.
            for ex in (size * 0.40, size * 0.60):
                eye = ((x - ex) / (size * 0.075)) ** 2 + ((y - size * 0.50) / (size * 0.075)) ** 2
                pupil = ((x - ex - size * 0.018) / (size * 0.032)) ** 2 + ((y - size * 0.515) / (size * 0.032)) ** 2
                if eye <= 1:
                    rgba = (234, 246, 255, 255)
                if pupil <= 1:
                    rgba = (7, 17, 31, 255)
            # Beak.
            if abs(x - center) < (size * 0.04) and size * 0.61 < y < size * 0.69:
                if y - size * 0.61 > abs(x - center) * 0.75:
                    rgba = (54, 245, 162, 255)
            pixels.extend(rgba)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = bytes(pixels)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def service_worker_js() -> str:
    return """const CACHE_NAME = "owl-task-dashboard-v12";
const APP_SHELL = ["/", "/manifest.webmanifest", "/icon.svg", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png", "/static/chart.umd.min.js"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
    return;
  }
  event.respondWith(
    fetch(event.request)
      .then(response => {
        const copy = response.clone();
        caches.open(CACHE_NAME).then(cache => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request).then(cached => cached || caches.match("/")))
  );
});"""


def chart_script() -> str:
    return r"""
  <script src="/static/chart.umd.min.js"></script>
  <script>
    const charts = {};
    let dashboardData = null;
    let selectedTaskId = "";
    let runOffset = 0;
    let runHasMore = false;
    const runLimit = 24;

    const colors = {
      pass: "#36f5a2",
      fail: "#ff477e",
      running: "#ffd166",
      issue: "#ff9f1c",
      research: "#56ccf2",
      muted: "#8aa0bc",
      grid: "rgba(108, 140, 190, .18)"
    };
    const DEFAULT_PREFS = {
      theme: "default",
      fontScale: 100,
      order: ["metrics", "schedule", "dispatch", "trend", "risk", "timeline", "daily", "quality"],
      hidden: {},
      collapsed: {}
    };

    function readPrefs() {
      try {
        return { ...DEFAULT_PREFS, ...(JSON.parse(localStorage.getItem("owlDashboardPrefs") || "{}")) };
      } catch {
        return { ...DEFAULT_PREFS };
      }
    }

    function writePrefs(prefs) {
      localStorage.setItem("owlDashboardPrefs", JSON.stringify(prefs));
    }

    function moduleElements() {
      return Array.from(document.querySelectorAll("[data-module]"));
    }

    function applyPrefs() {
      const prefs = readPrefs();
      document.body.classList.remove("theme-green", "theme-amber", "theme-ice");
      if (prefs.theme && prefs.theme !== "default") document.body.classList.add(`theme-${prefs.theme}`);
      document.documentElement.style.fontSize = `${prefs.fontScale || 100}%`;
      const main = document.querySelector("main");
      const byId = Object.fromEntries(moduleElements().map(el => [el.dataset.module, el]));
      for (const id of prefs.order || DEFAULT_PREFS.order) {
        if (byId[id]) main.appendChild(byId[id]);
      }
      for (const el of moduleElements()) {
        const id = el.dataset.module;
        el.classList.toggle("hidden-by-settings", !!prefs.hidden?.[id]);
        el.classList.toggle("collapsed", !!prefs.collapsed?.[id]);
      }
      renderSettingsPanel();
      setTimeout(() => {
        if (dashboardData) renderCharts();
      }, 0);
    }

    function updatePrefs(mutator) {
      const prefs = readPrefs();
      mutator(prefs);
      writePrefs(prefs);
      applyPrefs();
    }

    function renderSettingsPanel() {
      const prefs = readPrefs();
      const themeSelect = document.querySelector("#themeSelect");
      const fontScale = document.querySelector("#fontScale");
      const list = document.querySelector("#moduleSettingsList");
      if (!themeSelect || !fontScale || !list) return;
      themeSelect.value = prefs.theme || "default";
      fontScale.value = prefs.fontScale || 100;
      const modules = Object.fromEntries(moduleElements().map(el => [el.dataset.module, el.dataset.title || el.dataset.module]));
      const order = (prefs.order || DEFAULT_PREFS.order).filter(id => modules[id]);
      list.innerHTML = order.map((id, idx) => `
        <div class="module-setting" data-module-setting="${id}">
          <input type="checkbox" ${prefs.hidden?.[id] ? "" : "checked"} aria-label="Show ${escapeHtml(modules[id])}">
          <span>${escapeHtml(modules[id])}</span>
          <button type="button" data-dir="up" ${idx === 0 ? "disabled" : ""}>上移</button>
          <button type="button" data-dir="down" ${idx === order.length - 1 ? "disabled" : ""}>下移</button>
        </div>
      `).join("");
    }

    function initPreferences() {
      document.querySelector("#settingsOpen").addEventListener("click", () => {
        document.querySelector("#settingsPanel").classList.add("open");
        loadFocusSettings();
      });
      document.querySelector("#settingsClose").addEventListener("click", () => document.querySelector("#settingsPanel").classList.remove("open"));
      document.querySelector("#tasksOpen").addEventListener("click", () => {
        document.querySelector("#tasksPanel").classList.add("open");
        loadTasksPanel();
      });
      document.querySelector("#tasksClose").addEventListener("click", () => document.querySelector("#tasksPanel").classList.remove("open"));
      document.querySelector("#tasksRefresh").addEventListener("click", loadTasksPanel);
      document.querySelector("#tasksSearch").addEventListener("input", renderTasksPanel);
      document.querySelector("#tasksList").addEventListener("change", event => {
        const select = event.target.closest("select[data-task-priority]");
        if (!select) return;
        runTaskAction(select.dataset.taskPriority, { action: "priority", priority: select.value });
      });
      document.querySelector("#tasksList").addEventListener("click", event => {
        const button = event.target.closest("button[data-task-action]");
        if (!button) return;
        runTaskAction(button.dataset.taskId, { action: button.dataset.taskAction });
      });
      document.querySelector("#settingsReset").addEventListener("click", () => {
        localStorage.removeItem("owlDashboardPrefs");
        applyPrefs();
      });
      document.querySelector("#themeSelect").addEventListener("change", event => updatePrefs(prefs => { prefs.theme = event.target.value; }));
      document.querySelector("#fontScale").addEventListener("input", event => updatePrefs(prefs => { prefs.fontScale = Number(event.target.value); }));
      document.querySelector("#focusSave").addEventListener("click", saveFocusSettings);
      document.querySelector("#focusReload").addEventListener("click", loadFocusSettings);
      document.querySelectorAll("[data-tag-input]").forEach(input => {
        input.addEventListener("keydown", event => {
          if (event.key === "Enter" || event.key === ",") {
            event.preventDefault();
            addFocusTags(input.dataset.tagInput, input.value);
            input.value = "";
          }
        });
        input.addEventListener("paste", event => {
          const text = event.clipboardData?.getData("text") || "";
          if (/[,\n]/.test(text)) {
            event.preventDefault();
            addFocusTags(input.dataset.tagInput, text);
            input.value = "";
          }
        });
      });
      document.querySelectorAll("[data-tag-list]").forEach(list => {
        list.addEventListener("click", event => {
          const button = event.target.closest("[data-remove-tag]");
          if (!button) return;
          button.closest(".focus-tag")?.remove();
        });
      });
      document.querySelector("#moduleSettingsList").addEventListener("click", event => {
        const row = event.target.closest("[data-module-setting]");
        if (!row) return;
        const id = row.dataset.moduleSetting;
        if (event.target.matches("input[type='checkbox']")) {
          updatePrefs(prefs => {
            prefs.hidden = prefs.hidden || {};
            prefs.hidden[id] = !event.target.checked;
          });
        }
        if (event.target.matches("button[data-dir]")) {
          updatePrefs(prefs => {
            const order = (prefs.order || [...DEFAULT_PREFS.order]).filter(Boolean);
            const idx = order.indexOf(id);
            const next = event.target.dataset.dir === "up" ? idx - 1 : idx + 1;
            if (idx >= 0 && next >= 0 && next < order.length) {
              [order[idx], order[next]] = [order[next], order[idx]];
              prefs.order = order;
            }
          });
        }
      });
      document.querySelectorAll(".collapse-toggle").forEach(button => {
        button.addEventListener("click", () => {
          const module = button.closest("[data-module]");
          updatePrefs(prefs => {
            prefs.collapsed = prefs.collapsed || {};
            const id = module.dataset.module;
            prefs.collapsed[id] = !prefs.collapsed[id];
          });
        });
      });
      applyPrefs();
    }

    function splitFocusTags(value) {
      return String(value || "")
        .split(/[\n,，]+/)
        .map(item => item.trim())
        .filter(Boolean);
    }

    function renderFocusTags(kind, value) {
      const list = document.querySelector(`[data-tag-list="${kind}"]`);
      if (!list) return;
      const unique = Array.from(new Set(splitFocusTags(value)));
      list.innerHTML = unique.map(tag => `
        <span class="focus-tag">
          <span>${escapeHtml(tag)}</span>
          <button type="button" data-remove-tag aria-label="移除 ${escapeHtml(tag)}">×</button>
        </span>
      `).join("");
    }

    function addFocusTags(kind, value) {
      const list = document.querySelector(`[data-tag-list="${kind}"]`);
      const existing = Array.from(list?.querySelectorAll(".focus-tag span") || []).map(el => el.textContent.trim());
      renderFocusTags(kind, [...existing, ...splitFocusTags(value)].join("\n"));
    }

    function readFocusTags(kind) {
      return Array.from(document.querySelectorAll(`[data-tag-list="${kind}"] .focus-tag span`))
        .map(el => el.textContent.trim())
        .filter(Boolean)
        .join("\n");
    }

    async function loadFocusSettings() {
      const status = document.querySelector("#focusStatus");
      if (status) status.textContent = "正在读取关注配置...";
      try {
        const res = await fetch("/api/focus-settings", { cache: "no-store" });
        const payload = await res.json();
        if (!payload.ok) throw new Error(payload.error || "focus-load-failed");
        renderFocusTags("companies", payload.companies || "");
        renderFocusTags("modules", payload.focus_modules || "");
        document.querySelector('[data-tag-input="companies"]').value = "";
        document.querySelector('[data-tag-input="modules"]').value = "";
        if (status) status.textContent = "已加载";
      } catch (error) {
        if (status) status.textContent = `读取失败: ${error.message}`;
      }
    }

    async function saveFocusSettings() {
      const status = document.querySelector("#focusStatus");
      if (status) status.textContent = "正在保存...";
      try {
        const res = await fetch("/api/focus-settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            companies: readFocusTags("companies"),
            focus_modules: readFocusTags("modules")
          })
        });
        const payload = await res.json();
        if (!payload.ok) throw new Error(payload.error || "focus-save-failed");
        if (status) status.textContent = "已保存到 task-service";
        await loadTasksPanel();
      } catch (error) {
        if (status) status.textContent = `保存失败: ${error.message}`;
      }
    }

    async function loadTasksPanel() {
      const list = document.querySelector("#tasksList");
      list.innerHTML = `<div class="empty">正在加载任务...</div>`;
      try {
        const res = await fetch("/api/tasks", { cache: "no-store" });
        const payload = await res.json();
        window.owlTasks = payload.tasks || [];
        renderTasksPanel();
      } catch (error) {
        list.innerHTML = `<div class="chart-error" style="display:block">加载任务失败: ${escapeHtml(error.message)}</div>`;
      }
    }

    function renderTasksPanel() {
      const list = document.querySelector("#tasksList");
      const query = (document.querySelector("#tasksSearch")?.value || "").trim().toLowerCase();
      const tasks = (window.owlTasks || []).filter(task => {
        const haystack = `${task.id || ""} ${task.title || ""} ${task.status || ""} ${task.priority || ""}`.toLowerCase();
        return !query || haystack.includes(query);
      });
      if (!tasks.length) {
        list.innerHTML = `<div class="empty">没有匹配的任务。</div>`;
        return;
      }
      const renderTaskCard = task => {
        const status = task.status || "unknown";
        const paused = status === "paused" || status === "disabled";
        const options = ["P0", "P1", "P2", "P3"].map(priority => `<option value="${priority}" ${task.priority === priority ? "selected" : ""}>${priority}</option>`).join("");
        const schedule = task.schedule ? JSON.stringify(task.schedule) : "n/a";
        const skills = (task.skills || []).map(item => `<code>${escapeHtml(item)}</code>`).join(" ");
        const acceptance = (task.acceptance || []).map(item => `<li>${escapeHtml(item)}</li>`).join("");
        const sources = (task.sources || []).map(item => `<li>${escapeHtml(item)}</li>`).join("");
        const notes = (task.notes || []).slice(-5).map(item => `<li>${escapeHtml(item)}</li>`).join("");
        return `
          <article class="task-card ${escapeHtml(status)}" data-task-card="${escapeHtml(task.id || "")}">
            <div>
              <div class="task-title">${escapeHtml(task.title || task.id)}<small>${escapeHtml(task.id || "")}</small></div>
              <div class="task-meta">
                <span>${escapeHtml(status)}</span>
                <span>${escapeHtml(task.priority || "-")}</span>
                <span>weight ${escapeHtml(task.weight ?? "-")}</span>
                <span>skip ${escapeHtml(task.skipped_cycles ?? 0)}</span>
                <span>next ${escapeHtml((task.next_due || "n/a").replace("T", " ").slice(0, 16))}</span>
              </div>
              <details class="task-details">
                <summary>任务详情</summary>
                <div class="task-detail-grid">
                  <div><b>描述</b><p>${escapeHtml(task.description || "无描述")}</p></div>
                  <div><b>调度</b><code>${escapeHtml(schedule)}</code></div>
                  <div><b>最近执行</b><code>${escapeHtml((task.last_run || "n/a").replace("T", " ").slice(0, 16))}</code></div>
                  <div><b>下次到期</b><code>${escapeHtml((task.next_due || "n/a").replace("T", " ").slice(0, 16))}</code></div>
                  <div><b>Skills</b><p>${skills || "n/a"}</p></div>
                  <div><b>验收标准</b><ul>${acceptance || "<li>n/a</li>"}</ul></div>
                  <div><b>数据源</b><ul>${sources || "<li>n/a</li>"}</ul></div>
                  <div><b>最近备注</b><ul>${notes || "<li>n/a</li>"}</ul></div>
                </div>
              </details>
              <div class="task-action-status" data-task-status="${escapeHtml(task.id || "")}"></div>
            </div>
            <div class="task-actions">
              <select data-task-priority="${escapeHtml(task.id || "")}" aria-label="Priority for ${escapeHtml(task.title || task.id)}">${options}</select>
              <button type="button" data-task-id="${escapeHtml(task.id || "")}" data-task-action="${paused ? "resume" : "pause"}">${paused ? "开启" : "暂停"}</button>
            </div>
          </article>
        `;
      };
      const closed = tasks.filter(task => ["paused", "disabled"].includes(task.status || ""));
      const active = tasks.filter(task => !["paused", "disabled"].includes(task.status || ""));
      const renderGroup = (title, items, tone) => items.length ? `
        <section class="task-group ${tone}">
          <div class="task-group-head"><h3>${title}</h3><span>${items.length}</span></div>
          <div class="task-group-list">${items.map(renderTaskCard).join("")}</div>
        </section>
      ` : "";
      list.innerHTML = [
        renderGroup("开启中的任务", active, "active"),
        renderGroup("已关闭 / 暂停的任务", closed, "closed")
      ].join("") || `<div class="empty">没有匹配的任务。</div>`;
    }

    async function runTaskAction(taskId, payload) {
      const status = document.querySelector(`[data-task-status="${CSS.escape(taskId)}"]`);
      if (status) status.textContent = "更新中...";
      try {
        const res = await fetch("/api/task-action", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ task_id: taskId, ...payload })
        });
        const result = await res.json();
        if (!result.ok) throw new Error(result.error || "task-action-failed");
        if (status) status.textContent = "已更新";
        await loadTasksPanel();
        await loadDashboard();
      } catch (error) {
        if (status) status.textContent = `失败: ${error.message}`;
      }
    }

    function destroyChart(id) {
      if (charts[id]) {
        charts[id].destroy();
        delete charts[id];
      }
    }

    function chartOptions(extra = {}) {
      return {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { labels: { color: colors.muted, usePointStyle: true } },
          tooltip: { backgroundColor: "#15120d", titleColor: "#fffaf0", bodyColor: "#fffaf0", padding: 12 }
        },
        scales: {
          x: { ticks: { color: colors.muted }, grid: { color: colors.grid } },
          y: { ticks: { color: colors.muted }, grid: { color: colors.grid }, beginAtZero: true }
        },
        ...extra
      };
    }

    async function loadDashboard() {
      const days = document.querySelector("#daysSelect").value;
      const res = await fetch(`/api/summary?days=${days}`, { cache: "no-store" });
      dashboardData = await res.json();
      selectedTaskId = "";
      runOffset = 0;
      renderTaskFilter();
      renderScheduleBoard();
      renderCharts();
      await loadRuns(true);
      document.querySelector("#generatedAt").textContent = dashboardData.generated_at;
    }

    function showChartError(message) {
      for (const id of ["trendChartError", "statusChartError", "taskRiskChartError"]) {
        const el = document.querySelector(`#${id}`);
        if (el) {
          el.textContent = message;
          el.style.display = "block";
        }
      }
    }

    function renderTaskFilter() {
      const select = document.querySelector("#taskFilter");
      select.innerHTML = "<option value=''>All tasks</option>";
      for (const task of dashboardData.by_task) {
        const option = document.createElement("option");
        option.value = task.task_id;
        option.textContent = `${task.task_title || task.task_id} (${task.runs})`;
        select.appendChild(option);
      }
    }

    function renderCharts() {
      if (!window.Chart) {
        showChartError("Chart.js 加载失败。请检查 /static/chart.umd.min.js 是否可访问。");
        return;
      }
      const labels = dashboardData.daily.map(day => day.date.slice(5));
      destroyChart("trendChart");
      charts.trendChart = new Chart(document.querySelector("#trendChart"), {
        type: "bar",
        data: {
          labels,
          datasets: [
            { type: "bar", label: "Pass", data: dashboardData.daily.map(day => day.pass_count), backgroundColor: colors.pass, borderRadius: 8 },
            { type: "bar", label: "Fail", data: dashboardData.daily.map(day => day.fail_count), backgroundColor: colors.fail, borderRadius: 8 },
            { type: "line", label: "Issues", data: dashboardData.daily.map(day => day.issue_count), borderColor: colors.issue, backgroundColor: colors.issue, tension: .35, pointRadius: 4, yAxisID: "y" },
            { type: "line", label: "Avg duration", data: dashboardData.daily.map(day => day.avg_duration_minutes), borderColor: colors.research, backgroundColor: colors.research, tension: .35, pointRadius: 4, yAxisID: "duration" }
          ]
        },
        options: chartOptions({
          scales: {
            x: { stacked: true, ticks: { color: colors.muted }, grid: { color: colors.grid } },
            y: { stacked: true, beginAtZero: true, ticks: { color: colors.muted }, grid: { color: colors.grid } },
            duration: { position: "right", beginAtZero: true, ticks: { color: colors.research }, grid: { drawOnChartArea: false } }
          }
        })
      });

      destroyChart("statusChart");
      charts.statusChart = new Chart(document.querySelector("#statusChart"), {
        type: "doughnut",
        data: {
          labels: ["Pass", "Fail", "Running"],
          datasets: [{ data: [dashboardData.totals.pass, dashboardData.totals.fail, dashboardData.totals.running], backgroundColor: [colors.pass, colors.fail, colors.running], borderColor: "#fffaf0", borderWidth: 4 }]
        },
        options: chartOptions({ cutout: "68%", scales: {} })
      });

      const taskRows = dashboardData.by_task.slice(0, 12).reverse();
      destroyChart("taskRiskChart");
      charts.taskRiskChart = new Chart(document.querySelector("#taskRiskChart"), {
        type: "bar",
        data: {
          labels: taskRows.map(task => task.task_id),
          datasets: [
            { label: "Fails x3", data: taskRows.map(task => task.fail * 3), backgroundColor: colors.fail, borderRadius: 8 },
            { label: "Issues", data: taskRows.map(task => task.issues), backgroundColor: colors.issue, borderRadius: 8 }
          ]
        },
        options: chartOptions({
          indexAxis: "y",
          scales: {
            x: { stacked: true, beginAtZero: true, ticks: { color: colors.muted }, grid: { color: colors.grid } },
            y: { stacked: true, ticks: { color: colors.muted }, grid: { display: false } }
          },
          onClick: (_, elements) => {
            if (!elements.length) return;
            const idx = elements[0].index;
            selectedTaskId = taskRows[idx].task_id;
            document.querySelector("#taskFilter").value = selectedTaskId;
            runOffset = 0;
            loadRuns(true);
          }
        })
      });

      const runs = (dashboardData.duration_samples || []).filter(run => !selectedTaskId || run.task_id === selectedTaskId).filter(run => run.duration_minutes !== null);
      destroyChart("durationChart");
      charts.durationChart = new Chart(document.querySelector("#durationChart"), {
        type: "scatter",
        data: {
          datasets: [{
            label: selectedTaskId ? `Duration: ${selectedTaskId}` : "Duration vs Issues",
            data: runs.map((run, idx) => ({ x: idx + 1, y: run.duration_minutes, r: 4 + run.issue_count * 2, task: run.task_title, status: run.status, issues: run.issue_count })),
            pointRadius: runs.map(run => 4 + run.issue_count * 2),
            backgroundColor: runs.map(run => run.status === "pass" ? colors.pass : colors.fail)
          }]
        },
        options: chartOptions({
          plugins: {
            legend: { labels: { color: colors.muted, usePointStyle: true } },
            tooltip: { callbacks: { label: ctx => `${ctx.raw.task}: ${ctx.raw.y}m, issues ${ctx.raw.issues}, ${ctx.raw.status}` } }
          }
        })
      });
    }

    function buildClass(status) {
      if (status === "pass") return "pass";
      if (status === "running") return "running";
      if (status === "skipped") return "skipped";
      return "fail";
    }

    function buildLabel(build) {
      const time = (build.start || "").slice(5, 16).replace("T", " ");
      const duration = build.duration_minutes === null || build.duration_minutes === undefined ? "-" : `${build.duration_minutes}m`;
      return `${time} · ${duration}`;
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
      })[char]);
    }

    function markdownToHtml(markdown) {
      const lines = String(markdown || "").replace(/\r\n/g, "\n").split("\n");
      const out = [];
      let inCode = false;
      let codeLang = "";
      let code = [];
      let list = [];
      let table = [];
      const flushList = () => {
        if (!list.length) return;
        out.push(`<ul>${list.map(item => `<li>${inlineMarkdown(item)}</li>`).join("")}</ul>`);
        list = [];
      };
      const flushTable = () => {
        if (table.length < 2) {
          table.forEach(row => out.push(`<p>${inlineMarkdown(row)}</p>`));
          table = [];
          return;
        }
        const rows = table.map(row => row.trim().replace(/^\||\|$/g, "").split("|").map(cell => inlineMarkdown(cell.trim())));
        const separator = rows[1].every(cell => /^:?-{3,}:?$/.test(cell.replace(/<[^>]+>/g, "")));
        if (!separator) {
          table.forEach(row => out.push(`<p>${inlineMarkdown(row)}</p>`));
          table = [];
          return;
        }
        out.push(`<div class="md-table-wrap"><table><thead><tr>${rows[0].map(cell => `<th>${cell}</th>`).join("")}</tr></thead><tbody>${rows.slice(2).map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
        table = [];
      };
      for (const line of lines) {
        if (line.startsWith("```")) {
          flushList(); flushTable();
          if (inCode) {
            const rawCode = code.join("\n");
            if (codeLang.toLowerCase() === "chartsview") {
              out.push(`<div class="chartsview-block" data-chart="${escapeHtml(rawCode)}"><div class="chartsview-canvas"><canvas></canvas></div><details><summary>ChartsView source</summary><pre><code>${escapeHtml(rawCode)}</code></pre></details></div>`);
            } else {
              out.push(`<pre><code>${escapeHtml(rawCode)}</code></pre>`);
            }
            code = [];
            codeLang = "";
            inCode = false;
          } else {
            inCode = true;
            codeLang = line.replace(/^```/, "").trim().split(/\s+/)[0] || "";
          }
          continue;
        }
        if (inCode) {
          code.push(line);
          continue;
        }
        if (/^\s*\|.*\|\s*$/.test(line)) {
          flushList();
          table.push(line);
          continue;
        }
        flushTable();
        if (!line.trim()) {
          flushList();
          continue;
        }
        const heading = /^(#{1,4})\s+(.+)$/.exec(line);
        if (heading) {
          flushList();
          const level = heading[1].length;
          out.push(`<h${level}>${inlineMarkdown(heading[2])}</h${level}>`);
          continue;
        }
        const bullet = /^\s*[-*]\s+(.+)$/.exec(line);
        if (bullet) {
          list.push(bullet[1]);
          continue;
        }
        const quote = /^>\s?(.+)$/.exec(line);
        if (quote) {
          flushList();
          out.push(`<blockquote>${inlineMarkdown(quote[1])}</blockquote>`);
          continue;
        }
        flushList();
        out.push(`<p>${inlineMarkdown(line)}</p>`);
      }
      flushList(); flushTable();
      if (inCode) out.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
      return out.join("\n");
    }

    function parseChartsViewValue(raw) {
      const value = String(raw || "").trim();
      if (/^["'].*["']$/.test(value)) return value.slice(1, -1);
      if (/^-?\d+(\.\d+)?$/.test(value)) return Number(value);
      if (value === "true") return true;
      if (value === "false") return false;
      return value;
    }

    function parseChartsViewBlock(raw) {
      const lines = String(raw || "").split("\n");
      const result = { type: "bar", data: [], options: {} };
      let section = "";
      let current = null;
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith("#")) continue;
        const root = /^([A-Za-z0-9_ -]+):\s*(.*)$/.exec(trimmed);
        if (root && !line.startsWith(" ")) {
          const key = root[1].trim();
          const value = root[2].trim();
          section = key;
          if (key === "type") result.type = value || "bar";
          continue;
        }
        if (section === "data") {
          const item = /^-\s*([^:]+):\s*(.*)$/.exec(trimmed);
          if (item) {
            current = {};
            result.data.push(current);
            current[item[1].trim().replace(/^["']|["']$/g, "")] = parseChartsViewValue(item[2]);
            continue;
          }
          const pair = /^([^:]+):\s*(.*)$/.exec(trimmed);
          if (pair && current) {
            current[pair[1].trim().replace(/^["']|["']$/g, "")] = parseChartsViewValue(pair[2]);
          }
        } else if (section === "options") {
          const pair = /^([^:]+):\s*(.*)$/.exec(trimmed);
          if (pair && pair[2].trim()) {
            result.options[pair[1].trim()] = parseChartsViewValue(pair[2]);
          }
        }
      }
      return result;
    }

    function renderMarkdownCharts(root) {
      if (!window.Chart) return;
      root.querySelectorAll(".chartsview-block").forEach((block, index) => {
        const source = block.dataset.chart || "";
        const canvas = block.querySelector("canvas");
        try {
          const spec = parseChartsViewBlock(source);
          const rows = Array.isArray(spec.data) ? spec.data : [];
          if (!rows.length) throw new Error("empty chartsview data");
          const keys = Object.keys(rows[0] || {});
          const typeName = String(spec.type || "bar").toLowerCase();
          const chartType = typeName.includes("line") ? "line" : typeName.includes("pie") ? "doughnut" : "bar";
          const explicitX = spec.options.xField;
          const explicitY = spec.options.yField;
          const angleField = spec.options.angleField;
          const colorField = spec.options.colorField;
          const horizontal = chartType === "bar" && explicitX && explicitY && rows.some(row => typeof row[explicitX] === "number") && rows.some(row => typeof row[explicitY] === "string");
          const labelKey = chartType === "doughnut" && colorField ? colorField : horizontal ? explicitY : explicitX && keys.includes(explicitX) ? explicitX : (keys.find(key => typeof rows[0][key] === "string") || keys[0]);
          const numericKeys = chartType === "doughnut" && angleField
            ? [angleField]
            : horizontal
              ? [explicitX]
              : explicitY && rows.some(row => typeof row[explicitY] === "number")
                ? [explicitY]
                : keys.filter(key => key !== labelKey && rows.some(row => typeof row[key] === "number"));
          if (!labelKey || !numericKeys.length) throw new Error("no plottable label/numeric fields");
          const labels = rows.map(row => row[labelKey]);
          const palette = [colors.pass, colors.research, colors.issue, colors.fail, colors.running, "#c4b5fd", "#f6c453", "#8cffc1"];
          const datasets = numericKeys.map((key, i) => ({
            label: key,
            data: rows.map(row => Number(row[key] ?? 0)),
            borderColor: palette[i % palette.length],
            backgroundColor: chartType === "line" ? `${palette[i % palette.length]}33` : `${palette[i % palette.length]}cc`,
            tension: .35,
            borderWidth: 2,
            borderRadius: chartType === "bar" ? 8 : 0
          }));
          new Chart(canvas, {
            type: chartType,
            data: chartType === "doughnut" && datasets.length === 1 ? { labels, datasets: [{ ...datasets[0], backgroundColor: palette }] } : { labels, datasets },
            options: chartOptions({
              maintainAspectRatio: false,
              indexAxis: horizontal ? "y" : "x",
              plugins: { legend: { display: true, labels: { color: colors.muted, usePointStyle: true } } },
              scales: chartType === "doughnut" ? {} : {
                x: { ticks: { color: colors.muted }, grid: { color: colors.grid } },
                y: { ticks: { color: colors.muted }, grid: { color: colors.grid } }
              }
            })
          });
          block.classList.add("rendered");
        } catch (error) {
          block.insertAdjacentHTML("afterbegin", `<div class="chart-error" style="display:block">ChartsView render failed: ${escapeHtml(error.message)}</div>`);
        }
      });
    }

    function inlineMarkdown(text) {
      return escapeHtml(text)
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
    }

    function closeRunModal() {
      document.querySelector("#runModal").classList.remove("open");
      document.body.classList.remove("modal-open");
    }

    async function openRunModal(runId) {
      const modal = document.querySelector("#runModal");
      const title = document.querySelector("#runModalTitle");
      const meta = document.querySelector("#runModalMeta");
      const body = document.querySelector("#runModalBody");
      title.textContent = "Loading run...";
      meta.textContent = runId;
      body.innerHTML = `<div class="empty">Loading research markdown...</div>`;
      modal.classList.add("open");
      document.body.classList.add("modal-open");
      try {
        const res = await fetch(`/api/run-detail?run_id=${encodeURIComponent(runId)}`, { cache: "no-store" });
        const payload = await res.json();
        if (!payload.ok) throw new Error(payload.error || "run-detail-failed");
        const run = payload.run || {};
        title.textContent = run.task_title || run.task_id || "Run detail";
        meta.innerHTML = `
          <span class="pill ${run.status || "unknown"}">${escapeHtml(run.status || "unknown")}</span>
          <span>${escapeHtml((run.start || "").replace("T", " ").slice(0, 16))}</span>
          <span>${escapeHtml(run.duration_minutes ?? "-")}m</span>
          <span>issues ${escapeHtml(run.issue_count || 0)}</span>
          <code>${escapeHtml(run.run_id || runId)}</code>
        `;
        if (payload.markdown_found && payload.markdown) {
          body.innerHTML = markdownToHtml(payload.markdown);
          renderMarkdownCharts(body);
        } else {
          body.innerHTML = `<div class="empty">No research markdown artifact found for this run.<br><code>${escapeHtml(payload.research || "n/a")}</code></div>`;
        }
      } catch (error) {
        body.innerHTML = `<div class="chart-error" style="display:block">Failed to load run detail: ${escapeHtml(error.message)}</div>`;
      }
    }

    function renderBuildGrid() {
      const rows = dashboardData.build_grid || [];
      const grid = document.querySelector("#buildGrid");
      grid.innerHTML = rows.map(row => `
        <div class="build-row" data-task-id="${row.task_id}">
          <button class="build-task" type="button" data-task-id="${row.task_id}">
            <strong>${row.task_title || row.task_id}</strong>
            <small>${row.task_id}</small>
          </button>
          <div class="build-cells">
            ${(row.builds || []).map(build => `
              <button
                class="build-cell ${buildClass(build.status)}"
                type="button"
                data-task-id="${row.task_id}"
                title="${build.run_id || ""}\n${build.status || "unknown"} · ${buildLabel(build)} · issues ${build.issue_count || 0}"
              >
                <span>${(build.start || "").slice(8, 10)}</span>
                <em>${(build.start || "").slice(11, 16)}</em>
                <b>${build.duration_minutes ?? "-"}m</b>
              </button>
            `).join("")}
          </div>
        </div>
      `).join("");
      grid.querySelectorAll("[data-task-id]").forEach(el => {
        el.addEventListener("click", () => {
          selectedTaskId = el.getAttribute("data-task-id") || "";
          document.querySelector("#taskFilter").value = selectedTaskId;
          runOffset = 0;
          renderCharts();
          loadRuns(true);
          document.querySelector("#interactiveRuns").scrollIntoView({ behavior: "smooth", block: "start" });
        });
      });
    }

    function renderScheduleBoard() {
      const board = dashboardData.schedule_board || { nights: [], slots: [], cells: {} };
      destroyChart("scheduleChart");
      const desktop = document.querySelector("#scheduleCalendarDesktop");
      const mobile = document.querySelector("#scheduleCalendarMobile");
      const renderCalendar = (target, nights, compact = false) => {
        const slots = board.slots || [];
        target.style.setProperty("--day-count", String(Math.max(1, nights.length)));
        target.style.setProperty("--slot-count", String(Math.max(1, slots.length)));
        target.innerHTML = `
          <div class="calendar-grid ${compact ? "compact" : ""}" style="grid-template-columns:${compact ? "54px" : "72px"} repeat(${Math.max(1, nights.length)}, minmax(${compact ? "0" : "124px"}, 1fr));">
            <div class="calendar-corner">Time</div>
            ${nights.map(night => `<div class="calendar-day"><strong>${escapeHtml(night.slice(5))}</strong><span>${escapeHtml(night.slice(0, 4))}</span></div>`).join("")}
            ${slots.map(slot => `
              <div class="calendar-hour">${escapeHtml(slot)}:00</div>
              ${nights.map(night => {
                const runs = ((board.cells[night] || {})[slot] || []);
                return `<div class="calendar-cell ${runs.length ? "filled" : "empty"}">
                  ${runs.map(run => `
                    <button class="calendar-run ${buildClass(run.status)}" type="button" data-run-id="${escapeHtml(run.run_id || "")}" data-task-id="${escapeHtml(run.task_id || "")}" title="${escapeHtml(run.task_title || run.task_id)}\n${escapeHtml(run.status || "unknown")} · ${escapeHtml((run.start || "").slice(11, 16))} · ${escapeHtml(run.duration_minutes ?? "-")}m · issues ${escapeHtml(run.issue_count || 0)}">
                      <span>${escapeHtml((run.start || "").slice(11, 16) || `${slot}:00`)}</span>
                      <strong>${escapeHtml(run.task_title || run.task_id)}</strong>
                      <em>${escapeHtml(run.duration_minutes ?? "-")}m · i${escapeHtml(run.issue_count || 0)}</em>
                    </button>
                  `).join("")}
                </div>`;
              }).join("")}
            `).join("")}
          </div>
        `;
      };
      renderCalendar(desktop, board.nights || []);
      renderCalendar(mobile, (board.nights || []).slice(-3), true);
      document.querySelectorAll("#scheduleCalendarDesktop [data-run-id], #scheduleCalendarMobile [data-run-id]").forEach(el => {
        el.addEventListener("click", () => {
          openRunModal(el.getAttribute("data-run-id") || "");
        });
      });
    }

    async function loadRuns(reset = false) {
      if (reset) {
        runOffset = 0;
        document.querySelector("#interactiveRuns").innerHTML = "";
      }
      const days = document.querySelector("#daysSelect").value;
      const params = new URLSearchParams({ days, offset: String(runOffset), limit: String(runLimit) });
      if (selectedTaskId) params.set("task_id", selectedTaskId);
      const res = await fetch(`/api/runs?${params.toString()}`, { cache: "no-store" });
      const payload = await res.json();
      runHasMore = payload.has_more;
      runOffset += payload.runs.length;
      document.querySelector("#selectedTask").textContent = selectedTaskId ? `已筛选: ${selectedTaskId}` : "全部任务";
      document.querySelector("#timelineMeta").textContent = `${Math.min(runOffset, payload.total)} / ${payload.total}`;
      document.querySelector("#loadMoreRuns").disabled = !runHasMore;
      document.querySelector("#loadMoreRuns").textContent = runHasMore ? "加载更多" : "没有更多";
      document.querySelector("#interactiveRuns").insertAdjacentHTML("beforeend", payload.runs.map(run => `
        <tr>
          <td>${(run.start || "").slice(5, 16).replace("T", " ")}</td>
          <td><span class="pill ${run.status}">${run.status}</span></td>
          <td><strong>${run.task_title || run.task_id}</strong><small>${run.run_id}</small></td>
          <td><span class="duration">${run.duration_minutes ?? "-"}m</span></td>
          <td>${(run.tools || []).join(", ") || "n/a"}</td>
          <td>${run.issue_count}</td>
          <td><code>${run.research || "n/a"}</code></td>
        </tr>`).join(""));
    }

    document.addEventListener("DOMContentLoaded", () => {
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("/sw.js").catch(error => console.warn("Owl service worker registration failed", error));
      }
      initPreferences();
      document.querySelector("#daysSelect").addEventListener("change", loadDashboard);
      document.querySelector("#refreshBtn").addEventListener("click", loadDashboard);
      document.querySelector("#loadMoreRuns").addEventListener("click", () => loadRuns(false));
      document.querySelector("#runModalClose").addEventListener("click", closeRunModal);
      document.querySelector("#runModalBackdrop").addEventListener("click", closeRunModal);
      document.addEventListener("keydown", event => {
        if (event.key === "Escape") closeRunModal();
      });
      document.querySelector("#taskFilter").addEventListener("change", event => {
        selectedTaskId = event.target.value;
        runOffset = 0;
        renderCharts();
        loadRuns(true);
      });
      loadDashboard();
      setInterval(loadDashboard, 60000);
    });
  </script>
"""


def render_dashboard(data: dict[str, Any]) -> str:
    totals = data["totals"]
    dispatch = data.get("dispatch") or {}
    coverage = data.get("night_coverage") or {}
    interactive_script = chart_script()
    daily_rows = "\n".join(
        f"<tr><td>{esc(day['date'])}</td><td>{day['run_count']}</td><td>{day['pass_count']}</td><td>{day['fail_count']}</td><td>{day['running_count']}</td><td>{day['issue_count']}</td><td>{day['research_count']}</td><td>{day['avg_duration_minutes']}m</td></tr>"
        for day in reversed(data["daily"])
    )
    task_rows = "\n".join(
        f"<tr><td>{esc(task['task_title'] or task['task_id'])}<small>{esc(task['task_id'])}</small></td><td>{task['runs']}</td><td>{task['pass_rate']}%</td><td>{task['fail']}</td><td>{task['issues']}</td><td>{task['avg_duration_minutes']}m</td></tr>"
        for task in data["by_task"]
    )
    coverage_cells = "\n".join(
        f"<div class='coverage-slot {esc(slot['status'])}'><span>{esc(slot['hour'])}:00</span><strong>{esc(slot.get('task_title') or 'n/a')}</strong><em>{esc(slot.get('run_status') or slot['status'])}</em></div>"
        for slot in coverage.get("slots", [])
    )
    starved_cards = "\n".join(
        f"""
        <article class="starved-card">
          <div class="starved-title">{esc(task.get('title') or task.get('id'))}<small>{esc(task.get('id'))}</small></div>
          <div class="starved-meta">
            <span><b>{esc(task.get('skipped_cycles'))}</b><em>Skipped</em></span>
            <span><b>{esc(task.get('priority'))}</b><em>Priority</em></span>
            <span><b>{esc(task.get('value_score'))}</b><em>Value</em></span>
          </div>
          <div class="starved-due">Next due: {esc(task.get('next_due'))}</div>
        </article>
        """
        for task in dispatch.get("starved_tasks", [])
    )
    if not starved_cards:
        starved_cards = "<div class='empty'>No starved tasks.</div>"
    active = data.get("active_run")
    active_html = (
        f"<div class='active'><strong>Active:</strong> {esc(active.get('task_title'))} <code>{esc(active.get('run_id'))}</code> started {esc(active.get('started_at'))}</div>"
        if active
        else "<div class='active muted'>No active run</div>"
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#07111f">
  <meta name="color-scheme" content="dark">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-title" content="Owl">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <link rel="manifest" href="/manifest.webmanifest">
  <link rel="icon" href="/icon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <title>Owl Task Analytics</title>
  <style>
    :root {{
      --bg:#07111f; --panel:#0d1b2f; --panel2:#0a1628; --ink:#eaf6ff; --muted:#8aa0bc; --line:rgba(116, 186, 255, .18); --accent:#56ccf2; --accent2:#36f5a2; --good:#36f5a2; --bad:#ff477e; --warn:#ffd166;
      --body-bg:radial-gradient(circle at 15% -10%, rgba(86,204,242,.28), transparent 30%), radial-gradient(circle at 90% 10%, rgba(54,245,162,.16), transparent 28%), linear-gradient(135deg, #050b16 0%, #07111f 42%, #0b1020 100%);
      --grid-bg:linear-gradient(rgba(86,204,242,.06) 1px, transparent 1px), linear-gradient(90deg, rgba(86,204,242,.06) 1px, transparent 1px);
      --header-bg:linear-gradient(180deg, rgba(13,27,47,.92), rgba(7,17,31,.68));
      --card-bg:linear-gradient(180deg, rgba(13,27,47,.88), rgba(9,19,34,.82));
      --panel-bg:linear-gradient(180deg, rgba(13,27,47,.98), rgba(7,17,31,.98));
      --surface:rgba(8,19,35,.7); --surface-strong:rgba(8,19,35,.86); --surface-soft:rgba(255,255,255,.04);
      --accent-soft:rgba(86,204,242,.08); --accent-hover:rgba(86,204,242,.045); --accent-line:rgba(116,186,255,.12);
      --button-bg:linear-gradient(90deg, #1d9bf0, #36f5a2);
      --calendar-bg:rgba(4,12,24,.46); --calendar-head:rgba(10,22,40,.96);
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font:15px/1.5 "Avenir Next", "DIN Alternate", "PingFang SC", sans-serif; color:var(--ink); background:var(--body-bg); min-height:100vh; }}
    body::before {{ content:""; position:fixed; inset:0; pointer-events:none; background-image:var(--grid-bg); background-size:36px 36px; mask-image:linear-gradient(to bottom, black, transparent 80%); }}
    header {{ padding:calc(34px + env(safe-area-inset-top)) calc(32px + env(safe-area-inset-right)) 18px calc(32px + env(safe-area-inset-left)); border-bottom:1px solid var(--line); background:var(--header-bg); backdrop-filter: blur(12px); position:relative; z-index:1; }}
    h1 {{ margin:0; font-size:42px; letter-spacing:-.04em; text-transform:uppercase; text-shadow:0 0 24px rgba(86,204,242,.35); }}
    .sub {{ color:var(--muted); margin-top:6px; }}
    main {{ padding:24px calc(32px + env(safe-area-inset-right)) calc(40px + env(safe-area-inset-bottom)) calc(32px + env(safe-area-inset-left)); max-width:1480px; margin:auto; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(120px, 1fr)); gap:12px; }}
    .chart-grid, .chart-grid.two {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 390px), 1fr)); gap:14px; align-items:stretch; }}
    .dispatch-section {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 420px), 1fr)); gap:14px; align-items:start; }}
    .card {{ min-width:0; background:var(--card-bg); border:1px solid var(--line); border-radius:20px; padding:16px; box-shadow:0 20px 70px rgba(0,0,0,.28), inset 0 1px 0 rgba(255,255,255,.04); }}
    .metric {{ font-size:34px; font-weight:900; letter-spacing:-.04em; color:var(--accent2); text-shadow:0 0 18px rgba(54,245,162,.28); }}
    .label {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.08em; }}
    section {{ margin-top:22px; }}
    h2 {{ font-size:18px; margin:0 0 10px; text-transform:uppercase; letter-spacing:.08em; }}
    table {{ width:100%; border-collapse:collapse; background:var(--surface); border:1px solid var(--line); border-radius:18px; overflow:hidden; }}
    th, td {{ text-align:left; padding:10px 12px; border-bottom:1px solid var(--line); vertical-align:top; }}
    th {{ font-size:11px; text-transform:uppercase; letter-spacing:.12em; color:var(--muted); background:var(--accent-soft); }}
    tr:hover td {{ background:var(--accent-hover); }}
    small {{ display:block; color:var(--muted); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; margin-top:2px; }}
    code {{ font-family:ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:12px; font-family:ui-monospace, SFMono-Regular, Menlo, monospace; background:#eee; }}
    .pill.pass {{ color:#06150e; background:var(--good); box-shadow:0 0 18px rgba(54,245,162,.25); }}
    .pill.fail, .pill.failing, .pill.broken {{ color:#fff; background:var(--bad); box-shadow:0 0 18px rgba(255,71,126,.25); }}
    .pill.running {{ color:#111; background:var(--warn); }}
    .pill.filled {{ color:#06150e; background:var(--good); }}
    .pill.missing {{ color:#fff; background:var(--bad); }}
    .duration {{ color:var(--accent); font-weight:800; font-family:ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .active {{ margin-top:14px; padding:12px 14px; border-radius:14px; background:var(--accent-soft); border:1px solid var(--line); }}
    .muted {{ color:var(--muted); }}
    .links {{ margin-top:10px; display:flex; gap:10px; flex-wrap:wrap; }}
    .links a {{ color:var(--accent); text-decoration:none; font-weight:800; }}
    .empty {{ color:var(--muted); padding:24px; }}
    .topbar {{ display:flex; align-items:flex-start; justify-content:space-between; gap:16px; }}
    .topbar-actions {{ display:flex; align-items:center; gap:8px; flex:0 0 auto; }}
    .settings-button {{ flex:0 0 auto; border:1px solid var(--line); background:var(--accent-soft); color:var(--ink); border-radius:999px; padding:9px 13px; cursor:pointer; font:900 13px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .controls {{ margin-top:16px; display:flex; flex-wrap:wrap; gap:10px; align-items:center; }}
    .controls select, .controls button {{ border:1px solid var(--line); background:var(--surface-strong); color:var(--ink); border-radius:999px; padding:8px 12px; font:14px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .controls button {{ cursor:pointer; background:var(--button-bg); color:#06111e; font-weight:900; }}
    .controls button:disabled {{ opacity:.45; cursor:not-allowed; }}
    .chart-card {{ min-height:390px; overflow:hidden; }}
    .chart-canvas {{ position:relative; height:310px; width:100%; min-width:0; }}
    .chart-canvas.tall {{ height:430px; }}
    canvas {{ display:block; width:100% !important; height:100% !important; }}
    .chart-error {{ color:var(--bad); background:#ffe5df; border:1px solid #f3b6a8; border-radius:14px; padding:12px; margin-top:10px; display:none; }}
    #selectedTask, #generatedAt, #timelineMeta {{ color:var(--muted); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .timeline-head {{ display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
    .timeline-actions {{ display:flex; align-items:center; gap:10px; }}
    .module {{ margin-top:22px; }}
    .module.hidden-by-settings {{ display:none !important; }}
    .module-toolbar {{ display:flex; align-items:center; justify-content:space-between; gap:12px; margin:0 0 10px; }}
    .module-toolbar h2 {{ margin:0; }}
    .module-actions {{ display:flex; align-items:center; gap:8px; }}
    .module-actions button, .settings-panel button, .tasks-panel button {{ border:1px solid var(--line); background:var(--surface-strong); color:var(--ink); border-radius:999px; padding:6px 9px; cursor:pointer; font:800 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .module.collapsed .module-body {{ display:none !important; }}
    .module.collapsed .collapse-toggle::after {{ content:"展开"; }}
    .module:not(.collapsed) .collapse-toggle::after {{ content:"折叠"; }}
    .settings-panel, .tasks-panel {{ position:fixed; top:calc(18px + env(safe-area-inset-top)); right:calc(18px + env(safe-area-inset-right)); width:min(420px, calc(100vw - 36px - env(safe-area-inset-left) - env(safe-area-inset-right))); max-height:calc(100dvh - 36px - env(safe-area-inset-top) - env(safe-area-inset-bottom)); overflow:auto; z-index:40; display:none; padding:16px; padding-bottom:calc(16px + env(safe-area-inset-bottom)); border:1px solid var(--line); border-radius:20px; background:var(--panel-bg); box-shadow:0 28px 90px rgba(0,0,0,.46); }}
    .tasks-panel {{ width:min(760px, calc(100vw - 36px - env(safe-area-inset-left) - env(safe-area-inset-right))); }}
    .settings-panel.open, .tasks-panel.open {{ display:block; }}
    .settings-panel h2, .tasks-panel h2 {{ margin:0 0 12px; }}
    .settings-row {{ display:grid; grid-template-columns:110px 1fr; gap:10px; align-items:center; margin:10px 0; }}
    .settings-row label {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.08em; }}
    .settings-row input, .settings-row select, .settings-row textarea {{ width:100%; border:1px solid var(--line); border-radius:12px; background:var(--surface-strong); color:var(--ink); padding:8px 10px; }}
    .settings-row textarea {{ min-height:92px; resize:vertical; font:13px/1.45 ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .focus-settings {{ margin-top:16px; padding-top:14px; border-top:1px solid var(--line); }}
    .focus-settings h3 {{ margin:0 0 8px; color:var(--accent); font-size:14px; text-transform:uppercase; letter-spacing:.08em; }}
    .focus-status {{ color:var(--muted); font:12px ui-monospace, SFMono-Regular, Menlo, monospace; min-height:18px; }}
    .tag-editor {{ min-width:0; display:grid; gap:8px; padding:9px; border:1px solid var(--line); border-radius:16px; background:var(--surface-strong); }}
    .tag-list {{ display:flex; flex-wrap:wrap; gap:8px; min-height:34px; align-items:center; }}
    .focus-tag {{ display:inline-flex; align-items:center; gap:7px; max-width:100%; padding:7px 9px 7px 11px; border:1px solid var(--line); border-radius:999px; background:linear-gradient(135deg, var(--accent-soft), var(--surface-soft)); color:var(--ink); box-shadow:inset 0 1px 0 rgba(255,255,255,.05); }}
    .focus-tag span {{ min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font:800 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .focus-tag button {{ width:20px; height:20px; padding:0; display:grid; place-items:center; border-radius:999px; background:var(--calendar-bg); color:var(--muted); line-height:1; }}
    .focus-tag button:hover {{ color:var(--ink); border-color:var(--accent); }}
    .tag-editor input {{ width:100%; border:0; outline:0; background:transparent; color:var(--ink); padding:4px 2px; font:13px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .tag-editor input::placeholder {{ color:var(--muted); }}
    .module-settings-list {{ display:grid; gap:8px; margin-top:10px; }}
    .module-setting {{ display:grid; grid-template-columns:auto 1fr auto auto; gap:8px; align-items:center; padding:8px; border:1px solid var(--line); border-radius:14px; background:var(--surface-soft); }}
    .module-setting span {{ min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .settings-footer {{ display:flex; justify-content:flex-end; gap:8px; margin-top:14px; }}
    .tasks-toolbar {{ display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:12px; }}
    .tasks-toolbar input {{ width:260px; max-width:100%; border:1px solid var(--line); border-radius:999px; background:var(--surface-strong); color:var(--ink); padding:8px 11px; }}
    .tasks-list {{ display:grid; gap:10px; }}
    .task-group {{ display:grid; gap:10px; padding:10px; border:1px solid var(--line); border-radius:18px; background:var(--calendar-bg); }}
    .task-group + .task-group {{ margin-top:12px; }}
    .task-group-head {{ display:flex; align-items:center; justify-content:space-between; gap:10px; padding:2px 2px 4px; }}
    .task-group-head h3 {{ margin:0; color:var(--accent); font-size:14px; letter-spacing:.08em; text-transform:uppercase; }}
    .task-group-head span {{ min-width:28px; height:24px; display:grid; place-items:center; border:1px solid var(--line); border-radius:999px; background:var(--accent-soft); color:var(--accent2); font:900 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .task-group.closed {{ opacity:.9; }}
    .task-group-list {{ display:grid; gap:10px; }}
    .task-card {{ min-width:0; display:grid; grid-template-columns:minmax(0, 1fr) auto; gap:12px; align-items:start; padding:12px; border:1px solid var(--line); border-radius:16px; background:var(--surface-soft); }}
    .task-card.paused, .task-card.disabled {{ opacity:.7; }}
    .task-title {{ min-width:0; font-weight:900; overflow-wrap:anywhere; }}
    .task-title small {{ display:block; margin-top:3px; color:var(--muted); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-weight:600; }}
    .task-meta {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; color:var(--muted); font:12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .task-actions {{ display:flex; flex-wrap:wrap; justify-content:flex-end; gap:8px; min-width:190px; }}
    .task-actions select {{ border:1px solid var(--line); border-radius:999px; background:var(--surface-strong); color:var(--ink); padding:6px 9px; font:800 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .task-action-status {{ color:var(--muted); font:12px ui-monospace, SFMono-Regular, Menlo, monospace; min-height:18px; margin-top:8px; }}
    .task-details {{ margin-top:10px; border:1px solid var(--line); border-radius:14px; background:var(--calendar-bg); overflow:hidden; }}
    .task-details summary {{ cursor:pointer; padding:8px 10px; color:var(--accent); font:900 12px ui-monospace, SFMono-Regular, Menlo, monospace; user-select:none; }}
    .task-detail-grid {{ display:grid; gap:10px; padding:10px; border-top:1px solid var(--line); }}
    .task-detail-grid b {{ display:block; margin-bottom:4px; color:var(--accent2); font-size:12px; text-transform:uppercase; letter-spacing:.06em; }}
    .task-detail-grid p {{ margin:0; overflow-wrap:anywhere; }}
    .task-detail-grid ul {{ margin:0; padding-left:1.2em; }}
    .task-detail-grid li {{ margin:3px 0; overflow-wrap:anywhere; }}
    .task-detail-grid code {{ white-space:normal; overflow-wrap:anywhere; }}
    body.theme-amber {{ --bg:#1c1206; --panel:#281707; --panel2:#1f1206; --ink:#fff7e6; --muted:#c7a774; --line:rgba(246,196,83,.26); --accent:#f6c453; --accent2:#ff8a3d; --good:#76e39a; --body-bg:radial-gradient(circle at 12% -10%, rgba(246,196,83,.26), transparent 30%), radial-gradient(circle at 90% 8%, rgba(255,138,61,.18), transparent 28%), linear-gradient(135deg, #120b04 0%, #1c1206 48%, #211006 100%); --grid-bg:linear-gradient(rgba(246,196,83,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(246,196,83,.07) 1px, transparent 1px); --header-bg:linear-gradient(180deg, rgba(40,23,7,.94), rgba(28,18,6,.7)); --card-bg:linear-gradient(180deg, rgba(44,27,8,.9), rgba(28,17,6,.84)); --panel-bg:linear-gradient(180deg, rgba(44,27,8,.98), rgba(22,13,5,.98)); --surface:rgba(36,22,8,.74); --surface-strong:rgba(45,27,9,.9); --accent-soft:rgba(246,196,83,.10); --accent-hover:rgba(246,196,83,.06); --accent-line:rgba(246,196,83,.14); --button-bg:linear-gradient(90deg, #f6c453, #ff8a3d); --calendar-bg:rgba(28,17,6,.55); --calendar-head:rgba(42,25,8,.96); }}
    body.theme-ice {{ --bg:#0d1028; --panel:#171a3a; --panel2:#10142d; --ink:#f4f2ff; --muted:#a8b4df; --line:rgba(196,181,253,.25); --accent:#7dd3fc; --accent2:#c4b5fd; --good:#67e8f9; --body-bg:radial-gradient(circle at 12% -10%, rgba(125,211,252,.24), transparent 30%), radial-gradient(circle at 88% 10%, rgba(196,181,253,.22), transparent 28%), linear-gradient(135deg, #070916 0%, #0d1028 45%, #17102e 100%); --grid-bg:linear-gradient(rgba(196,181,253,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(125,211,252,.07) 1px, transparent 1px); --header-bg:linear-gradient(180deg, rgba(23,26,58,.94), rgba(13,16,40,.7)); --card-bg:linear-gradient(180deg, rgba(25,30,64,.9), rgba(13,16,40,.84)); --panel-bg:linear-gradient(180deg, rgba(25,30,64,.98), rgba(9,11,28,.98)); --surface:rgba(18,22,50,.74); --surface-strong:rgba(23,27,60,.9); --accent-soft:rgba(196,181,253,.11); --accent-hover:rgba(125,211,252,.06); --accent-line:rgba(196,181,253,.14); --button-bg:linear-gradient(90deg, #7dd3fc, #c4b5fd); --calendar-bg:rgba(13,16,40,.55); --calendar-head:rgba(24,28,62,.96); }}
    body.theme-green {{ --bg:#06170f; --panel:#0b2418; --panel2:#071c13; --ink:#ecfff5; --muted:#8dbca4; --line:rgba(54,245,162,.24); --accent:#8cffc1; --accent2:#36f5a2; --good:#36f5a2; --body-bg:radial-gradient(circle at 12% -10%, rgba(54,245,162,.22), transparent 30%), radial-gradient(circle at 88% 10%, rgba(140,255,193,.14), transparent 28%), linear-gradient(135deg, #031009 0%, #06170f 46%, #061a18 100%); --grid-bg:linear-gradient(rgba(54,245,162,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(140,255,193,.06) 1px, transparent 1px); --header-bg:linear-gradient(180deg, rgba(11,36,24,.94), rgba(6,23,15,.7)); --card-bg:linear-gradient(180deg, rgba(12,42,28,.9), rgba(5,24,16,.84)); --panel-bg:linear-gradient(180deg, rgba(12,42,28,.98), rgba(4,18,12,.98)); --surface:rgba(7,28,19,.74); --surface-strong:rgba(10,38,25,.9); --accent-soft:rgba(54,245,162,.10); --accent-hover:rgba(54,245,162,.06); --accent-line:rgba(54,245,162,.14); --button-bg:linear-gradient(90deg, #8cffc1, #36f5a2); --calendar-bg:rgba(5,24,16,.55); --calendar-head:rgba(10,38,25,.96); }}
    .build-grid {{ display:grid; gap:10px; }}
    .build-row {{ display:grid; grid-template-columns:minmax(260px, 360px) 1fr; gap:10px; align-items:center; padding:10px; border:1px solid var(--line); border-radius:16px; background:var(--calendar-bg); }}
    .build-task {{ text-align:left; border:0; background:transparent; color:var(--ink); cursor:pointer; min-width:0; }}
    .build-task strong {{ display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .build-cells {{ display:flex; gap:8px; overflow-x:auto; padding-bottom:2px; }}
    .build-cell {{ flex:0 0 74px; min-height:58px; border:1px solid var(--line); border-radius:14px; color:var(--ink); background:var(--surface-soft); cursor:pointer; display:grid; place-items:center; padding:6px; font-family:ui-monospace, SFMono-Regular, Menlo, monospace; box-shadow:inset 0 1px 0 rgba(255,255,255,.05); }}
    .build-cell span {{ font-size:11px; color:rgba(234,246,255,.72); }}
    .build-cell em {{ font-style:normal; font-size:13px; font-weight:800; }}
    .build-cell b {{ font-size:11px; color:rgba(234,246,255,.76); }}
    .build-cell.pass {{ background:linear-gradient(180deg, rgba(54,245,162,.95), rgba(20,136,94,.88)); color:#04130c; box-shadow:0 0 18px rgba(54,245,162,.22); }}
    .build-cell.pass span, .build-cell.pass b {{ color:rgba(4,19,12,.72); }}
    .build-cell.fail {{ background:linear-gradient(180deg, rgba(255,71,126,.95), rgba(148,30,64,.9)); box-shadow:0 0 18px rgba(255,71,126,.22); }}
    .build-cell.running {{ background:linear-gradient(180deg, rgba(255,209,102,.95), rgba(160,104,0,.9)); color:#150f04; }}
    .build-cell.running span, .build-cell.running b {{ color:rgba(21,15,4,.72); }}
    .build-cell.skipped {{ background:rgba(138,160,188,.22); color:var(--muted); }}
    .build-cell:hover {{ transform:translateY(-1px); filter:brightness(1.08); }}
    .schedule-calendar-wrap {{ overflow-x:auto; overflow-y:visible; border:1px solid var(--line); border-radius:18px; background:var(--calendar-bg); max-height:none; padding-bottom:14px; scrollbar-gutter:stable; scrollbar-color:var(--accent) var(--calendar-bg); }}
    .schedule-calendar-wrap::-webkit-scrollbar {{ height:10px; }}
    .schedule-calendar-wrap::-webkit-scrollbar-track {{ background:var(--calendar-bg); border-radius:999px; }}
    .schedule-calendar-wrap::-webkit-scrollbar-thumb {{ background:var(--button-bg); border-radius:999px; border:2px solid var(--calendar-bg); }}
    .schedule-calendar-mobile {{ display:none; }}
    .calendar-grid {{ display:grid; min-width:calc(72px + var(--day-count) * 124px); }}
    .calendar-corner, .calendar-day, .calendar-hour, .calendar-cell, .calendar-run {{ min-width:0; }}
    .calendar-corner, .calendar-day, .calendar-hour {{ position:sticky; z-index:2; background:var(--calendar-head); backdrop-filter:blur(10px); }}
    .calendar-corner {{ top:0; left:0; z-index:4; min-height:54px; display:grid; place-items:center; border-right:1px solid var(--line); border-bottom:1px solid var(--line); color:var(--muted); font:800 11px ui-monospace, SFMono-Regular, Menlo, monospace; text-transform:uppercase; letter-spacing:.1em; }}
    .calendar-day {{ top:0; min-height:54px; padding:9px 10px; border-right:1px solid var(--line); border-bottom:1px solid var(--line); }}
    .calendar-day strong {{ display:block; color:var(--accent); font:900 14px ui-monospace, SFMono-Regular, Menlo, monospace; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .calendar-day span {{ color:var(--muted); font-size:10px; font-family:ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .calendar-hour {{ left:0; z-index:3; min-height:92px; padding:10px; border-right:1px solid var(--line); border-bottom:1px solid var(--line); color:var(--muted); font:800 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .calendar-cell {{ min-height:92px; padding:7px; border-right:1px solid var(--accent-line); border-bottom:1px solid var(--accent-line); background:rgba(255,255,255,.018); }}
    .calendar-cell.empty::after {{ content:""; display:block; height:100%; border-radius:12px; background:linear-gradient(135deg, transparent, var(--accent-soft)); opacity:.35; }}
    .calendar-cell.filled {{ background:var(--accent-hover); }}
    .calendar-run {{ width:100%; min-height:70px; display:flex; flex-direction:column; gap:5px; justify-content:space-between; text-align:left; border:1px solid var(--line); border-radius:13px; padding:8px; color:var(--ink); cursor:pointer; background:var(--surface-soft); box-shadow:0 10px 24px rgba(0,0,0,.18); }}
    .calendar-run + .calendar-run {{ margin-top:6px; }}
    .calendar-run span, .calendar-run em {{ font-family:ui-monospace, SFMono-Regular, Menlo, monospace; color:rgba(234,246,255,.72); font-style:normal; font-size:11px; line-height:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .calendar-run strong {{ min-width:0; overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; font-size:12px; line-height:1.25; overflow-wrap:anywhere; }}
    .calendar-run em {{ align-self:flex-end; }}
    .calendar-run.pass {{ background:linear-gradient(135deg, rgba(54,245,162,.22), rgba(54,245,162,.08)); border-color:rgba(54,245,162,.38); }}
    .calendar-run.fail {{ background:linear-gradient(135deg, rgba(255,71,126,.28), rgba(255,71,126,.08)); border-color:rgba(255,71,126,.42); }}
    .calendar-run.running {{ background:linear-gradient(135deg, rgba(255,209,102,.28), rgba(255,209,102,.08)); border-color:rgba(255,209,102,.42); }}
    .calendar-run.skipped {{ opacity:.65; }}
    .calendar-run:hover {{ transform:translateY(-1px); filter:brightness(1.12); }}
    .schedule-note {{ margin-top:10px; color:var(--muted); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-size:12px; }}
    body.modal-open {{ overflow:hidden; }}
    .modal {{ display:none; position:fixed; inset:0; z-index:50; }}
    .modal.open {{ display:block; }}
    .modal-backdrop {{ position:absolute; inset:0; background:rgba(2,8,18,.72); backdrop-filter:blur(8px); }}
    .modal-panel {{ position:absolute; top:calc(32px + env(safe-area-inset-top)); right:calc(32px + env(safe-area-inset-right)); bottom:calc(32px + env(safe-area-inset-bottom)); left:calc(32px + env(safe-area-inset-left)); width:min(1180px, calc(100vw - 64px - env(safe-area-inset-left) - env(safe-area-inset-right))); max-height:calc(100vh - 64px - env(safe-area-inset-top) - env(safe-area-inset-bottom)); min-width:0; margin:auto; display:flex; flex-direction:column; background:var(--panel-bg); border:1px solid var(--line); border-radius:24px; box-shadow:0 28px 90px rgba(0,0,0,.52); overflow:hidden; }}
    .modal-head {{ display:flex; justify-content:space-between; gap:16px; padding:18px 20px; border-bottom:1px solid var(--line); background:var(--accent-soft); }}
    .modal-head > div {{ min-width:0; }}
    .modal-head h2 {{ margin:0; text-transform:none; letter-spacing:-.02em; font-size:22px; line-height:1.25; overflow-wrap:anywhere; }}
    .modal-meta {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:8px; color:var(--muted); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-size:12px; }}
    .modal-meta > * {{ min-width:0; max-width:100%; overflow-wrap:anywhere; }}
    .modal-close {{ flex:0 0 auto; width:38px; height:38px; border:1px solid var(--line); border-radius:999px; background:var(--surface-soft); color:var(--ink); cursor:pointer; font-size:22px; line-height:1; }}
    .modal-body {{ min-width:0; padding:22px; overflow:auto; overscroll-behavior:contain; scroll-padding-bottom:env(safe-area-inset-bottom); }}
    .markdown-body {{ width:100%; max-width:100%; min-width:0; color:var(--ink); overflow-wrap:anywhere; word-break:normal; }}
    .markdown-body > * {{ max-width:100%; min-width:0; }}
    .markdown-body h1, .markdown-body h2, .markdown-body h3, .markdown-body h4 {{ width:100%; margin:22px 0 10px; letter-spacing:-.02em; text-transform:none; overflow-wrap:anywhere; }}
    .markdown-body h1 {{ font-size:30px; }}
    .markdown-body h2 {{ font-size:24px; color:var(--accent); }}
    .markdown-body h3 {{ font-size:19px; color:var(--accent2); }}
    .markdown-body p, .markdown-body ul, .markdown-body ol, .markdown-body li, .markdown-body blockquote {{ width:100%; max-width:100%; overflow-wrap:anywhere; }}
    .markdown-body p {{ margin:10px 0; }}
    .markdown-body ul, .markdown-body ol {{ padding-left:1.35em; }}
    .markdown-body a {{ color:var(--accent); overflow-wrap:anywhere; word-break:break-word; }}
    .markdown-body img {{ max-width:100%; height:auto; border-radius:12px; }}
    .markdown-body pre {{ max-width:100%; overflow-x:auto; padding:14px; border-radius:14px; background:rgba(0,0,0,.34); border:1px solid var(--line); }}
    .markdown-body code {{ color:var(--ink); background:var(--accent-soft); border-radius:6px; padding:1px 5px; overflow-wrap:anywhere; word-break:break-word; }}
    .markdown-body pre code {{ background:transparent; padding:0; overflow-wrap:normal; word-break:normal; white-space:pre; }}
    .markdown-body blockquote {{ margin:14px 0; padding:10px 14px; border-left:3px solid var(--accent); background:var(--accent-soft); color:var(--ink); }}
    .md-table-wrap {{ max-width:100%; overflow-x:auto; margin:14px 0; border:1px solid var(--line); border-radius:14px; }}
    .markdown-body table {{ display:table; width:100%; min-width:620px; white-space:normal; margin:0; border:0; border-radius:0; }}
    .markdown-body th, .markdown-body td {{ white-space:normal; overflow-wrap:anywhere; }}
    .chartsview-block {{ max-width:100%; margin:18px 0; padding:14px; border:1px solid var(--line); border-radius:18px; background:var(--accent-soft); }}
    .chartsview-canvas {{ position:relative; width:100%; height:360px; min-width:0; }}
    .chartsview-block details {{ margin-top:10px; color:var(--muted); }}
    .chartsview-block summary {{ cursor:pointer; font:800 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .chartsview-block pre {{ margin-top:10px; max-height:260px; }}
    .coverage-board {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 96px), 1fr)); gap:8px; }}
    .coverage-slot {{ min-height:86px; border:1px solid var(--line); border-radius:14px; padding:9px; display:grid; grid-template-rows:auto 1fr auto; gap:5px; background:var(--surface-soft); }}
    .coverage-slot span {{ color:var(--accent); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-size:12px; font-weight:800; }}
    .coverage-slot strong {{ overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; font-size:12px; line-height:1.25; }}
    .coverage-slot em {{ font-style:normal; color:var(--muted); font-size:11px; font-family:ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .coverage-slot.filled {{ border-color:rgba(54,245,162,.34); background:linear-gradient(135deg, rgba(54,245,162,.16), rgba(54,245,162,.05)); }}
    .coverage-slot.missing {{ border-color:rgba(255,71,126,.36); background:linear-gradient(135deg, rgba(255,71,126,.18), rgba(255,71,126,.05)); }}
    .starved-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap:10px; }}
    .starved-card {{ min-width:0; border:1px solid var(--line); border-radius:16px; padding:12px; background:var(--accent-soft); box-shadow:inset 0 1px 0 rgba(255,255,255,.04); }}
    .starved-title {{ font-weight:850; line-height:1.35; overflow-wrap:anywhere; }}
    .starved-title small {{ overflow-wrap:anywhere; }}
    .starved-meta {{ display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:8px; margin-top:10px; }}
    .starved-meta span {{ min-width:0; border:1px solid var(--line); border-radius:12px; padding:8px; background:var(--calendar-bg); }}
    .starved-meta b {{ display:block; color:var(--accent2); font-size:20px; line-height:1; overflow-wrap:anywhere; }}
    .starved-meta em {{ display:block; margin-top:5px; color:var(--muted); font-size:10px; font-style:normal; text-transform:uppercase; letter-spacing:.08em; }}
    .starved-due {{ margin-top:10px; color:var(--muted); font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-size:12px; overflow-wrap:anywhere; }}
    @media (max-width: 1000px) {{ header {{ padding-left:calc(16px + env(safe-area-inset-left)); padding-right:calc(16px + env(safe-area-inset-right)); }} main {{ padding-left:calc(16px + env(safe-area-inset-left)); padding-right:calc(16px + env(safe-area-inset-right)); }} table {{ font-size:13px; }} }}
    @media (max-width: 760px) {{
      header {{ padding:calc(18px + env(safe-area-inset-top)) calc(14px + env(safe-area-inset-right)) 12px calc(14px + env(safe-area-inset-left)); }}
      h1 {{ font-size:25px; letter-spacing:-.02em; }}
      .sub {{ font-size:12px; }}
      .links {{ display:none; }}
      .topbar {{ align-items:flex-start; }}
      .topbar {{ gap:10px; }}
      .topbar-actions {{ flex-direction:column; align-items:flex-end; gap:6px; }}
      .settings-button {{ padding:8px 10px; font-size:12px; }}
      .active {{ margin-top:10px; padding:9px 10px; font-size:12px; }}
      main {{ padding:14px calc(12px + env(safe-area-inset-right)) calc(28px + env(safe-area-inset-bottom)) calc(12px + env(safe-area-inset-left)); }}
      .grid {{ grid-template-columns:repeat(2, minmax(0, 1fr)); gap:8px; }}
      .card {{ border-radius:16px; padding:12px; }}
      .metric {{ font-size:25px; }}
      .label {{ font-size:10px; }}
      .controls {{ gap:8px; align-items:stretch; }}
      .controls label {{ display:grid; gap:4px; flex:1 1 130px; font-size:12px; color:var(--muted); }}
      .controls select, .controls button {{ width:100%; padding:8px 10px; font-size:12px; }}
      .controls > span {{ flex-basis:100%; font-size:11px; }}
      .settings-panel, .tasks-panel {{ top:calc(10px + env(safe-area-inset-top)); right:calc(10px + env(safe-area-inset-right)); left:calc(10px + env(safe-area-inset-left)); width:auto; max-height:calc(100dvh - 20px - env(safe-area-inset-top) - env(safe-area-inset-bottom)); border-radius:18px; }}
      .tasks-toolbar {{ align-items:stretch; flex-direction:column; }}
      .tasks-toolbar input {{ width:100%; }}
      .task-card {{ grid-template-columns:1fr; }}
      .task-actions {{ min-width:0; justify-content:flex-start; }}
      .settings-row {{ grid-template-columns:1fr; gap:4px; }}
      .module-setting {{ grid-template-columns:auto 1fr auto; }}
      .module-setting button[data-dir="down"] {{ display:none; }}
      h2 {{ font-size:14px; line-height:1.3; }}
      .timeline-head {{ align-items:flex-start; }}
      .chart-card {{ min-height:300px; }}
      .chart-canvas {{ height:230px; }}
      .chart-canvas.tall {{ height:280px; }}
      .schedule-calendar-desktop {{ display:none; }}
      .schedule-calendar-mobile {{ display:block; }}
      .schedule-calendar-wrap {{ max-height:none; overflow-x:hidden; overflow-y:visible; }}
      .calendar-grid {{ min-width:100%; }}
      .calendar-corner {{ min-height:44px; }}
      .calendar-day {{ min-height:44px; padding:7px 8px; }}
      .calendar-hour {{ min-height:82px; padding:8px; }}
      .calendar-cell {{ min-height:82px; padding:5px; }}
      .calendar-run {{ min-height:62px; padding:7px; }}
      .calendar-grid.compact .calendar-day strong {{ font-size:12px; }}
      .calendar-grid.compact .calendar-day span {{ display:none; }}
      .calendar-grid.compact .calendar-hour {{ font-size:10px; }}
      .calendar-grid.compact .calendar-run span, .calendar-grid.compact .calendar-run em {{ font-size:9px; }}
      .calendar-run strong {{ font-size:11px; -webkit-line-clamp:2; }}
      .coverage-card {{ display:none; }}
      .modal-panel {{ top:calc(10px + env(safe-area-inset-top)); right:calc(10px + env(safe-area-inset-right)); bottom:calc(10px + env(safe-area-inset-bottom)); left:calc(10px + env(safe-area-inset-left)); width:calc(100vw - 20px - env(safe-area-inset-left) - env(safe-area-inset-right)); max-height:calc(100vh - 20px - env(safe-area-inset-top) - env(safe-area-inset-bottom)); border-radius:18px; }}
      .modal-head {{ padding:14px; padding-top:calc(14px + max(0px, env(safe-area-inset-top) - 10px)); }}
      .modal-head h2 {{ font-size:17px; }}
      .modal-body {{ padding:14px; padding-bottom:calc(14px + max(0px, env(safe-area-inset-bottom) - 10px)); }}
      .markdown-body h1 {{ font-size:23px; }}
      .markdown-body h2 {{ font-size:20px; }}
      .markdown-body h3 {{ font-size:17px; }}
      .markdown-body p, .markdown-body li, .markdown-body blockquote {{ max-width:100%; }}
      .markdown-body table {{ display:table; min-width:560px; white-space:normal; }}
      .chartsview-canvas {{ height:280px; }}
      table {{ display:block; overflow-x:auto; white-space:nowrap; }}
      th, td {{ padding:8px 9px; }}
      #interactiveRuns td:nth-child(5), #interactiveRuns th:nth-child(5), #interactiveRuns td:nth-child(7), #interactiveRuns th:nth-child(7) {{ display:none; }}
    }}
  </style>
</head>
<body>
  <header>
    <div class="topbar">
      <div>
        <h1>Owl 任务面板</h1>
        <div class="sub">来自 task-service 的任务执行看板。生成时间 {esc(data['generated_at'])}，窗口最近 {data['days']} 天。</div>
      </div>
      <div class="topbar-actions">
        <button class="settings-button" id="tasksOpen" type="button">任务</button>
        <button class="settings-button" id="settingsOpen" type="button">设置</button>
      </div>
    </div>
    {active_html}
    <div class="links"><a href="/api/summary">/api/summary</a><a href="/api/tasks">/api/tasks</a><a href="/api/health">/api/health</a></div>
    <div class="controls">
      <label>时间窗口 <select id="daysSelect"><option value="7">7 天</option><option value="14">14 天</option><option value="30">30 天</option><option value="60">60 天</option></select></label>
      <label>任务 <select id="taskFilter"><option value="">全部任务</option></select></label>
      <button id="refreshBtn" type="button">刷新</button>
      <span>更新时间 <span id="generatedAt">{esc(data['generated_at'])}</span></span>
    </div>
  </header>
  <main>
    <section class="module" data-module="metrics" data-title="Metrics">
      <div class="module-toolbar"><h2>核心指标</h2><div class="module-actions"><button class="collapse-toggle" type="button"></button></div></div>
      <div class="module-body grid">
        <div class="card"><div class="metric">{totals['runs']}</div><div class="label">执行次数</div></div>
        <div class="card"><div class="metric">{totals['pass']}</div><div class="label">成功</div></div>
        <div class="card"><div class="metric">{totals['fail']}</div><div class="label">失败 / 需复核</div></div>
        <div class="card"><div class="metric">{totals['running']}</div><div class="label">运行中</div></div>
        <div class="card"><div class="metric">{totals['issues']}</div><div class="label">问题</div></div>
        <div class="card"><div class="metric">{totals['repairs']}</div><div class="label">修复</div></div>
        <div class="card"><div class="metric">{totals['research']}</div><div class="label">研究产出</div></div>
        <div class="card"><div class="metric">{dispatch.get('ready_count', 0)}</div><div class="label">待执行</div></div>
        <div class="card"><div class="metric">{dispatch.get('starved_count', 0)}</div><div class="label">饥饿任务</div></div>
        <div class="card"><div class="metric">{coverage.get('missing_count', 0)}</div><div class="label">夜间空档</div></div>
      </div>
    </section>
    <section class="module card" data-module="schedule" data-title="Night Schedule Board">
      <div class="module-toolbar">
        <h2>夜间排班表</h2>
        <div class="module-actions"><button class="collapse-toggle" type="button"></button></div>
      </div>
      <div class="module-body">
        <span class="muted">日历时间布局：桌面端跟随时间窗口，移动端固定展示最近 3 晚。</span>
        <div class="schedule-calendar-wrap schedule-calendar-desktop" id="scheduleCalendarDesktop"></div>
        <div class="schedule-calendar-wrap schedule-calendar-mobile" id="scheduleCalendarMobile"></div>
        <div class="schedule-note">行是夜间小时槽，列是夜间日期。点击执行块可查看研究 Markdown。</div>
      </div>
    </section>
    <section class="module" data-module="dispatch" data-title="Dispatch Coverage">
      <div class="module-toolbar"><h2>派发覆盖</h2><div class="module-actions"><button class="collapse-toggle" type="button"></button></div></div>
      <div class="module-body dispatch-section">
        <div class="card coverage-card"><h2>夜间派发覆盖</h2><div class="coverage-board">{coverage_cells}</div></div>
        <div class="card"><h2>饥饿任务</h2><div class="starved-grid">{starved_cards}</div></div>
      </div>
    </section>
    <section class="module" data-module="trend" data-title="执行趋势">
      <div class="module-toolbar"><h2>执行趋势</h2><div class="module-actions"><button class="collapse-toggle" type="button"></button></div></div>
      <div class="module-body chart-grid">
        <div class="card chart-card"><h2>执行趋势</h2><div class="chart-canvas"><canvas id="trendChart"></canvas></div><div class="chart-error" id="trendChartError"></div></div>
        <div class="card chart-card"><h2>状态分布</h2><div class="chart-canvas"><canvas id="statusChart"></canvas></div><div class="chart-error" id="statusChartError"></div></div>
      </div>
    </section>
    <section class="module" data-module="risk" data-title="风险与异常">
      <div class="module-toolbar"><h2>风险与异常</h2><div class="module-actions"><button class="collapse-toggle" type="button"></button></div></div>
      <div class="module-body chart-grid two">
        <div class="card chart-card"><h2>任务风险排行</h2><div class="chart-canvas tall"><canvas id="taskRiskChart"></canvas></div><div class="chart-error" id="taskRiskChartError"></div></div>
        <div class="card chart-card"><h2>耗时 / 问题异常</h2><div class="chart-canvas tall"><canvas id="durationChart"></canvas></div></div>
      </div>
    </section>
    <section class="module" data-module="timeline" data-title="执行时间线">
      <div class="module-toolbar">
        <h2>执行时间线 <span id="selectedTask">全部任务</span></h2>
        <div class="module-actions"><span id="timelineMeta">0 / 0</span><button id="loadMoreRuns" type="button">加载更多</button><button class="collapse-toggle" type="button"></button></div>
      </div>
      <div class="module-body"><table><thead><tr><th>Start</th><th>Status</th><th>Task</th><th>Duration</th><th>Tools</th><th>Issues</th><th>Research</th></tr></thead><tbody id="interactiveRuns"></tbody></table></div>
    </section>
    <section class="module" data-module="daily" data-title="每日趋势">
      <div class="module-toolbar"><h2>每日趋势</h2><div class="module-actions"><button class="collapse-toggle" type="button"></button></div></div>
      <div class="module-body"><table><thead><tr><th>Date</th><th>Runs</th><th>Pass</th><th>Fail</th><th>Running</th><th>Issues</th><th>Research</th><th>Avg Duration</th></tr></thead><tbody>{daily_rows}</tbody></table></div>
    </section>
    <section class="module" data-module="quality" data-title="任务质量">
      <div class="module-toolbar"><h2>任务质量</h2><div class="module-actions"><button class="collapse-toggle" type="button"></button></div></div>
      <div class="module-body"><table><thead><tr><th>Task</th><th>Runs</th><th>Pass Rate</th><th>Fails</th><th>Issues</th><th>Avg Duration</th></tr></thead><tbody>{task_rows}</tbody></table></div>
    </section>
  </main>
  <aside class="settings-panel" id="settingsPanel" aria-label="看板设置">
    <h2>设置</h2>
    <div class="settings-row"><label for="themeSelect">主题</label><select id="themeSelect"><option value="default">赛博蓝</option><option value="green">夜行绿</option><option value="amber">琥珀运维</option><option value="ice">冰紫</option></select></div>
    <div class="settings-row"><label for="fontScale">字号</label><input id="fontScale" type="range" min="85" max="120" step="5" value="100"></div>
    <section class="focus-settings">
      <h3>关注配置</h3>
      <div class="settings-row"><label>科技公司</label><div class="tag-editor"><div class="tag-list" data-tag-list="companies"></div><input data-tag-input="companies" type="text" placeholder="输入公司或 ticker，回车添加"></div></div>
      <div class="settings-row"><label>重点模块</label><div class="tag-editor"><div class="tag-list" data-tag-list="modules"></div><input data-tag-input="modules" type="text" placeholder="输入行业、模块或主题，回车添加"></div></div>
      <div class="settings-footer"><span class="focus-status" id="focusStatus"></span><button id="focusReload" type="button">重新读取</button><button id="focusSave" type="button">保存关注</button></div>
    </section>
    <div class="settings-row"><label>模块</label><div class="module-settings-list" id="moduleSettingsList"></div></div>
    <div class="settings-footer"><button id="settingsReset" type="button">重置</button><button id="settingsClose" type="button">关闭</button></div>
  </aside>
  <aside class="tasks-panel" id="tasksPanel" aria-label="Owl 任务管理">
    <div class="tasks-toolbar">
      <div>
        <h2>任务</h2>
        <div class="muted">查看任务、修改优先级、暂停或开启任务；所有修改通过 task-service 执行。</div>
      </div>
      <button id="tasksClose" type="button">关闭</button>
    </div>
    <div class="tasks-toolbar">
      <input id="tasksSearch" type="search" placeholder="筛选任务 / 优先级 / 状态">
      <button id="tasksRefresh" type="button">刷新</button>
    </div>
    <div class="tasks-list" id="tasksList"><div class="empty">打开任务面板后加载 task-service 状态。</div></div>
  </aside>
  <div class="modal" id="runModal" aria-hidden="true">
    <div class="modal-backdrop" id="runModalBackdrop"></div>
    <article class="modal-panel" role="dialog" aria-modal="true" aria-labelledby="runModalTitle">
      <header class="modal-head">
        <div>
          <h2 id="runModalTitle">Run detail</h2>
          <div class="modal-meta" id="runModalMeta"></div>
        </div>
        <button class="modal-close" id="runModalClose" type="button" aria-label="Close">×</button>
      </header>
      <div class="modal-body markdown-body" id="runModalBody"></div>
    </article>
  </div>
{interactive_script}
</body>
</html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "OwlTaskDashboard/1.0"

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html", "/api/summary", "/api/tasks", "/api/task-action", "/api/focus-settings", "/api/runs", "/api/run-detail", "/api/health", "/manifest.webmanifest", "/sw.js", "/icon.svg", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png", "/static/chart.umd.min.js"}:
            self.send_response(200)
            if parsed.path == "/static/chart.umd.min.js":
                content_type = "application/javascript; charset=utf-8"
            elif parsed.path == "/manifest.webmanifest":
                content_type = "application/manifest+json; charset=utf-8"
            elif parsed.path == "/sw.js":
                content_type = "application/javascript; charset=utf-8"
            elif parsed.path == "/icon.svg":
                content_type = "image/svg+xml; charset=utf-8"
            elif parsed.path in {"/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"}:
                content_type = "image/png"
            else:
                content_type = "text/html; charset=utf-8" if parsed.path in {"/", "/index.html"} else "application/json; charset=utf-8"
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        else:
            self.send_error(404, "not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path not in {"/api/task-action", "/api/focus-settings"}:
            self.send_error(404, "not found")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 65536:
                self.send_json({"ok": False, "error": "invalid-content-length"})
                return
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            self.send_json({"ok": False, "error": "invalid-json"})
            return
        if parsed.path == "/api/task-action":
            self.send_json(task_action(payload))
        else:
            self.send_json(save_focus_settings(payload))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        days = int(query.get("days", ["7"])[0])
        days = max(1, min(days, 60))
        if parsed.path in {"/", "/index.html"}:
            self.send_text(render_dashboard(dashboard_data(days)), "text/html; charset=utf-8")
        elif parsed.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif parsed.path == "/manifest.webmanifest":
            self.send_text(json.dumps(pwa_manifest(), ensure_ascii=False, indent=2), "application/manifest+json; charset=utf-8")
        elif parsed.path == "/sw.js":
            self.send_text(service_worker_js(), "application/javascript; charset=utf-8")
        elif parsed.path == "/icon.svg":
            self.send_text(pwa_icon_svg(), "image/svg+xml; charset=utf-8")
        elif parsed.path == "/icon-192.png":
            self.send_bytes(pwa_icon_png(192), "image/png")
        elif parsed.path in {"/icon-512.png", "/apple-touch-icon.png"}:
            self.send_bytes(pwa_icon_png(512), "image/png")
        elif parsed.path == "/static/chart.umd.min.js":
            self.send_file(VENDOR_DIR / "chart.umd.min.js", "application/javascript; charset=utf-8")
        elif parsed.path == "/api/summary":
            self.send_json(dashboard_data(days))
        elif parsed.path == "/api/tasks":
            self.send_json({"ok": True, "tasks": read_json(TASKS_FILE, {"tasks": []}).get("tasks", [])})
        elif parsed.path == "/api/focus-settings":
            self.send_json(current_focus_settings())
        elif parsed.path == "/api/runs":
            if "date" in query:
                date = query.get("date", [now().strftime("%Y-%m-%d")])[0]
                self.send_json({"ok": True, **day_summary(date, include_runs=True)})
            else:
                offset = int(query.get("offset", ["0"])[0])
                limit = int(query.get("limit", ["30"])[0])
                task_id = query.get("task_id", [""])[0] or None
                status = query.get("status", [""])[0] or None
                detail = query.get("detail", ["0"])[0] in {"1", "true", "yes"}
                self.send_json(paginated_runs(days, offset=offset, limit=limit, task_id=task_id, status=status, detail=detail))
        elif parsed.path == "/api/run-detail":
            run_id = query.get("run_id", [""])[0]
            self.send_json(run_detail(run_id))
        elif parsed.path == "/api/health":
            self.send_json({"ok": True, "generated_at": now().isoformat(), "state_dir": str(STATE_DIR), "dates": available_dates(), "active_run": read_json(ACTIVE_FILE, None)})
        else:
            self.send_error(404, "not found")

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{now().isoformat()} {self.address_string()} {fmt % args}")

    def send_json(self, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_text(self, text: str, content_type: str) -> None:
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path, content_type: str) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(404, "not found")
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Owl task-service read-only web analytics")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--days", type=int, default=7, help="Used only by --check")
    parser.add_argument("--check", action="store_true", help="Print summary JSON and exit")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.check:
        print(json.dumps(dashboard_data(args.days), ensure_ascii=False, indent=2))
        return
    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"Owl task dashboard listening on http://{args.host}:{args.port}")
    print(f"Workspace: {WORKSPACE}")
    server.serve_forever()


if __name__ == "__main__":
    main()
