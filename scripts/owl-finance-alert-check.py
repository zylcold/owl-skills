#!/usr/bin/env python3
"""Validate the structured financial alert radar in Owl reports."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


HEADING_RE = re.compile(
    r"^##\s+(?:Financial Alert Radar|金融预警雷达)\s*$\n(?P<section>.*?)(?=^##\s|\Z)",
    re.MULTILINE | re.DOTALL | re.IGNORECASE,
)
DATE_OR_TIME_RE = re.compile(
    r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}|\b\d{1,2}:\d{2}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b|截至|as of",
    re.IGNORECASE,
)
SOURCE_RE = re.compile(r"https?://|\[S\d+\]|来源|Source", re.IGNORECASE)
TRIGGER_RE = re.compile(r"\d|>=|<=|>|<|上破|下破|超过|低于|高于|触发|threshold", re.IGNORECASE)

CATEGORY_PATTERNS = {
    "capital_flow": re.compile(r"资金|流动性|capital.?flow|liquidity", re.IGNORECASE),
    "fiscal_policy": re.compile(r"财政|货币政策|监管政策|fiscal|monetary|policy", re.IGNORECASE),
    "earnings_window": re.compile(r"财报|业绩|earnings", re.IGNORECASE),
    "black_swan": re.compile(r"黑天鹅|尾部风险|black.?swan|tail.?risk", re.IGNORECASE),
    "technical_extreme": re.compile(r"超买|超卖|技术极值|overbought|oversold|technical", re.IGNORECASE),
}
VALID_STATUS = {"active", "watch", "clear"}
VALID_SEVERITY = {"critical", "high", "medium", "low", "none"}


def normalize_header(value: str) -> str:
    return re.sub(r"[\s_/*()（）-]+", "", value.strip().lower())


def parse_table(section: str) -> tuple[list[str], list[dict[str, str]]]:
    table_lines = [line.strip() for line in section.splitlines() if line.strip().startswith("|")]
    if len(table_lines) < 2:
        return [], []
    header = [normalize_header(cell) for cell in table_lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in table_lines[1:]:
        raw = line.strip("|")
        if re.fullmatch(r"[\s|:-]+", raw):
            continue
        cells = [cell.strip() for cell in raw.split("|")]
        if len(cells) != len(header):
            continue
        rows.append(dict(zip(header, cells)))
    return header, rows


def find_header(headers: list[str], aliases: set[str]) -> str | None:
    normalized = {normalize_header(alias) for alias in aliases}
    return next((header for header in headers if header in normalized), None)


def validate(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    match = HEADING_RE.search(text)
    failures: list[str] = []
    if not match:
        return {
            "ok": False,
            "path": str(path),
            "metrics": {"alert_rows": 0, "categories": []},
            "failures": ["financial_alert_radar_missing"],
        }

    headers, rows = parse_table(match.group("section"))
    required_headers = {
        "category": {"Category", "类别", "预警类别"},
        "status": {"Status", "状态"},
        "severity": {"Severity", "级别", "严重度"},
        "signal": {"Signal / Threshold", "信号/阈值", "信号阈值", "触发条件"},
        "evidence": {"Evidence As Of", "证据截至", "证据/截至", "证据"},
        "impact": {"Potential Impact", "潜在影响", "影响"},
        "next": {"Invalidation / Next Check", "失效/下次检查", "失效条件/下一步验证", "下一步验证"},
    }
    columns = {name: find_header(headers, aliases) for name, aliases in required_headers.items()}
    missing_headers = sorted(name for name, header in columns.items() if header is None)
    if missing_headers:
        failures.append("missing_alert_columns=" + ",".join(missing_headers))
        return {
            "ok": False,
            "path": str(path),
            "metrics": {"alert_rows": len(rows), "categories": []},
            "failures": failures,
        }

    categories: dict[str, dict[str, str]] = {}
    for row_number, row in enumerate(rows, 1):
        category_value = row[columns["category"]]
        category = next((name for name, pattern in CATEGORY_PATTERNS.items() if pattern.search(category_value)), None)
        if not category:
            failures.append(f"alert_row_{row_number}: unknown_category={category_value}")
            continue
        if category in categories:
            failures.append(f"alert_row_{row_number}: duplicate_category={category}")
            continue
        categories[category] = row

        status = row[columns["status"]].strip().lower()
        severity = row[columns["severity"]].strip().lower()
        signal = row[columns["signal"]]
        evidence = row[columns["evidence"]]
        impact = row[columns["impact"]]
        next_check = row[columns["next"]]
        if status not in VALID_STATUS:
            failures.append(f"alert_row_{row_number}: invalid_status={status or 'missing'}")
        if severity not in VALID_SEVERITY:
            failures.append(f"alert_row_{row_number}: invalid_severity={severity or 'missing'}")
        if not TRIGGER_RE.search(signal):
            failures.append(f"alert_row_{row_number}: measurable_trigger_missing")
        if not DATE_OR_TIME_RE.search(evidence):
            failures.append(f"alert_row_{row_number}: evidence_as_of_missing")
        if not SOURCE_RE.search(evidence):
            failures.append(f"alert_row_{row_number}: evidence_source_missing")
        if len(impact.strip()) < 8:
            failures.append(f"alert_row_{row_number}: impact_too_short")
        if len(next_check.strip()) < 8 or not TRIGGER_RE.search(next_check):
            failures.append(f"alert_row_{row_number}: invalidation_or_next_check_missing")
        if category == "technical_extreme":
            technical_text = f"{signal} {evidence}"
            if not re.search(r"RSI|Stoch|MACD|布林|Bollinger|均线|percentile|分位", technical_text, re.IGNORECASE):
                failures.append(f"alert_row_{row_number}: technical_indicator_missing")

    missing_categories = sorted(set(CATEGORY_PATTERNS) - set(categories))
    if missing_categories:
        failures.append("missing_alert_categories=" + ",".join(missing_categories))
    active = sum(
        row[columns["status"]].strip().lower() in {"active", "watch"}
        for row in categories.values()
    )
    return {
        "ok": not failures,
        "path": str(path),
        "metrics": {
            "alert_rows": len(rows),
            "categories": sorted(categories),
            "active_or_watch": active,
        },
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    if not args.report.is_file():
        result = {"ok": False, "path": str(args.report), "failures": ["file missing"]}
    else:
        result = validate(args.report)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
