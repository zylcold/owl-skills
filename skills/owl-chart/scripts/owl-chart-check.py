#!/usr/bin/env python3
"""Lightweight validation for Owl markdown charts."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


CHART_RE = re.compile(r"```(?P<kind>chartsview|mermaid)\s*\n(?P<body>.*?)(?:\n```)", re.DOTALL | re.IGNORECASE)
TABLE_SEPARATOR_RE = re.compile(r"^\|\s*:?-{3,}.*\|\s*$", re.MULTILINE)
YAML_FENCE_RE = re.compile(r"```ya?ml\s*\n(?P<body>.*?)(?:\n```)", re.DOTALL | re.IGNORECASE)


def validate(path: Path, min_charts: int, require_table_fallback: bool, max_tables: int | None = None) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    matches = list(CHART_RE.finditer(text))
    charts = [match.group("body") for match in matches]
    chart_kinds = [match.group("kind").lower() for match in matches]
    chartsview = [match.group("body") for match in matches if match.group("kind").lower() == "chartsview"]
    mermaid = [match.group("body") for match in matches if match.group("kind").lower() == "mermaid"]
    chart_types = {
        "chartsview": len(chartsview),
        "mermaid": len(mermaid),
        "xychart": sum("xychart-beta" in chart for chart in mermaid),
        "pie": sum(
            re.search(r"(^|\n)\s*pie\b", chart) is not None for chart in mermaid
        ) + sum(re.search(r"(^|\n)\s*type:\s*Pie\b", chart, re.IGNORECASE) is not None for chart in chartsview),
        "line": sum(re.search(r"(^|\n)\s*type:\s*Line\b", chart, re.IGNORECASE) is not None for chart in chartsview),
        "bar_or_column": sum(re.search(r"(^|\n)\s*type:\s*(Bar|Column)\b", chart, re.IGNORECASE) is not None for chart in chartsview),
        "other_mermaid": 0,
        "other_chartsview": 0,
    }
    chart_types["other_mermaid"] = max(0, len(mermaid) - chart_types["xychart"] - sum(re.search(r"(^|\n)\s*pie\b", chart) is not None for chart in mermaid))
    chart_types["other_chartsview"] = max(0, len(chartsview) - chart_types["line"] - chart_types["bar_or_column"] - sum(re.search(r"(^|\n)\s*type:\s*Pie\b", chart, re.IGNORECASE) is not None for chart in chartsview))

    failures: list[str] = []
    if len(charts) < min_charts:
        failures.append(f"charts={len(charts)} below minimum {min_charts}")
    if charts and not chartsview:
        failures.append("chartsview=0; use Charts View plugin blocks by default, Mermaid only as fallback")

    chart_like_yaml = sum(
        re.search(r"^\s*type:\s*", body, re.MULTILINE) is not None
        and re.search(r"^\s*data:\s*", body, re.MULTILINE) is not None
        for body in YAML_FENCE_RE.findall(text)
    )
    if chart_like_yaml:
        failures.append(f"chart_like_yaml_fences={chart_like_yaml}; use ```chartsview fences")

    table_count = len(TABLE_SEPARATOR_RE.findall(text))
    if require_table_fallback and table_count == 0:
        failures.append("table_fallback=0")
    if max_tables is not None and table_count > max_tables:
        failures.append(f"tables={table_count} above maximum {max_tables}")

    source_mentions = len(re.findall(r"\[S\d+\]|Source|来源|数据截至|timestamp|时间戳", text, re.IGNORECASE))
    if charts and source_mentions == 0:
        failures.append("chart_source_note_missing")

    return {
        "ok": not failures,
        "path": str(path),
        "metrics": {
            "charts": len(charts),
            "chart_kinds": chart_kinds,
            "chart_types": chart_types,
            "tables": table_count,
            "chart_like_yaml_fences": chart_like_yaml,
            "source_mentions": source_mentions,
        },
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--min-charts", type=int, default=1)
    parser.add_argument("--max-tables", type=int)
    parser.add_argument("--require-table-fallback", action="store_true")
    args = parser.parse_args()

    if not args.report.is_file():
        print(json.dumps({"ok": False, "path": str(args.report), "failures": ["file missing"]}, ensure_ascii=False))
        return 1

    result = validate(args.report, args.min_charts, args.require_table_fallback, args.max_tables)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
