#!/usr/bin/env python3
"""Owl task dispatch service.

Local CLI service for Owl's nightly tasks. It owns task selection, run state,
progress events, delivery records, and daily summaries.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
import random
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any


WORKSPACE = Path(__file__).resolve().parents[1]
STATE_DIR = WORKSPACE / "state" / "task-service"
RUNS_DIR = STATE_DIR / "runs"
LOGS_DIR = STATE_DIR / "logs"
TASKS_FILE = STATE_DIR / "tasks.json"
ACTIVE_FILE = STATE_DIR / "active-run.json"
NOTIFICATIONS_FILE = STATE_DIR / "notifications.json"
LOCK_FILE = STATE_DIR / ".lock"
MEMORY_DIR = WORKSPACE / "memory"
REPORTS_DIR = WORKSPACE / "Obsidian" / "Work" / "Owl" / "reports"
RESEARCH_DIR = WORKSPACE / "Obsidian" / "Work" / "Research"
QUALITY_GATE_SCRIPT = WORKSPACE / "scripts" / "owl-report-quality-gate.py"
CHART_GATE_SCRIPT = WORKSPACE / "skills" / "owl-chart" / "scripts" / "owl-chart-check.py"
FINANCE_ALERT_GATE_SCRIPT = WORKSPACE / "scripts" / "owl-finance-alert-check.py"
TZ = dt.timezone(dt.timedelta(hours=8))

PRIORITY_WEIGHTS = {"P0": 60, "P1": 25, "P2": 10, "P3": 5}
FORCE_SKIPPED_CYCLES = 5
TERMINAL_RUN_EVENTS = {"run_completed", "run_failed"}
ACTIVE_ACTIVITY_EVENTS = {"run_started", "progress", "artifact_added", "issue_added", "quality_gate", "source_status"}
STALE_RUN_MINUTES = 50
PUSH_IDLE_MINUTES = 30
PUSH_COOLDOWN_MINUTES = 30
PUSH_MAX_COUNT = 3
AUTO_FAIL_IDLE_MINUTES = 50
FAILED_RETRY_MINUTES = 10
NON_TRADING_DAY_WEIGHT_FACTOR = 0.25
NIGHT_SLOT_HOURS = [22, 23, 0, 1, 2, 3, 4, 5, 6, 7]
RESEARCH_SKILLS = {
    "owl-close-reading",
    "owl-deep-research",
    "owl-financial-research",
    "owl-gold-research",
    "owl-hermes-ecosystem",
    "owl-megacap-equity-research",
    "owl-report",
    "owl-research",
    "owl-rss-daily-workflow",
}
CHART_REQUIREMENTS = {
    "owl-financial-research": 3,
    "owl-gold-research": 2,
    "owl-megacap-equity-research": 2,
}
CHART_TABLE_LIMITS = {
    "owl-financial-research": 6,
    "owl-gold-research": 5,
    "owl-megacap-equity-research": 6,
}
FINANCE_ALERT_SKILLS = {
    "owl-financial-research",
    "owl-gold-research",
    "owl-megacap-equity-research",
}
SOURCE_ALIASES = {
    "x-twitter": ("x-twitter", "x/twitter", "twitter", "x.com"),
    "reddit": ("reddit", "reddit.com"),
    "v2ex": ("v2ex", "v2ex.com"),
    "polymarket": ("polymarket", "gamma api", "clob api"),
    "github": ("github", "github.com"),
    "bailian": ("bailian", "百炼"),
}
LEGACY_SOURCE_BOOTSTRAP = {"x-twitter", "reddit", "v2ex", "polymarket"}


def now() -> dt.datetime:
    return dt.datetime.now(TZ).replace(microsecond=0)


def today() -> str:
    return now().strftime("%Y-%m-%d")


def iso(ts: dt.datetime | None = None) -> str:
    return (ts or now()).isoformat()


def parse_time(value: str | None) -> dt.datetime | None:
    if not value or value in {"-", "now", "unknown"}:
        return None
    raw = value.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = dt.datetime.strptime(raw, fmt)
            return parsed.replace(tzinfo=TZ)
        except ValueError:
            pass
    try:
        parsed = dt.datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=TZ)
        return parsed.astimezone(TZ)
    except ValueError:
        return None


def due_at(task: dict[str, Any], base: dt.datetime | None = None) -> str:
    base = base or now()
    daily_at = task.get("schedule", {}).get("daily_at")
    if daily_at:
        hour, minute = [int(part) for part in str(daily_at).split(":", 1)]
        candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= base:
            candidate += dt.timedelta(days=1)
        return candidate.isoformat()
    every = task.get("schedule", {}).get("every_hours")
    if every:
        return (base + dt.timedelta(hours=int(every))).isoformat()
    return (base + dt.timedelta(hours=8)).isoformat()


def json_out(payload: dict[str, Any], code: int = 0) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    raise SystemExit(code)


def json_safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): json_safe(val) for key, val in value.items() if key != "func"}
    return str(value)


def service_log(action: str, **fields: Any) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "ts": iso(),
        "action": action,
        **{key: json_safe(value) for key, value in fields.items()},
    }
    with (LOGS_DIR / f"{today()}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


@contextlib.contextmanager
def locked() -> Any:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("w", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def load_notifications() -> dict[str, Any]:
    data = read_json(NOTIFICATIONS_FILE, {"version": 1, "runs": {}})
    data.setdefault("version", 1)
    data.setdefault("runs", {})
    return data


def save_notifications(data: dict[str, Any]) -> None:
    write_json(NOTIFICATIONS_FILE, data)


def load_tasks() -> dict[str, Any]:
    data = read_json(TASKS_FILE, {"version": 1, "tasks": []})
    data.setdefault("version", 1)
    data.setdefault("tasks", [])
    return data


def save_tasks(data: dict[str, Any]) -> None:
    write_json(TASKS_FILE, data)


def task_by_id(data: dict[str, Any], task_id: str) -> dict[str, Any] | None:
    return next((task for task in data["tasks"] if task.get("id") == task_id), None)


TASK_DEFINITION_FIELDS = {
    "title",
    "agent",
    "priority",
    "weight",
    "schedule",
    "night_window",
    "description",
    "sources",
    "acceptance",
    "skills",
    "notes",
    "allow_multiple_per_night",
    "market_sensitive",
}
TASK_RUNTIME_FIELDS = {
    "status",
    "last_run",
    "last_summary",
    "next_due",
    "fail_count",
    "value_score",
    "skipped_cycles",
}


def read_task_payload(path: str) -> dict[str, Any]:
    payload = read_json(Path(path), None)
    if not isinstance(payload, dict):
        json_out({"ok": False, "error": "task payload must be a JSON object", "file": path}, 1)
    return payload


def validate_schedule(schedule: Any) -> list[str]:
    if not isinstance(schedule, dict):
        return ["schedule must be an object"]
    errors: list[str] = []
    daily_at = schedule.get("daily_at")
    every_hours = schedule.get("every_hours")
    if bool(daily_at) == bool(every_hours):
        errors.append("schedule must define exactly one of daily_at or every_hours")
    if daily_at:
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(daily_at)):
            errors.append("schedule.daily_at must use HH:MM")
        grace = schedule.get("grace_minutes", 90)
        if not isinstance(grace, int) or grace < 0:
            errors.append("schedule.grace_minutes must be a non-negative integer")
    if every_hours and (not isinstance(every_hours, int) or every_hours <= 0):
        errors.append("schedule.every_hours must be a positive integer")
    unknown = set(schedule) - {"daily_at", "grace_minutes", "every_hours"}
    if unknown:
        errors.append("unsupported schedule fields: " + ", ".join(sorted(unknown)))
    return errors


def validate_task_definition(task: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    task_id = task.get("id")
    if not isinstance(task_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", task_id):
        errors.append("id must match [a-z0-9][a-z0-9-]*")
    for field in ("title", "agent", "description"):
        if not isinstance(task.get(field), str) or not task[field].strip():
            errors.append(f"{field} must be a non-empty string")
    if task.get("priority") not in PRIORITY_WEIGHTS:
        errors.append("priority must be one of P0, P1, P2, P3")
    if not isinstance(task.get("weight"), int) or int(task.get("weight") or 0) <= 0:
        errors.append("weight must be a positive integer")
    errors.extend(validate_schedule(task.get("schedule")))
    for field in ("sources", "acceptance", "skills", "notes"):
        value = task.get(field)
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            errors.append(f"{field} must be a list of strings")
    if not task.get("acceptance"):
        errors.append("acceptance must not be empty")
    if not task.get("skills"):
        errors.append("skills must not be empty")
    if not isinstance(task.get("night_window"), bool):
        errors.append("night_window must be boolean")
    if "market_sensitive" in task and not isinstance(task.get("market_sensitive"), bool):
        errors.append("market_sensitive must be boolean")
    return errors


def task_for_add(payload: dict[str, Any]) -> dict[str, Any]:
    task_id = payload.get("id")
    definition = {
        "id": task_id,
        "title": payload.get("title"),
        "agent": payload.get("agent", "owl"),
        "priority": payload.get("priority", "P2"),
        "weight": payload.get("weight", PRIORITY_WEIGHTS.get(payload.get("priority", "P2"), 10)),
        "schedule": payload.get("schedule", {"every_hours": 24}),
        "night_window": payload.get("night_window", True),
        "description": payload.get("description"),
        "sources": payload.get("sources", []),
        "acceptance": payload.get("acceptance", []),
        "skills": payload.get("skills", []),
        "notes": payload.get("notes", []),
    }
    if "allow_multiple_per_night" in payload:
        definition["allow_multiple_per_night"] = bool(payload["allow_multiple_per_night"])
    if "market_sensitive" in payload:
        definition["market_sensitive"] = payload["market_sensitive"]
    errors = validate_task_definition(definition)
    unsupported = set(payload) - ({"id"} | TASK_DEFINITION_FIELDS)
    if unsupported:
        errors.append("unsupported task fields: " + ", ".join(sorted(unsupported)))
    if errors:
        json_out({"ok": False, "error": "invalid task definition", "details": errors}, 1)
    definition.update(
        {
            "status": "ready",
            "last_run": None,
            "last_summary": None,
            "next_due": iso(),
            "fail_count": 0,
            "value_score": 3,
            "skipped_cycles": FORCE_SKIPPED_CYCLES,
        }
    )
    return definition


def cmd_task_list(args: argparse.Namespace) -> None:
    with locked():
        tasks = load_tasks()["tasks"]
    if args.agent:
        tasks = [task for task in tasks if task.get("agent") == args.agent]
    if args.priority:
        tasks = [task for task in tasks if task.get("priority") == args.priority]
    if args.status:
        tasks = [task for task in tasks if task.get("status") == args.status]
    compact = [
        {
            "id": task.get("id"),
            "title": task.get("title"),
            "agent": task.get("agent"),
            "priority": task.get("priority"),
            "weight": task.get("weight"),
            "schedule": task.get("schedule"),
            "status": task.get("status"),
            "next_due": task.get("next_due"),
            "last_run": task.get("last_run"),
            "skipped_cycles": task.get("skipped_cycles"),
        }
        for task in sorted(tasks, key=lambda item: (item.get("priority") or "P9", item.get("id") or ""))
    ]
    json_out({"ok": True, "task_count": len(compact), "tasks": compact})


def cmd_task_show(args: argparse.Namespace) -> None:
    with locked():
        task = task_by_id(load_tasks(), args.task_id)
    if not task:
        json_out({"ok": False, "error": f"unknown task: {args.task_id}"}, 1)
    json_out({"ok": True, "task": task})


def cmd_task_add(args: argparse.Namespace) -> None:
    payload = read_task_payload(args.file)
    task = task_for_add(payload)
    with locked():
        data = load_tasks()
        if task_by_id(data, task["id"]):
            json_out({"ok": False, "error": f"task already exists: {task['id']}"}, 1)
        data["tasks"].append(task)
        save_tasks(data)
        service_log("task_added", task_id=task["id"], definition_file=args.file, task=task)
    json_out({"ok": True, "status": "added", "task": task})


def cmd_task_update(args: argparse.Namespace) -> None:
    patch = read_task_payload(args.file)
    forbidden = set(patch) & ({"id"} | TASK_RUNTIME_FIELDS)
    unknown = set(patch) - TASK_DEFINITION_FIELDS
    errors = []
    if forbidden:
        errors.append("runtime/id fields require dedicated commands: " + ", ".join(sorted(forbidden)))
    if unknown:
        errors.append("unsupported task fields: " + ", ".join(sorted(unknown)))
    if errors:
        json_out({"ok": False, "error": "invalid task patch", "details": errors}, 1)
    with locked():
        data = load_tasks()
        task = task_by_id(data, args.task_id)
        if not task:
            json_out({"ok": False, "error": f"unknown task: {args.task_id}"}, 1)
        candidate = {**task, **patch}
        validation_errors = validate_task_definition(candidate)
        if validation_errors:
            json_out({"ok": False, "error": "invalid updated task", "details": validation_errors}, 1)
        previous = {key: task.get(key) for key in patch}
        task.update(patch)
        if "schedule" in patch:
            task["next_due"] = due_at(task)
        save_tasks(data)
        service_log("task_updated", task_id=args.task_id, previous=previous, patch=patch)
    json_out({"ok": True, "status": "updated", "task": task, "changed_fields": sorted(patch)})


def cmd_task_status(args: argparse.Namespace) -> None:
    with locked():
        data = load_tasks()
        task = task_by_id(data, args.task_id)
        if not task:
            json_out({"ok": False, "error": f"unknown task: {args.task_id}"}, 1)
        previous = task.get("status")
        task["status"] = args.status
        if args.status == "ready":
            task["night_window"] = True
            task["next_due"] = iso() if args.due_now and not task.get("schedule", {}).get("daily_at") else due_at(task)
        elif args.status in {"paused", "disabled"}:
            task["night_window"] = False
        note = f"task-status {previous}->{args.status}: {args.reason}"
        task.setdefault("notes", []).append(note)
        save_tasks(data)
        service_log("task_status_changed", task_id=args.task_id, previous=previous, status=args.status, reason=args.reason)
    json_out({"ok": True, "status": "status-updated", "task": task})


def run_file(date: str | None = None) -> Path:
    return RUNS_DIR / f"{date or today()}.jsonl"


def append_event(event: dict[str, Any]) -> None:
    event = {"ts": iso(), **event}
    path = run_file(event["ts"][:10])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    service_log("event_appended", event_type=event.get("event"), run_id=event.get("run_id"), path=str(path), event=event)


def read_events(date: str) -> list[dict[str, Any]]:
    path = run_file(date)
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                events.append(json.loads(line))
    return events


def run_events(run_id: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in sorted(RUNS_DIR.glob("*.jsonl")):
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                event = json.loads(line)
                if event.get("run_id") == run_id:
                    events.append(event)
    return events


def all_events() -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in sorted(RUNS_DIR.glob("*.jsonl")):
        events.extend(read_events(path.stem))
    return sorted(events, key=lambda event: event.get("ts") or "")


def normalize_source_name(value: str) -> str:
    normalized = value.strip().lower()
    for source, aliases in SOURCE_ALIASES.items():
        if normalized == source or any(alias in normalized for alias in aliases):
            return source
    return re.sub(r"[^a-z0-9.-]+", "-", normalized).strip("-") or "unknown"


def source_health(source: str | None = None, lookback: int = 3) -> dict[str, Any]:
    selected = normalize_source_name(source) if source else None
    grouped: dict[str, list[dict[str, Any]]] = {}
    for event in all_events():
        candidates: list[tuple[str, str]] = []
        if event.get("event") == "source_status" and event.get("source"):
            candidates.append((str(event["source"]), str(event.get("status") or "unknown")))
        elif event.get("event") == "issue_added":
            if event.get("source") and event.get("source_status"):
                candidates.append((str(event["source"]), str(event["source_status"])))
            else:
                note = str(event.get("note") or "").lower()
                failure_clauses = [
                    clause
                    for clause in re.split(r";|。|；|\n|\.\s+", note)
                    if re.search(
                        r"login wall|timeout|timed out|unavailable|failed|no results|不可用|失败|超时|直连.*(?:失败|超时)",
                        clause,
                        re.IGNORECASE,
                    )
                ]
                for clause in failure_clauses:
                    for source_name, aliases in SOURCE_ALIASES.items():
                        if source_name in LEGACY_SOURCE_BOOTSTRAP and any(alias in clause for alias in aliases):
                            candidates.append((source_name, "unavailable"))
        for raw_source, status in dict.fromkeys(candidates):
            source_name = normalize_source_name(raw_source)
            if selected and source_name != selected:
                continue
            normalized_event = {**event, "source": source_name, "status": status}
            grouped.setdefault(source_name, []).append(normalized_event)
    sources = []
    for source_name, events in sorted(grouped.items()):
        recent = events[-lookback:]
        consecutive_failures = 0
        for event in reversed(events):
            if event.get("status") not in {"unavailable", "failed"}:
                break
            consecutive_failures += 1
        circuit = "open" if consecutive_failures >= lookback else "closed"
        sources.append(
            {
                "source": source_name,
                "circuit": circuit,
                "consecutive_failures": consecutive_failures,
                "lookback": lookback,
                "recent": [
                    {
                        "ts": event.get("ts"),
                        "run_id": event.get("run_id"),
                        "status": event.get("status"),
                        "note": event.get("note"),
                    }
                    for event in recent
                ],
            }
        )
    if selected and not sources:
        sources.append(
            {
                "source": selected,
                "circuit": "unknown",
                "consecutive_failures": 0,
                "lookback": lookback,
                "recent": [],
            }
        )
    return {"ok": True, "source": selected, "lookback": lookback, "sources": sources}


def registered_research_paths() -> set[str]:
    return {
        event.get("path")
        for path in RUNS_DIR.glob("*.jsonl")
        for event in read_events(path.stem)
        if event.get("event") == "artifact_added" and event.get("artifact_type") == "research" and event.get("path")
    }


def active_run() -> dict[str, Any] | None:
    active = read_json(ACTIVE_FILE, None)
    if not active:
        return None
    events = run_events(active.get("run_id", ""))
    if any(event.get("event") in TERMINAL_RUN_EVENTS for event in events):
        ACTIVE_FILE.unlink(missing_ok=True)
        return None
    return enrich_active_run(active, events)


def last_activity_event(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(
        (event for event in reversed(events) if event.get("event") in ACTIVE_ACTIVITY_EVENTS),
        events[0] if events else {},
    )


def enrich_active_run(active: dict[str, Any], events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    events = events if events is not None else run_events(active.get("run_id", ""))
    started = parse_time(active.get("started_at"))
    last_event = last_activity_event(events)
    last_event_at = parse_time(last_event.get("ts"))
    reference = last_event_at or started
    age_minutes = int((now() - started).total_seconds() // 60) if started else None
    idle_minutes = int((now() - reference).total_seconds() // 60) if reference else None
    enriched = dict(active)
    enriched.update(
        {
            "age_minutes": age_minutes,
            "idle_minutes": idle_minutes,
            "last_event": last_event.get("event") or "unknown",
            "last_event_at": last_event.get("ts"),
            "stale_after_minutes": STALE_RUN_MINUTES,
            "stale": idle_minutes is not None and idle_minutes >= STALE_RUN_MINUTES,
        }
    )
    return enriched


def touch_daily_files(date: str | None = None) -> tuple[Path, Path, Path]:
    date = date or today()
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    memory = MEMORY_DIR / f"{date}.md"
    outputs = REPORTS_DIR / f"outputs-{date}.md"
    issues = REPORTS_DIR / f"issues-{date}.md"
    if not memory.exists():
        memory.write_text(f"# {date} Memory Log\n\n", encoding="utf-8")
    if not outputs.exists():
        outputs.write_text(
            f"# Owl 产出索引 | {date}\n\n"
            "> Generated by owl-task-service.\n\n"
            "| 开始 | 结束 | 任务 | 状态 | 工具 | 网站/API/文件 | Research | Issues |\n"
            "|------|------|------|------|------|---------------|----------|--------|\n",
            encoding="utf-8",
        )
    elif "| 开始 | 结束 | 任务 | 状态 | 工具 | 网站/API/文件 | Research | Issues |" not in outputs.read_text(encoding="utf-8"):
        with outputs.open("a", encoding="utf-8") as fh:
            fh.write(
                "\n| 开始 | 结束 | 任务 | 状态 | 工具 | 网站/API/文件 | Research | Issues |\n"
                "|------|------|------|------|------|---------------|----------|--------|\n"
            )
    if not issues.exists():
        issues.write_text(f"# Owl 问题记录 | {date}\n\n> Generated by owl-task-service.\n", encoding="utf-8")
    return memory, outputs, issues


def is_due(task: dict[str, Any], ts: dt.datetime) -> bool:
    if task.get("status") in {"paused", "broken", "disabled"}:
        return False
    due = parse_time(task.get("next_due"))
    if task.get("schedule", {}).get("daily_at"):
        if due is None:
            return True
        grace = int(task.get("schedule", {}).get("grace_minutes") or 90)
        return due <= ts <= due + dt.timedelta(minutes=grace)
    return due is None or due <= ts


def approximate_trading_day(ts: dt.datetime) -> bool:
    """Use a lightweight weekday heuristic for the market session being reviewed."""
    market_date = ts.date() if ts.hour >= 8 else (ts - dt.timedelta(days=1)).date()
    return market_date.weekday() < 5


def is_market_sensitive_task(task: dict[str, Any]) -> bool:
    return bool(task.get("market_sensitive", False))


def effective_task_weight(task: dict[str, Any], ts: dt.datetime | None = None) -> tuple[int, str]:
    ts = ts or now()
    base = int(task.get("weight") or PRIORITY_WEIGHTS.get(task.get("priority"), 5))
    if is_market_sensitive_task(task) and not approximate_trading_day(ts):
        return max(1, round(base * NON_TRADING_DAY_WEIGHT_FACTOR)), "approx-non-trading-day"
    return max(1, base), "normal"


def dispatch_sort_key(task: dict[str, Any], ts: dt.datetime | None = None) -> tuple[int, int, str, str]:
    effective_weight, _ = effective_task_weight(task, ts)
    return (
        -effective_weight,
        -int(task.get("skipped_cycles") or 0),
        task.get("next_due") or "",
        task.get("id") or "",
    )


def normalize_fixed_schedules(data: dict[str, Any], ts: dt.datetime | None = None) -> bool:
    ts = ts or now()
    changed = False
    for task in data.get("tasks", []):
        schedule = task.get("schedule", {})
        if not schedule.get("daily_at") or task.get("status") in {"paused", "broken", "disabled"}:
            continue
        due = parse_time(task.get("next_due"))
        grace = int(schedule.get("grace_minutes") or 90)
        if due is None:
            task["next_due"] = due_at(task, ts - dt.timedelta(days=1))
            changed = True
            continue
        if ts > due + dt.timedelta(minutes=grace):
            task["skipped_cycles"] = int(task.get("skipped_cycles") or 0) + 1
            task["next_due"] = due_at(task, due)
            changed = True
    return changed


def current_night_completed_task_ids(ts: dt.datetime | None = None) -> set[str]:
    ts = ts or now()
    if ts.hour >= 22:
        start = ts.replace(hour=22, minute=0, second=0, microsecond=0)
    else:
        start = (ts - dt.timedelta(days=1)).replace(hour=22, minute=0, second=0, microsecond=0)
    completed: set[str] = set()
    starts: dict[str, dict[str, Any]] = {}
    dates = sorted({start.strftime("%Y-%m-%d"), ts.strftime("%Y-%m-%d")})
    events = sorted(
        (event for date in dates for event in read_events(date)),
        key=lambda event: event.get("ts") or "",
    )
    for event in events:
            run_id = event.get("run_id")
            event_ts = parse_time(event.get("ts"))
            if not run_id or not event_ts or event_ts < start or event_ts > ts:
                continue
            if event.get("event") == "run_started":
                starts[run_id] = event
            if event.get("event") == "run_completed" and event.get("status") in {"pass", "needs-review", "skipped"}:
                task_id = (starts.get(run_id) or {}).get("task_id")
                if task_id:
                    completed.add(task_id)
    return completed


def dispatch_snapshot(tasks: list[dict[str, Any]], agent: str) -> dict[str, Any]:
    ts = now()
    completed_this_night = current_night_completed_task_ids(ts)
    candidates = [
        t for t in tasks
        if t.get("agent", "owl") == agent and t.get("status") not in {"paused", "broken", "disabled"}
    ]
    ready = [
        t for t in candidates
        if is_due(t, ts) and (t.get("id") not in completed_this_night or t.get("allow_multiple_per_night"))
    ]
    starved = [t for t in ready if int(t.get("skipped_cycles") or 0) >= FORCE_SKIPPED_CYCLES]

    def compact(task: dict[str, Any]) -> dict[str, Any]:
        effective_weight, weight_reason = effective_task_weight(task, ts)
        return {
            "id": task.get("id"),
            "title": task.get("title"),
            "priority": task.get("priority"),
            "next_due": task.get("next_due"),
            "last_run": task.get("last_run"),
            "skipped_cycles": int(task.get("skipped_cycles") or 0),
            "value_score": task.get("value_score"),
            "status": task.get("status"),
            "effective_weight": effective_weight,
            "weight_reason": weight_reason,
            "approx_trading_day": approximate_trading_day(ts),
        }

    return {
        "candidate_count": len(candidates),
        "ready_count": len(ready),
        "overdue_count": len(ready),
        "starved_count": len(starved),
        "force_skipped_cycles": FORCE_SKIPPED_CYCLES,
        "completed_this_night": sorted(completed_this_night),
        "ready_tasks": sorted(
            [compact(task) for task in ready],
            key=lambda item: (
                -int(item.get("effective_weight") or 0),
                -int(item.get("skipped_cycles") or 0),
                item.get("next_due") or "",
                item.get("id") or "",
            ),
        ),
        "starved_tasks": sorted(
            [compact(task) for task in starved],
            key=lambda item: (
                -int(item.get("effective_weight") or 0),
                -int(item.get("skipped_cycles") or 0),
                item.get("next_due") or "",
                item.get("id") or "",
            ),
        ),
    }


def choose_task(tasks: list[dict[str, Any]], agent: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    snapshot = dispatch_snapshot(tasks, agent)
    ready_ids = {item["id"] for item in snapshot["ready_tasks"]}
    starved_ids = {item["id"] for item in snapshot["starved_tasks"]}
    ready = [t for t in tasks if t.get("id") in ready_ids]
    starved = [t for t in tasks if t.get("id") in starved_ids]
    meta = {key: snapshot[key] for key in ("ready_count", "overdue_count", "starved_count", "candidate_count", "completed_this_night")}
    meta["selected_reason"] = None
    meta["ready_tasks"] = snapshot["ready_tasks"]
    meta["starved_tasks"] = snapshot["starved_tasks"]
    fixed = [t for t in ready if t.get("schedule", {}).get("daily_at")]
    if fixed:
        selected = sorted(fixed, key=lambda t: (t.get("next_due") or "", -int(t.get("weight") or 0)))[0]
        meta["selected_reason"] = "fixed-schedule"
        return selected, meta
    if starved:
        selected = sorted(starved, key=dispatch_sort_key)[0]
        meta["selected_reason"] = "starved"
        return selected, meta
    if not ready:
        return None, meta
    pool: list[dict[str, Any]] = []
    for task in ready:
        effective_weight, _ = effective_task_weight(task)
        pool.extend([task] * effective_weight)
    selected = random.choice(pool) if pool else ready[0]
    meta["selected_reason"] = "weighted"
    return selected, meta


def cmd_next(args: argparse.Namespace) -> None:
    with locked():
        data = load_tasks()
        if normalize_fixed_schedules(data):
            save_tasks(data)
        active = active_run()
        if active:
            service_log("dispatch_blocked_active_run", agent=args.agent, active_run=active)
            json_out({"ok": True, "status": "active-run", "active_run": active})
        task, meta = choose_task(data["tasks"], args.agent)
        if not task:
            append_event({"event": "dispatch_empty", "agent": args.agent, **meta})
            service_log("dispatch_empty", agent=args.agent, meta=meta)
            json_out({"ok": True, "status": "empty-ok", **meta})
        service_log("dispatch_selected", agent=args.agent, task_id=task.get("id"), task_title=task.get("title"), meta=meta)
        json_out({"ok": True, "status": "selected", "task": task, **meta})


def cmd_start(args: argparse.Namespace) -> None:
    with locked():
        data = load_tasks()
        active = active_run()
        if active:
            json_out({"ok": False, "error": "active run exists", "active_run": active}, 1)
        task = task_by_id(data, args.task_id)
        if not task:
            json_out({"ok": False, "error": f"unknown task: {args.task_id}"}, 1)
        run_id = str(uuid.uuid4())
        run = {
            "run_id": run_id,
            "task_id": task["id"],
            "task_title": task["title"],
            "agent": args.agent,
            "started_at": iso(),
            "status": "running",
        }
        touch_daily_files(run["started_at"][:10])
        ACTIVE_FILE.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ready_ids = {item["id"] for item in dispatch_snapshot(data["tasks"], args.agent)["ready_tasks"]}
        for other in data["tasks"]:
            if other.get("id") != task["id"] and other.get("id") in ready_ids:
                other["skipped_cycles"] = int(other.get("skipped_cycles") or 0) + 1
        save_tasks(data)
        append_event({"event": "run_started", **run})
        service_log("run_started", run=run)
    json_out({"ok": True, "run": run})


def require_run(run_id: str) -> list[dict[str, Any]]:
    events = run_events(run_id)
    if not events:
        json_out({"ok": False, "error": f"unknown run: {run_id}"}, 1)
    return events


def cmd_progress(args: argparse.Namespace) -> None:
    with locked():
        require_run(args.run_id)
        append_event(
            {
                "event": "progress",
                "run_id": args.run_id,
                "phase": args.phase,
                "tool": args.tool,
                "target": args.target,
                "note": args.note,
            }
        )
        service_log("progress_recorded", run_id=args.run_id, phase=args.phase, tool=args.tool, target=args.target, note=args.note)
    json_out({"ok": True, "run_id": args.run_id})


def cmd_source_status(args: argparse.Namespace) -> None:
    source = normalize_source_name(args.source)
    with locked():
        require_run(args.run_id)
        event = {
            "event": "source_status",
            "run_id": args.run_id,
            "source": source,
            "status": args.status,
            "note": args.note,
        }
        append_event(event)
        service_log("source_status_recorded", **event)
        health = source_health(source, args.lookback)
    json_out({"ok": True, "run_id": args.run_id, "source": source, "status": args.status, "health": health})


def cmd_source_health(args: argparse.Namespace) -> None:
    with locked():
        payload = source_health(args.source, args.lookback)
        service_log("source_health_checked", source=args.source, lookback=args.lookback, payload=payload)
    json_out(payload)


def cmd_artifact(args: argparse.Namespace) -> None:
    with locked():
        require_run(args.run_id)
        append_event({"event": "artifact_added", "run_id": args.run_id, "artifact_type": args.type, "path": args.path, "note": args.note})
        service_log("artifact_recorded", run_id=args.run_id, artifact_type=args.type, path=args.path, note=args.note)
        repaired = repair_delivery_research_if_needed(args.run_id) if args.type == "research" else False
    json_out({"ok": True, "run_id": args.run_id, "path": args.path, "delivery_repaired": repaired})


def resolve_workspace_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = WORKSPACE / path
    return path


def latest_research_artifact(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next(
        (
            event
            for event in reversed(events)
            if event.get("event") == "artifact_added" and event.get("artifact_type") in {"research", "report"}
        ),
        None,
    )


def report_quality_gate(path: Path, profile: str) -> dict[str, Any]:
    if not path.is_file():
        return {"ok": False, "path": str(path), "profile": profile, "metrics": {}, "failures": ["file missing"]}
    try:
        completed = subprocess.run(
            [sys.executable, str(QUALITY_GATE_SCRIPT), str(path), "--profile", profile],
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "path": str(path),
            "profile": profile,
            "metrics": {},
            "failures": ["quality gate timed out after 30 seconds"],
            "exit_code": 124,
        }
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "ok": False,
            "path": str(path),
            "profile": profile,
            "metrics": {},
            "failures": [f"quality gate output was not JSON: {completed.stderr.strip() or completed.stdout.strip()}"],
        }
    payload["exit_code"] = completed.returncode
    return payload


def chart_requirement(task: dict[str, Any]) -> int:
    skills = set(task.get("skills") or [])
    return max((minimum for skill, minimum in CHART_REQUIREMENTS.items() if skill in skills), default=0)


def chart_table_limit(task: dict[str, Any]) -> int | None:
    skills = set(task.get("skills") or [])
    limits = [maximum for skill, maximum in CHART_TABLE_LIMITS.items() if skill in skills]
    return min(limits) if limits else None


def finance_alert_required(task: dict[str, Any]) -> bool:
    return bool(FINANCE_ALERT_SKILLS.intersection(task.get("skills") or []))


def chart_quality_gate(path: Path, min_charts: int, max_tables: int | None = None) -> dict[str, Any]:
    command = [
        sys.executable,
        str(CHART_GATE_SCRIPT),
        str(path),
        "--min-charts",
        str(min_charts),
        "--require-table-fallback",
    ]
    if max_tables is not None:
        command.extend(["--max-tables", str(max_tables)])
    try:
        completed = subprocess.run(
            command,
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "metrics": {}, "failures": ["chart gate timed out after 15 seconds"], "exit_code": 124}
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "ok": False,
            "metrics": {},
            "failures": [f"chart gate output was not JSON: {completed.stderr.strip() or completed.stdout.strip()}"],
        }
    payload["exit_code"] = completed.returncode
    return payload


def finance_alert_quality_gate(path: Path) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            [sys.executable, str(FINANCE_ALERT_GATE_SCRIPT), str(path)],
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "metrics": {}, "failures": ["finance alert gate timed out after 15 seconds"], "exit_code": 124}
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "ok": False,
            "metrics": {},
            "failures": [f"finance alert gate output was not JSON: {completed.stderr.strip() or completed.stdout.strip()}"],
        }
    payload["exit_code"] = completed.returncode
    return payload


def cmd_quality_check(args: argparse.Namespace) -> None:
    with locked():
        events = require_run(args.run_id)
        start = next(event for event in events if event.get("event") == "run_started")
        task = task_by_id(load_tasks(), str(start.get("task_id"))) or {}
        artifact = latest_research_artifact(events)
        if not artifact:
            result = {
                "ok": False,
                "path": None,
                "profile": args.profile,
                "metrics": {},
                "failures": ["no research/report artifact registered"],
            }
        else:
            artifact_path = resolve_workspace_path(str(artifact.get("path")))
            result = report_quality_gate(artifact_path, args.profile)
            required_charts = chart_requirement(task)
            if required_charts:
                max_tables = chart_table_limit(task)
                chart_result = chart_quality_gate(artifact_path, required_charts, max_tables)
                result.setdefault("metrics", {})["chart_gate"] = chart_result.get("metrics", {})
                result["chart_requirement"] = required_charts
                result["chart_table_limit"] = max_tables
                if not chart_result.get("ok"):
                    result["ok"] = False
                    result.setdefault("failures", []).extend(
                        f"chart: {failure}" for failure in chart_result.get("failures", [])
                    )
            if finance_alert_required(task):
                alert_result = finance_alert_quality_gate(artifact_path)
                result.setdefault("metrics", {})["finance_alert_gate"] = alert_result.get("metrics", {})
                result["finance_alert_required"] = True
                if not alert_result.get("ok"):
                    result["ok"] = False
                    result.setdefault("failures", []).extend(
                        f"finance_alert: {failure}" for failure in alert_result.get("failures", [])
                    )
        append_event(
            {
                "event": "quality_gate",
                "run_id": args.run_id,
                "gate": "report-quality",
                "status": "pass" if result.get("ok") else "fail",
                "artifact": artifact.get("path") if artifact else None,
                "profile": args.profile,
                "metrics": result.get("metrics", {}),
                "failures": result.get("failures", []),
            }
        )
        service_log("report_quality_checked", run_id=args.run_id, artifact=artifact, result=result)
    json_out({"ok": bool(result.get("ok")), "run_id": args.run_id, "result": result})


def cmd_issue(args: argparse.Namespace) -> None:
    with locked():
        events = require_run(args.run_id)
        start = next(e for e in events if e.get("event") == "run_started")
        date = start["ts"][:10]
        _, _, issues = touch_daily_files(date)
        source = normalize_source_name(args.source) if args.source else None
        append_event(
            {
                "event": "issue_added",
                "run_id": args.run_id,
                "issue_type": args.type,
                "severity": args.severity,
                "note": args.note,
                "source": source,
                "source_status": args.source_status,
            }
        )
        with issues.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\n## {now().strftime('%H:%M')} | {start.get('task_title')}\n\n"
                f"- Type: {args.type}\n"
                f"- Severity: {args.severity}\n"
                f"- Run: `{args.run_id}`\n"
                + (f"- Source: `{source}` ({args.source_status or 'unspecified'})\n" if source else "")
                + f"- Note: {args.note}\n"
            )
        service_log("issue_recorded", run_id=args.run_id, issue_type=args.type, severity=args.severity, note=args.note, issues_file=str(issues))
    json_out({"ok": True, "run_id": args.run_id})


def event_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    start = next((e for e in events if e.get("event") == "run_started"), {})
    terminal = next((e for e in reversed(events) if e.get("event") in TERMINAL_RUN_EVENTS), {})
    progress = [e for e in events if e.get("event") == "progress"]
    artifacts = [e for e in events if e.get("event") == "artifact_added"]
    issues = [e for e in events if e.get("event") == "issue_added"]
    tools = sorted({e.get("tool") for e in progress if e.get("tool")})
    targets = sorted({e.get("target") for e in progress if e.get("target")})
    research = next(
        (e.get("path") for e in artifacts if e.get("artifact_type") == "research"),
        next((e.get("path") for e in artifacts if e.get("artifact_type") == "report"), "n/a"),
    )
    return {
        "start": start,
        "terminal": terminal,
        "progress": progress,
        "artifacts": artifacts,
        "issues": issues,
        "tools": tools,
        "targets": targets,
        "research": research,
    }


def append_delivery_records(run_id: str, status: str, summary: str) -> dict[str, Any]:
    events = require_run(run_id)
    parts = event_summary(events)
    start = parts["start"]
    end_time = now()
    date = start["ts"][:10]
    memory, outputs, issues_file = touch_daily_files(date)
    if status not in {"pass", "skipped"} and not parts["issues"]:
        append_event(
            {
                "event": "issue_added",
                "run_id": run_id,
                "issue_type": "task-finish",
                "severity": "needs-review",
                "note": summary,
                "auto": True,
            }
        )
        with issues_file.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\n## {end_time.strftime('%H:%M')} | {start.get('task_title')}\n\n"
                "- Type: task-finish\n"
                "- Severity: needs-review\n"
                f"- Status: {status}\n"
                f"- Run: `{run_id}`\n"
                f"- Note: {summary}\n"
            )
        parts = event_summary(require_run(run_id))
    start_hhmm = parse_time(start["ts"]).strftime("%H:%M") if parse_time(start["ts"]) else "?"
    end_hhmm = end_time.strftime("%H:%M")
    tools = ", ".join(parts["tools"]) if parts["tools"] else "n/a"
    targets = ", ".join(parts["targets"]) if parts["targets"] else "local"
    research = parts["research"]
    issue_ref = f"`Obsidian/Work/Owl/reports/issues-{date}.md`" if parts["issues"] or status not in {"pass", "skipped"} else "n/a"
    duration = "?"
    start_dt = parse_time(start.get("ts"))
    if start_dt:
        duration = f"{int((end_time - start_dt).total_seconds() // 60)}m"

    with memory.open("a", encoding="utf-8") as fh:
        fh.write(
            f"\n### 任务执行记录 | {start.get('task_title')}\n\n"
            "| 字段 | 值 |\n"
            "|------|-----|\n"
            f"| **任务名** | {start.get('task_title')} |\n"
            f"| **Slug** | `{start.get('task_id')}` |\n"
            "| **触发方式** | task-service |\n"
            f"| **开始时间** | {start_hhmm} |\n"
            f"| **结束时间** | {end_hhmm} |\n"
            f"| **持续时间** | {duration} |\n"
            f"| **状态** | {status} |\n"
            f"| **Research** | `{research}` |\n\n"
            "## Human Timeline\n\n"
            "| 时间 | 阶段 | 动作 | 工具 | 网站/API/文件 | 结果 |\n"
            "|------|------|------|------|---------------|------|\n"
            f"| {start_hhmm} | start | task-service start | task-service | `{TASKS_FILE.relative_to(WORKSPACE)}` | selected |\n"
        )
        for event in parts["progress"]:
            ts = parse_time(event["ts"])
            hhmm = ts.strftime("%H:%M") if ts else "?"
            fh.write(f"| {hhmm} | {event.get('phase')} | {event.get('note')} | {event.get('tool')} | {event.get('target')} | recorded |\n")
        fh.write(
            f"| {end_hhmm} | finish | complete run | task-service | memory/outputs/issues | {status} |\n\n"
            "## Tools And Sources\n\n"
            "| 工具 | 用途 | 访问目标 | 结果 |\n"
            "|------|------|----------|------|\n"
        )
        for event in parts["progress"]:
            fh.write(f"| {event.get('tool')} | {event.get('phase')} | {event.get('target')} | {event.get('note')} |\n")
        if not parts["progress"]:
            fh.write("| task-service | dispatch/record | local files | success |\n")
        fh.write(
            "\n## Result\n\n"
            f"- {summary}\n\n"
            "## Delivery Completeness Check\n\n"
            "| Item | Status | Evidence |\n"
            "|------|--------|----------|\n"
            f"| memory | pass | `{memory.relative_to(WORKSPACE)}` |\n"
            f"| outputs | pass | `{outputs.relative_to(WORKSPACE)}` |\n"
            f"| issues | {'pass' if issue_ref != 'n/a' else 'n/a'} | {issue_ref} |\n"
            f"| Research | {'pass' if research != 'n/a' else 'n/a'} | `{research}` |\n"
            f"| task state | pass | `{TASKS_FILE.relative_to(WORKSPACE)}` |\n\n"
            f"Final: {status}\n\n"
            "---\n"
        )

    with outputs.open("a", encoding="utf-8") as fh:
        fh.write(f"| {start_hhmm} | {end_hhmm} | {start.get('task_title')} | {status} | {tools} | {targets} | `{research}` | {issue_ref} |\n")

    append_event({"event": "delivery_checked", "run_id": run_id, "memory": str(memory), "outputs": str(outputs), "issues": str(issues_file), "research": research})
    service_log(
        "delivery_written",
        run_id=run_id,
        status=status,
        memory=str(memory),
        outputs=str(outputs),
        issues=str(issues_file),
        research=research,
    )
    return {"memory": str(memory), "outputs": str(outputs), "issues": str(issues_file), "research": research}


def repair_delivery_research_if_needed(run_id: str) -> bool:
    events = require_run(run_id)
    parts = event_summary(events)
    start = parts["start"]
    terminal = parts["terminal"]
    research = parts["research"]
    if not start or not terminal or not research or research == "n/a":
        return False

    date = start["ts"][:10]
    memory, outputs, _ = touch_daily_files(date)
    if not outputs.exists():
        return False

    start_hhmm = parse_time(start["ts"]).strftime("%H:%M") if parse_time(start["ts"]) else "?"
    title = start.get("task_title")
    lines = outputs.read_text(encoding="utf-8").splitlines()
    changed = False
    updated: list[str] = []
    for line in lines:
        if not changed and line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) >= 8 and cells[0] == start_hhmm and cells[2] == title and cells[6] == "`n/a`":
                cells[6] = f"`{research}`"
                line = "| " + " | ".join(cells) + " |"
                changed = True
        updated.append(line)
    if not changed:
        return False

    outputs.write_text("\n".join(updated) + "\n", encoding="utf-8")
    memory_text = memory.read_text(encoding="utf-8") if memory.exists() else ""
    marker = f"Delivery Repair | {run_id}"
    if marker not in memory_text:
        with memory.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\n### {marker}\n\n"
                "- Type: recording-integrity\n"
                "- Reason: research artifact was registered after terminal delivery record.\n"
                f"- Action: corrected outputs Research from `n/a` to `{research}`.\n"
                f"- Task: {title}\n\n"
            )
    append_event({"event": "delivery_repaired", "run_id": run_id, "repair_type": "research-index", "research": research})
    service_log("delivery_repaired", run_id=run_id, repair_type="research-index", outputs=str(outputs), memory=str(memory), research=research)
    return True


def update_task_after_finish(run_id: str, status: str, value_score: int | None, summary: str) -> dict[str, Any]:
    data = load_tasks()
    events = require_run(run_id)
    start = next(e for e in events if e.get("event") == "run_started")
    task = task_by_id(data, start["task_id"])
    if not task:
        json_out({"ok": False, "error": f"missing task for run: {start['task_id']}"}, 1)
    task["last_run"] = iso()
    task["value_score"] = value_score if value_score is not None else int(task.get("value_score") or 3)
    task["skipped_cycles"] = 0
    if status == "pass":
        task["status"] = "pass"
        task["fail_count"] = 0
    elif status in {"needs-review", "needs-retry"}:
        task["status"] = status
    elif status in {"fail", "failed", "error"}:
        task["fail_count"] = int(task.get("fail_count") or 0) + 1
        task["status"] = "broken" if task["fail_count"] >= 3 else "failing" if task["fail_count"] >= 2 else "fail"
    else:
        task["status"] = status
    if status in {"fail", "failed", "error", "needs-retry"}:
        task["next_due"] = iso(now() + dt.timedelta(minutes=FAILED_RETRY_MINUTES))
    else:
        task["next_due"] = due_at(task)
    task["last_summary"] = summary
    save_tasks(data)
    service_log("task_state_updated", run_id=run_id, task_id=task.get("id"), status=task.get("status"), next_due=task.get("next_due"), value_score=task.get("value_score"), fail_count=task.get("fail_count"))
    return task


def task_requires_research_quality(task: dict[str, Any]) -> bool:
    return bool(RESEARCH_SKILLS.intersection(set(task.get("skills") or [])))


def quality_gate_state(events: list[dict[str, Any]], artifact: dict[str, Any] | None) -> tuple[bool, str]:
    if not artifact:
        return False, "no research/report artifact registered"
    artifact_path = artifact.get("path")
    artifact_index = max(index for index, event in enumerate(events) if event is artifact)
    gates = [
        event
        for event in events[artifact_index + 1 :]
        if event.get("event") == "quality_gate"
        and event.get("gate") == "report-quality"
        and event.get("artifact") == artifact_path
    ]
    if not gates:
        return False, "no report-quality event after the latest artifact"
    latest = gates[-1]
    if latest.get("status") != "pass":
        failures = latest.get("failures") or []
        detail = "; ".join(str(item) for item in failures[:5]) or "quality gate failed"
        return False, detail
    return True, "report-quality pass"


def cmd_complete(args: argparse.Namespace) -> None:
    with locked():
        events = require_run(args.run_id)
        start = next(event for event in events if event.get("event") == "run_started")
        data = load_tasks()
        task_definition = task_by_id(data, start.get("task_id")) or {}
        blocking_issues = [
            event for event in events
            if event.get("event") == "issue_added" and event.get("severity") in {"needs-review", "error", "critical"}
        ]
        quality_ok = True
        quality_reason = "not required"
        if args.status == "pass" and task_requires_research_quality(task_definition):
            quality_ok, quality_reason = quality_gate_state(events, latest_research_artifact(events))
            if not quality_ok:
                append_event(
                    {
                        "event": "quality_gate",
                        "run_id": args.run_id,
                        "gate": "completion-enforcement",
                        "status": "fail",
                        "reason": quality_reason,
                    }
                )
                append_event(
                    {
                        "event": "issue_added",
                        "run_id": args.run_id,
                        "issue_type": "quality",
                        "severity": "needs-review",
                        "note": f"Pass rejected by task-service: {quality_reason}",
                        "auto": True,
                    }
                )
                _, _, issues_file = touch_daily_files(start["ts"][:10])
                with issues_file.open("a", encoding="utf-8") as fh:
                    fh.write(
                        f"\n## {now().strftime('%H:%M')} | {start.get('task_title')}\n\n"
                        "- Type: quality\n"
                        "- Severity: needs-review\n"
                        f"- Run: `{args.run_id}`\n"
                        f"- Note: Pass rejected by task-service: {quality_reason}\n"
                    )
        final_status = "needs-review" if args.status == "pass" and (blocking_issues or not quality_ok) else args.status
        summary = args.summary
        if final_status != args.status:
            reasons = []
            if blocking_issues:
                reasons.append(f"{len(blocking_issues)} unresolved blocking issue(s)")
            if not quality_ok:
                reasons.append(f"report quality: {quality_reason}")
            summary = f"Auto-downgraded to needs-review due to {', '.join(reasons)}. {summary}"
            append_event(
                {
                    "event": "quality_gate",
                    "run_id": args.run_id,
                    "gate": "blocking-issues",
                    "requested_status": args.status,
                    "final_status": final_status,
                    "blocking_issue_count": len(blocking_issues),
                    "research_quality_ok": quality_ok,
                    "research_quality_reason": quality_reason,
                }
            )
        task = update_task_after_finish(args.run_id, final_status, args.value_score, summary)
        append_event({"event": "run_completed", "run_id": args.run_id, "status": final_status, "summary": summary, "value_score": args.value_score})
        delivery = append_delivery_records(args.run_id, final_status, summary)
        ACTIVE_FILE.unlink(missing_ok=True)
        service_log("run_completed", run_id=args.run_id, requested_status=args.status, status=final_status, blocking_issue_count=len(blocking_issues), delivery=delivery)
    json_out({"ok": True, "run_id": args.run_id, "requested_status": args.status, "status": final_status, "task": task, "delivery": delivery})


def cmd_fail(args: argparse.Namespace) -> None:
    with locked():
        finish_status = "needs-retry" if args.type == "transient" else "fail"
        task = update_task_after_finish(args.run_id, finish_status, None, args.reason)
        append_event({"event": "run_failed", "run_id": args.run_id, "reason": args.reason, "status": task["status"], "failure_type": args.type})
        delivery = append_delivery_records(args.run_id, task["status"], args.reason)
        ACTIVE_FILE.unlink(missing_ok=True)
        service_log("run_failed", run_id=args.run_id, status=task.get("status"), failure_type=args.type, reason=args.reason, delivery=delivery)
    json_out({"ok": True, "run_id": args.run_id, "task": task, "delivery": delivery})


def cmd_retry_task(args: argparse.Namespace) -> None:
    with locked():
        if active_run():
            json_out({"ok": False, "error": "cannot retry a task while an active run exists"}, 1)
        data = load_tasks()
        task = task_by_id(data, args.task_id)
        if not task:
            json_out({"ok": False, "error": f"unknown task: {args.task_id}"}, 1)
        previous = task.get("status")
        if previous not in {"broken", "fail", "failing", "needs-retry", "needs-review"}:
            json_out({"ok": False, "error": f"task status is not retryable: {previous}"}, 1)
        task["status"] = "needs-retry"
        task["next_due"] = iso()
        task["skipped_cycles"] = max(int(task.get("skipped_cycles") or 0), FORCE_SKIPPED_CYCLES)
        if args.reset_fail_count:
            task["fail_count"] = 0
        task.setdefault("notes", []).append(f"retry requested {iso()}: {args.reason}")
        save_tasks(data)
        append_event({"event": "task_retry_requested", "task_id": args.task_id, "previous_status": previous, "reason": args.reason})
        service_log("task_retry_requested", task_id=args.task_id, previous_status=previous, reason=args.reason, reset_fail_count=args.reset_fail_count)
    json_out({"ok": True, "status": "needs-retry", "task": task, "previous_status": previous})


def summary_for_date(date: str) -> dict[str, Any]:
    events = read_events(date)
    runs: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        if event.get("run_id"):
            runs.setdefault(event["run_id"], []).append(event)
    items = []
    for run_id, run_events_list in runs.items():
        parts = event_summary(run_events_list)
        start = parts["start"]
        terminal = parts["terminal"]
        last_event = run_events_list[-1] if run_events_list else {}
        last_activity = last_activity_event(run_events_list)
        started = parse_time(start.get("ts"))
        last_event_at = parse_time(last_activity.get("ts"))
        reference = last_event_at or started
        age_minutes = int((now() - started).total_seconds() // 60) if started and not terminal else None
        idle_minutes = int((now() - reference).total_seconds() // 60) if reference and not terminal else None
        items.append(
            {
                "run_id": run_id,
                "task_id": start.get("task_id"),
                "task_title": start.get("task_title"),
                "start": start.get("ts"),
                "end": terminal.get("ts"),
                "status": terminal.get("status") or ("running" if start else "unknown"),
                "last_event": last_event.get("event"),
                "last_event_at": last_event.get("ts"),
                "last_activity": last_activity.get("event"),
                "last_activity_at": last_activity.get("ts"),
                "age_minutes": age_minutes,
                "idle_minutes": idle_minutes,
                "stale": idle_minutes is not None and idle_minutes >= STALE_RUN_MINUTES,
                "stale_after_minutes": STALE_RUN_MINUTES,
                "tools": parts["tools"],
                "targets": parts["targets"],
                "research": parts["research"],
                "issues": len(parts["issues"]),
                "summary": terminal.get("summary") or terminal.get("reason"),
            }
        )
    data = load_tasks()
    active = active_run()
    dispatch = dispatch_snapshot(data.get("tasks", []), "owl")
    running_runs = [item for item in items if item.get("status") == "running"]
    stale_runs = [item for item in running_runs if item.get("stale")]
    return {
        "ok": True,
        "date": date,
        "run_count": len(items),
        "runs": sorted(items, key=lambda item: item.get("start") or ""),
        "active_run": active,
        "running_count": len(running_runs),
        "stale_run_count": len(stale_runs),
        "stale_runs": stale_runs,
        "task_count": len(data.get("tasks", [])),
        **dispatch,
    }


def cmd_summary(args: argparse.Namespace) -> None:
    json_out(summary_for_date(args.date))


def night_window_slots(date: str) -> list[dict[str, Any]]:
    report_date = parse_time(date)
    if not report_date:
        json_out({"ok": False, "error": f"invalid date: {date}"}, 1)
    prev_date = (report_date - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    expected: list[dict[str, Any]] = []
    for hour in NIGHT_SLOT_HOURS:
        slot_date = prev_date if hour >= 22 else date
        expected.append({"date": slot_date, "hour": f"{hour:02d}"})

    run_items: list[dict[str, Any]] = []
    for event_date in {prev_date, date}:
        runs: dict[str, list[dict[str, Any]]] = {}
        for event in read_events(event_date):
            if event.get("run_id"):
                runs.setdefault(event["run_id"], []).append(event)
        for run_id, events in runs.items():
            parts = event_summary(events)
            start = parts["start"]
            if not start:
                continue
            started = parse_time(start.get("ts"))
            if not started:
                continue
            terminal = parts["terminal"]
            run_items.append(
                {
                    "slot_date": started.strftime("%Y-%m-%d"),
                    "slot_hour": f"{started.hour:02d}",
                    "run_id": run_id,
                    "task_id": start.get("task_id"),
                    "task_title": start.get("task_title"),
                    "start": start.get("ts"),
                    "status": terminal.get("status") or "running",
                    "research": parts["research"],
                    "issues": len(parts["issues"]),
                    "last_event": events[-1].get("event") if events else None,
                }
            )

    by_slot: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in run_items:
        by_slot.setdefault((item["slot_date"], item["slot_hour"]), []).append(item)

    slots: list[dict[str, Any]] = []
    for slot in expected:
        runs = sorted(by_slot.get((slot["date"], slot["hour"]), []), key=lambda item: item.get("start") or "")
        primary = runs[0] if runs else None
        status = "missing"
        if primary:
            status = "filled" if primary.get("status") == "pass" else primary.get("status") or "unknown"
        slots.append({**slot, "status": status, "run": primary, "extra_runs": runs[1:]})
    return slots


def night_audit_payload(date: str) -> dict[str, Any]:
    slots = night_window_slots(date)
    missing = [slot for slot in slots if slot["status"] == "missing"]
    failed = [slot for slot in slots if slot["status"] in {"fail", "failed", "error", "failing", "broken"}]
    non_pass = [slot for slot in slots if slot["status"] not in {"filled", "missing"}]
    return {
        "ok": True,
        "date": date,
        "expected_count": len(slots),
        "filled_count": len([slot for slot in slots if slot["status"] == "filled"]),
        "missing_count": len(missing),
        "failed_count": len(failed),
        "non_pass_count": len(non_pass),
        "slots": slots,
        "missing_slots": missing,
        "failed_slots": failed,
        "non_pass_slots": non_pass,
    }


def cmd_night_audit(args: argparse.Namespace) -> None:
    with locked():
        payload = night_audit_payload(args.date)
        wrote_issue = False
        if args.write_issues and (payload["missing_count"] or payload["non_pass_count"]):
            _, _, issues = touch_daily_files(args.date)
            marker = f"Night Dispatch Audit | {args.date}"
            text = issues.read_text(encoding="utf-8") if issues.exists() else ""
            if marker not in text:
                with issues.open("a", encoding="utf-8") as fh:
                    fh.write(
                        f"\n## {marker}\n\n"
                        "- Type: dispatch-integrity\n"
                        "- Severity: needs-review\n"
                        f"- Expected slots: {payload['expected_count']}\n"
                        f"- Filled pass slots: {payload['filled_count']}\n"
                        f"- Missing slots: {payload['missing_count']}\n"
                        f"- Non-pass slots: {payload['non_pass_count']}\n"
                    )
                    for slot in payload["slots"]:
                        run = slot.get("run") or {}
                        task = run.get("task_id") or "n/a"
                        fh.write(f"- {slot['date']} {slot['hour']}:00 `{slot['status']}` task=`{task}` run=`{run.get('run_id', 'n/a')}`\n")
                wrote_issue = True
        append_event({"event": "night_audit_completed", "date": args.date, "missing_count": payload["missing_count"], "non_pass_count": payload["non_pass_count"], "wrote_issue": wrote_issue})
        service_log("night_audit_completed", date=args.date, missing_count=payload["missing_count"], non_pass_count=payload["non_pass_count"], wrote_issue=wrote_issue)
    payload["wrote_issue"] = wrote_issue
    json_out(payload)


def cmd_reconcile(args: argparse.Namespace) -> None:
    with locked():
        date = args.date
        summary = summary_for_date(date)
        memory, outputs, issues = touch_daily_files(date)
        indexed = outputs.read_text(encoding="utf-8")
        issue_text = issues.read_text(encoding="utf-8")
        run_research = {run["research"] for run in summary["runs"] if run.get("research") and run["research"] != "n/a"}
        registered_research = registered_research_paths()
        all_research = {f"Obsidian/Work/Research/{path.name}" for path in RESEARCH_DIR.glob(f"*{date}*.md")}
        missing = sorted(all_research - run_research - registered_research)
        repaired = 0
        for run in summary["runs"]:
            if run.get("research") and run.get("research") != "n/a" and repair_delivery_research_if_needed(run["run_id"]):
                repaired += 1
        for rel in missing:
            if rel in indexed:
                continue
            with outputs.open("a", encoding="utf-8") as fh:
                fh.write(f"| ? | ? | Unregistered Research | needs-reconcile | unknown | local | `{rel}` | `{issues.relative_to(WORKSPACE)}` |\n")
            repaired += 1
        if missing:
            with issues.open("a", encoding="utf-8") as fh:
                fh.write(
                    "\n## Auto Reconcile: Research exists without task-service run\n\n"
                    "- Type: recording-integrity\n"
                    "- Status: needs-reconcile\n"
                    "- Symptom: Research 文件存在，但 task-service runs 中没有对应 artifact。\n"
                    "- Action: 已补 outputs 占位行；不伪造 Human Timeline。\n"
                )
                for rel in missing:
                    fh.write(f"- Missing run artifact: `{rel}`\n")
        active = summary.get("active_run")
        active_issue_written = False
        if active and active.get("stale") and (active.get("started_at") or "")[:10] <= date and active.get("run_id") not in issue_text:
            status = "stale-active-run" if active.get("stale") else "active-run"
            severity = "needs-review" if active.get("stale") else "watch"
            with issues.open("a", encoding="utf-8") as fh:
                fh.write(
                    f"\n## {now().strftime('%H:%M')} | Active run detected: {active.get('task_title')}\n\n"
                    "- Type: runtime-integrity\n"
                    f"- Severity: {severity}\n"
                    f"- Status: {status}\n"
                    f"- Run: `{active.get('run_id')}`\n"
                    f"- Task: `{active.get('task_id')}`\n"
                    f"- Started: {active.get('started_at')}\n"
                    f"- Age minutes: {active.get('age_minutes')}\n"
                    f"- Idle minutes: {active.get('idle_minutes')}\n"
                    f"- Last event: {active.get('last_event')} at {active.get('last_event_at')}\n"
                    "- Action: 不伪造完成记录；等待 agent complete/fail，或由白天人工复核后 fail。\n"
                )
            active_issue_written = True
            if f"| {active.get('started_at', '')[11:16]} | running | {active.get('task_title')}" not in indexed:
                with outputs.open("a", encoding="utf-8") as fh:
                    start_hhmm = (active.get("started_at") or "")[11:16] or "?"
                    issue_ref = f"`{issues.relative_to(WORKSPACE)}`"
                    fh.write(f"| {start_hhmm} | ? | {active.get('task_title')} | running | task-service | active-run | `n/a` | {issue_ref} |\n")
                repaired += 1
        append_event(
            {
                "event": "reconcile_completed",
                "date": date,
                "missing_research": missing,
                "repaired_outputs": repaired,
                "active_run": active,
                "active_issue_written": active_issue_written,
            }
        )
        service_log(
            "reconcile_completed",
            date=date,
            missing_research=missing,
            repaired_outputs=repaired,
            active_run=active,
            active_issue_written=active_issue_written,
            outputs=str(outputs),
            issues=str(issues),
        )
    json_out(
        {
            "ok": True,
            "date": date,
            "missing_research": missing,
            "repaired_outputs": repaired,
            "active_run": active,
            "active_issue_written": active_issue_written,
            "outputs": str(outputs),
            "issues": str(issues),
        }
    )


def push_status_request(active: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    run_id = active.get("run_id")
    agent = active.get("agent") or args.agent
    task_id = active.get("task_id")
    task_title = active.get("task_title")
    message = (
        "Owl task-service stale run status request.\n\n"
        f"Run: {run_id}\n"
        f"Task: {task_title} ({task_id})\n"
        f"Started: {active.get('started_at')}\n"
        f"Idle minutes: {active.get('idle_minutes')}\n"
        f"Last event: {active.get('last_event')} at {active.get('last_event_at')}\n\n"
        "Required action:\n"
        "1. cd ~/.openclaw/agents/owl/workspace\n"
        "2. Load skills/owl-task-service/SKILL.md\n"
        f"3. If still working, immediately call progress --run-id {run_id} with current phase/tool/target/note.\n"
        f"4. If done, register artifact if any, then complete --run-id {run_id}.\n"
        f"5. If blocked or abandoned, call issue then fail --run-id {run_id}.\n"
        "Do not start a new task or edit task definitions/runtime state directly.\n"
    )
    command = [
        args.openclaw_bin,
        "agent",
        "--agent",
        agent,
        "--session-key",
        f"agent:{agent}:task-service-watch:{run_id}",
        "--message",
        message,
        "--timeout",
        str(args.push_timeout_seconds),
        "--json",
    ]
    started = iso()
    try:
        result = subprocess.run(command, cwd=str(WORKSPACE), text=True, capture_output=True, timeout=args.push_timeout_seconds + 30)
        payload = {
            "ok": result.returncode == 0,
            "run_id": run_id,
            "agent": agent,
            "started_at": started,
            "returncode": result.returncode,
            "stdout": result.stdout[-4000:],
            "stderr": result.stderr[-4000:],
        }
    except Exception as exc:
        payload = {
            "ok": False,
            "run_id": run_id,
            "agent": agent,
            "started_at": started,
            "error": str(exc),
            "error_type": type(exc).__name__,
        }
    return payload


def cmd_watch_stale(args: argparse.Namespace) -> None:
    with locked():
        active = active_run()
        if not active:
            service_log("watch_stale_no_active_run", idle_minutes=args.idle_minutes)
            json_out({"ok": True, "status": "no-active-run", "active_run": None})
        idle = active.get("idle_minutes")
        if idle is None or idle < args.idle_minutes:
            service_log("watch_stale_active_fresh", run_id=active.get("run_id"), idle_minutes=idle, threshold=args.idle_minutes)
            json_out({"ok": True, "status": "fresh", "active_run": active, "idle_minutes": idle, "threshold_minutes": args.idle_minutes})

        if args.fail_after_minutes > 0 and idle >= args.fail_after_minutes:
            reason = (
                f"Task-service auto-fail: active run had no status update for {idle} minutes "
                f"(threshold={args.fail_after_minutes}m). Last event: {active.get('last_event')} at {active.get('last_event_at')}."
            )
            task = update_task_after_finish(active["run_id"], "fail", None, reason)
            append_event({"event": "run_failed", "run_id": active["run_id"], "reason": reason, "status": task["status"], "auto": True})
            delivery = append_delivery_records(active["run_id"], task["status"], reason)
            ACTIVE_FILE.unlink(missing_ok=True)
            notifications = load_notifications()
            run_state = notifications["runs"].setdefault(active["run_id"], {"push_count": 0})
            run_state["auto_failed_at"] = iso()
            run_state["auto_fail_reason"] = reason
            save_notifications(notifications)
            service_log("watch_stale_auto_failed", run_id=active["run_id"], active_run=active, task=task, delivery=delivery, notification=run_state)
            json_out(
                {
                    "ok": True,
                    "status": "auto-failed",
                    "run_id": active["run_id"],
                    "task": task,
                    "active_run": active,
                    "delivery": delivery,
                    "reason": reason,
                }
            )

        notifications = load_notifications()
        run_state = notifications["runs"].setdefault(active["run_id"], {"push_count": 0})
        last_pushed = parse_time(run_state.get("last_pushed_at"))
        cooldown_ok = True
        if last_pushed:
            cooldown_ok = (now() - last_pushed).total_seconds() >= args.cooldown_minutes * 60
        max_ok = int(run_state.get("push_count") or 0) < args.max_pushes
        due = cooldown_ok and max_ok

        event = {
            "event": "stale_watch",
            "run_id": active["run_id"],
            "task_id": active.get("task_id"),
            "task_title": active.get("task_title"),
            "agent": active.get("agent"),
            "idle_minutes": idle,
            "threshold_minutes": args.idle_minutes,
            "cooldown_minutes": args.cooldown_minutes,
            "push_count": int(run_state.get("push_count") or 0),
            "push_due": due,
        }
        append_event(event)

        if not due:
            reason = "cooldown" if not cooldown_ok else "max-pushes"
            service_log("watch_stale_push_skipped", run_id=active["run_id"], reason=reason, active_run=active, run_state=run_state)
            json_out({"ok": True, "status": "stale-skip-push", "reason": reason, "active_run": active, "notification": run_state})

        if not args.push:
            service_log("watch_stale_push_due_dry_run", run_id=active["run_id"], active_run=active, notification=run_state)
            json_out(
                {
                    "ok": True,
                    "status": "stale-push-due",
                    "active_run": active,
                    "notification": run_state,
                    "push_result": None,
                }
            )

        # Reserve the push while locked, then release the lock before invoking
        # the agent. The recovery agent must be able to call progress/complete.
        run_state["last_pushed_at"] = iso()
        run_state["push_count"] = int(run_state.get("push_count") or 0) + 1
        run_state["push_inflight"] = True
        save_notifications(notifications)
        reserved_push_count = run_state["push_count"]
        service_log("watch_stale_push_reserved", run_id=active["run_id"], active_run=active, notification=run_state)

    push_result = push_status_request(active, args)

    with locked():
        notifications = load_notifications()
        run_state = notifications["runs"].setdefault(active["run_id"], {"push_count": reserved_push_count})
        run_state.pop("push_inflight", None)
        run_state["last_push_ok"] = bool(push_result.get("ok"))
        run_state["last_push_result"] = {k: v for k, v in push_result.items() if k not in {"stdout", "stderr"}}
        save_notifications(notifications)
        append_event(
            {
                "event": "agent_push_requested",
                "run_id": active["run_id"],
                "agent": active.get("agent"),
                "idle_minutes": idle,
                "push_ok": push_result.get("ok"),
                "push_count": reserved_push_count,
            }
        )
        service_log("watch_stale_push_sent", run_id=active["run_id"], active_run=active, push_result=push_result, notification=run_state)

    json_out(
        {
            "ok": True,
            "status": "stale-pushed",
            "active_run": active,
            "notification": run_state,
            "push_result": push_result,
        }
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Owl task dispatch service")
    sub = parser.add_subparsers(dest="cmd", required=True)

    task_list = sub.add_parser("task-list")
    task_list.add_argument("--agent")
    task_list.add_argument("--priority", choices=["P0", "P1", "P2", "P3"])
    task_list.add_argument("--status")
    task_list.set_defaults(func=cmd_task_list)

    task_show = sub.add_parser("task-show")
    task_show.add_argument("--task-id", required=True)
    task_show.set_defaults(func=cmd_task_show)

    task_add = sub.add_parser("task-add")
    task_add.add_argument("--file", required=True, help="JSON task definition without runtime state fields")
    task_add.set_defaults(func=cmd_task_add)

    task_update = sub.add_parser("task-update")
    task_update.add_argument("--task-id", required=True)
    task_update.add_argument("--file", required=True, help="JSON patch containing definition fields only")
    task_update.set_defaults(func=cmd_task_update)

    task_status = sub.add_parser("task-status")
    task_status.add_argument("--task-id", required=True)
    task_status.add_argument("--status", required=True, choices=["ready", "paused", "disabled"])
    task_status.add_argument("--reason", required=True)
    task_status.add_argument("--due-now", action="store_true", help="Only applies to non-fixed schedules")
    task_status.set_defaults(func=cmd_task_status)

    next_cmd = sub.add_parser("next")
    next_cmd.add_argument("--agent", default="owl")
    next_cmd.set_defaults(func=cmd_next)

    start = sub.add_parser("start")
    start.add_argument("--task-id", required=True)
    start.add_argument("--agent", default="owl")
    start.set_defaults(func=cmd_start)

    progress = sub.add_parser("progress")
    progress.add_argument("--run-id", required=True)
    progress.add_argument("--phase", required=True)
    progress.add_argument("--tool", required=True)
    progress.add_argument("--target", required=True)
    progress.add_argument("--note", required=True)
    progress.set_defaults(func=cmd_progress)

    source_status = sub.add_parser("source-status")
    source_status.add_argument("--run-id", required=True)
    source_status.add_argument("--source", required=True)
    source_status.add_argument("--status", required=True, choices=["ok", "degraded", "unavailable", "failed"])
    source_status.add_argument("--note", required=True)
    source_status.add_argument("--lookback", type=int, default=3)
    source_status.set_defaults(func=cmd_source_status)

    source_health_cmd = sub.add_parser("source-health")
    source_health_cmd.add_argument("--source")
    source_health_cmd.add_argument("--lookback", type=int, default=3)
    source_health_cmd.set_defaults(func=cmd_source_health)

    artifact = sub.add_parser("artifact")
    artifact.add_argument("--run-id", required=True)
    artifact.add_argument("--type", required=True)
    artifact.add_argument("--path", required=True)
    artifact.add_argument("--note", default="")
    artifact.set_defaults(func=cmd_artifact)

    quality_check = sub.add_parser("quality-check")
    quality_check.add_argument("--run-id", required=True)
    quality_check.add_argument("--profile", choices=["daily", "research"], default="research")
    quality_check.set_defaults(func=cmd_quality_check)

    issue = sub.add_parser("issue")
    issue.add_argument("--run-id", required=True)
    issue.add_argument("--type", required=True)
    issue.add_argument("--severity", required=True)
    issue.add_argument("--note", required=True)
    issue.add_argument("--source")
    issue.add_argument("--source-status", choices=["degraded", "unavailable", "failed"])
    issue.set_defaults(func=cmd_issue)

    complete = sub.add_parser("complete")
    complete.add_argument("--run-id", required=True)
    complete.add_argument("--status", required=True, choices=["pass", "needs-review", "needs-retry", "fail", "skipped"])
    complete.add_argument("--value-score", type=int, default=None)
    complete.add_argument("--summary", required=True)
    complete.set_defaults(func=cmd_complete)

    fail = sub.add_parser("fail")
    fail.add_argument("--run-id", required=True)
    fail.add_argument("--reason", required=True)
    fail.add_argument("--type", choices=["task", "transient"], default="task")
    fail.set_defaults(func=cmd_fail)

    retry_task = sub.add_parser("retry-task")
    retry_task.add_argument("--task-id", required=True)
    retry_task.add_argument("--reason", required=True)
    retry_task.add_argument("--reset-fail-count", action="store_true")
    retry_task.set_defaults(func=cmd_retry_task)

    summary = sub.add_parser("summary")
    summary.add_argument("--date", default=today())
    summary.set_defaults(func=cmd_summary)

    night_audit = sub.add_parser("night-audit")
    night_audit.add_argument("--date", default=today())
    night_audit.add_argument("--write-issues", action="store_true")
    night_audit.set_defaults(func=cmd_night_audit)

    reconcile = sub.add_parser("reconcile")
    reconcile.add_argument("--date", default=today())
    reconcile.set_defaults(func=cmd_reconcile)

    watch = sub.add_parser("watch-stale")
    watch.add_argument("--idle-minutes", type=int, default=PUSH_IDLE_MINUTES)
    watch.add_argument("--fail-after-minutes", type=int, default=AUTO_FAIL_IDLE_MINUTES)
    watch.add_argument("--cooldown-minutes", type=int, default=PUSH_COOLDOWN_MINUTES)
    watch.add_argument("--max-pushes", type=int, default=PUSH_MAX_COUNT)
    watch.add_argument("--agent", default="owl")
    watch.add_argument("--push", action="store_true")
    watch.add_argument("--openclaw-bin", default="openclaw")
    watch.add_argument("--push-timeout-seconds", type=int, default=45)
    watch.set_defaults(func=cmd_watch_stale)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    service_log("command_started", command=args.cmd, argv=sys.argv[1:], args=vars(args))
    try:
        args.func(args)
    except SystemExit as exc:
        service_log("command_exited", command=args.cmd, code=exc.code)
        raise
    except Exception as exc:
        service_log("command_failed", command=args.cmd, error=str(exc), error_type=type(exc).__name__)
        raise


if __name__ == "__main__":
    main()
