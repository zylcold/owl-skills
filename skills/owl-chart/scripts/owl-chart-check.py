#!/usr/bin/env python3
"""Validate Owl Markdown charts against the Charts View static-data schema."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


CHART_RE = re.compile(r"```(?P<kind>chartsview|mermaid)\s*\n(?P<body>.*?)(?:\n```)", re.DOTALL | re.IGNORECASE)
TABLE_SEPARATOR_RE = re.compile(r"^\|\s*:?-{3,}.*\|\s*$", re.MULTILINE)
YAML_FENCE_RE = re.compile(r"```ya?ml\s*\n(?P<body>.*?)(?:\n```)", re.DOTALL | re.IGNORECASE)
SOURCE_RE = re.compile(r"\[S\d+\]|Source|来源|数据截至|timestamp|时间戳", re.IGNORECASE)
TAKEAWAY_RE = re.compile(r"Takeaway|要点|核心结论|图表结论|图示结论", re.IGNORECASE)

# Charts View resolves these names from @ant-design/plots. Owl intentionally
# supports a small, deterministic subset with a shared static-data contract.
SUPPORTED_TYPES = {
    "Area": {"xField", "yField"},
    "Bar": {"xField", "yField"},
    "Column": {"xField", "yField"},
    "Line": {"xField", "yField"},
    "Pie": {"angleField", "colorField"},
    "Radar": {"xField", "yField"},
}
FORBIDDEN_TOP_LEVEL = {
    "x",
    "y",
    "x-axis",
    "y-axis",
    "labels",
    "datasets",
    "series",
    "indicators",
    "colors",
    "title",
    "takeaway",
}


def top_level_keys(body: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in body.splitlines():
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*?)\s*$", line)
        if match:
            result[match.group(1)] = match.group(2).strip("\"'")
    return result


def nested_option_keys(body: str) -> set[str]:
    lines = body.splitlines()
    try:
        start = next(index for index, line in enumerate(lines) if re.fullmatch(r"options:\s*", line))
    except StopIteration:
        return set()
    keys: set[str] = set()
    for line in lines[start + 1 :]:
        if line and not line.startswith((" ", "\t", "#")):
            break
        match = re.match(r"^  ([A-Za-z][\w-]*):", line)
        if match:
            keys.add(match.group(1))
    return keys


def static_data_rows(body: str) -> list[set[str]]:
    lines = body.splitlines()
    try:
        start = next(index for index, line in enumerate(lines) if re.fullmatch(r"data:\s*", line))
    except StopIteration:
        return []
    rows: list[set[str]] = []
    current: set[str] | None = None
    for line in lines[start + 1 :]:
        if line and not line.startswith((" ", "\t", "#")):
            break
        first = re.match(r"^  -\s+([A-Za-z][\w-]*):", line)
        if first:
            current = {first.group(1)}
            rows.append(current)
            continue
        field = re.match(r"^    ([A-Za-z][\w-]*):", line)
        if field and current is not None:
            current.add(field.group(1))
    return rows


def validate_chartsview(body: str) -> list[str]:
    failures: list[str] = []
    top = top_level_keys(body)
    chart_type = top.get("type")
    if chart_type not in SUPPORTED_TYPES:
        failures.append(
            f"unsupported_or_mis-cased_type={chart_type or 'missing'}; "
            f"use one of {','.join(SUPPORTED_TYPES)}"
        )
        return failures

    forbidden = sorted(FORBIDDEN_TOP_LEVEL.intersection(top))
    if forbidden:
        failures.append("forbidden_top_level_keys=" + ",".join(forbidden))

    if "data" not in top:
        failures.append("data_missing")
    elif top["data"]:
        failures.append("data_must_be_static_record_list")
    rows = static_data_rows(body)
    if len(rows) < 2:
        failures.append(f"data_rows={len(rows)} below minimum 2")

    if "options" not in top:
        failures.append("options_missing")
        return failures
    if top["options"]:
        failures.append("options_must_be_mapping")
    option_keys = nested_option_keys(body)
    required = SUPPORTED_TYPES[chart_type]
    missing_options = sorted(required - option_keys)
    if missing_options:
        failures.append("missing_options=" + ",".join(missing_options))

    referenced_fields = set(required)
    series_field_match = re.search(r"^  seriesField:\s*[\"']?([\w-]+)", body, re.MULTILINE)
    if series_field_match:
        referenced_fields.add(series_field_match.group(1))
    for option in required:
        match = re.search(rf"^  {re.escape(option)}:\s*[\"']?([\w-]+)", body, re.MULTILINE)
        if match:
            referenced_fields.discard(option)
            referenced_fields.add(match.group(1))
    for index, row in enumerate(rows, 1):
        missing_fields = sorted(referenced_fields - row)
        if missing_fields:
            failures.append(f"data_row_{index}_missing_fields=" + ",".join(missing_fields))
    return failures


def validate(path: Path, min_charts: int, require_table_fallback: bool, max_tables: int | None = None) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    matches = list(CHART_RE.finditer(text))
    chart_kinds = [match.group("kind").lower() for match in matches]
    chartsview_matches = [match for match in matches if match.group("kind").lower() == "chartsview"]
    mermaid = [match.group("body") for match in matches if match.group("kind").lower() == "mermaid"]
    failures: list[str] = []
    valid_chartsview = 0
    schema_failures: list[dict[str, object]] = []

    for index, match in enumerate(chartsview_matches, 1):
        body = match.group("body")
        chart_failures = validate_chartsview(body)
        before = text[max(0, match.start() - 500) : match.start()]
        after = text[match.end() : min(len(text), match.end() + 1800)]
        if not TAKEAWAY_RE.search(before):
            chart_failures.append("takeaway_missing_before_chart")
        if not SOURCE_RE.search(after):
            chart_failures.append("source_note_missing_after_chart")
        if require_table_fallback and not TABLE_SEPARATOR_RE.search(after):
            chart_failures.append("table_fallback_missing_after_chart")
        if chart_failures:
            schema_failures.append({"chart": index, "failures": chart_failures})
            failures.extend(f"chart_{index}: {failure}" for failure in chart_failures)
        else:
            valid_chartsview += 1

    if valid_chartsview < min_charts:
        failures.append(f"valid_charts={valid_chartsview} below minimum {min_charts}")
    if matches and not chartsview_matches:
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

    type_names = [top_level_keys(match.group("body")).get("type", "missing") for match in chartsview_matches]
    chart_types = {
        "chartsview": len(chartsview_matches),
        "valid_chartsview": valid_chartsview,
        "mermaid": len(mermaid),
        "xychart": sum("xychart-beta" in chart for chart in mermaid),
        "pie": type_names.count("Pie"),
        "line": type_names.count("Line"),
        "bar_or_column": type_names.count("Bar") + type_names.count("Column"),
        "radar": type_names.count("Radar"),
    }
    source_mentions = len(SOURCE_RE.findall(text))
    return {
        "ok": not failures,
        "path": str(path),
        "metrics": {
            "charts": len(matches),
            "valid_charts": valid_chartsview,
            "chart_kinds": chart_kinds,
            "chart_types": chart_types,
            "chart_schema_failures": schema_failures,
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
