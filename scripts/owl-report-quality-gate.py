#!/usr/bin/env python3
"""Validate Owl research and daily reports with objective evidence checks."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlparse


URL_RE = re.compile(r"https?://[^\s)>\]}'\"]+")
DATE_RE = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")
SOURCE_SECTION_RE = re.compile(
    r"^#{2,3}\s+[^\n]*(?:来源|原文链接|Sources?|References?)[^\n]*$\n(?P<section>.*?)(?=^##\s|\Z)",
    re.MULTILINE | re.DOTALL | re.IGNORECASE,
)
FUTURE_DATE_SECTIONS = ("来源", "source", "reference", "事件时间线", "重大事件", "信号清单", "data pack")


def count_prediction_rows(text: str) -> int:
    match = re.search(
        r"^## (?:预测与验证|可验证预测)\s*$\n(?P<section>.*?)(?=^## |\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        return 0
    rows = []
    for line in match.group("section").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if re.match(r"^\|[\s|:-]+\|$", stripped):
            continue
        if "预测" in stripped and "置信度" in stripped:
            continue
        rows.append(stripped)
    return len(rows)


def report_date(path: Path, text: str) -> dt.date | None:
    match = re.search(r"^date:\s*[\"']?(20\d{2}-\d{2}-\d{2})", text, re.MULTILINE)
    if not match:
        match = re.search(r"(20\d{2}-\d{2}-\d{2})", path.name)
    if not match:
        return None
    try:
        return dt.date.fromisoformat(match.group(1))
    except ValueError:
        return None


def normalized_urls(text: str) -> list[str]:
    return sorted({match.group(0).rstrip(".,;:") for match in URL_RE.finditer(text)})


def source_section(text: str) -> str:
    match = SOURCE_SECTION_RE.search(text)
    return match.group("section") if match else ""


def future_source_dates(text: str, as_of: dt.date | None) -> list[dict[str, str | int]]:
    if not as_of:
        return []
    current_section = ""
    findings: list[dict[str, str | int]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        heading = re.match(r"^#{2,4}\s+(.+?)\s*$", line)
        if heading:
            current_section = heading.group(1).lower()
        if not any(token in current_section for token in FUTURE_DATE_SECTIONS):
            continue
        for match in DATE_RE.finditer(line):
            try:
                value = dt.date.fromisoformat(match.group(0))
            except ValueError:
                continue
            if value > as_of:
                findings.append({"line": line_number, "date": value.isoformat(), "section": current_section})
    return findings


def common_metrics(path: Path, text: str) -> dict[str, object]:
    sources = source_section(text)
    urls = normalized_urls(text)
    source_urls = normalized_urls(sources)
    hosts = sorted({urlparse(url).netloc.lower().removeprefix("www.") for url in urls if urlparse(url).netloc})
    as_of = report_date(path, text)
    future_dates = future_source_dates(text, as_of)
    return {
        "bytes": len(text.encode("utf-8")),
        "external_urls": len(urls),
        "source_section_external_urls": len(source_urls),
        "unique_source_hosts": len(hosts),
        "source_hosts": hosts,
        "report_date": as_of.isoformat() if as_of else None,
        "future_source_dates": future_dates,
    }


def validate_daily(path: Path, text: str) -> dict[str, object]:
    body, separator, sources = text.partition("## 来源与关联")
    referenced_source_ids = set(re.findall(r"\[S(\d+)\]", body))
    defined_source_ids = set(re.findall(r"(?:\*\*)?\[?S(\d+)\]?(?:\*\*)?", sources)) if separator else set()
    missing_source_ids = sorted(referenced_source_ids - defined_source_ids, key=int)
    metrics = {
        **common_metrics(path, text),
        "judgments": len(re.findall(r"^### 判断\s*\d+", body, re.MULTILINE)),
        "evidence_chains": len(re.findall(r"证据链\s*\[S\d+", body)),
        "counterevidence": len(re.findall(r"\*\*(?:最强)?反证(?:\s*/\s*限制)?[：:]\*\*", body)),
        "meaning": len(re.findall(r"\*\*意义[：:]\*\*", body)),
        "explicit_judgments": len(re.findall(r"\*\*(?:明确)?判断[：:]\*\*", body)),
        "predictions": count_prediction_rows(body),
        "body_cross_links": len(re.findall(r"\[\[Work/", body)),
        "internal_source_links": len(re.findall(r"\[\[Work/", sources)) if separator else 0,
        "referenced_source_ids": len(referenced_source_ids),
        "defined_source_ids": len(defined_source_ids),
    }
    failures = []
    requirements = {
        "bytes": 6000,
        "judgments": 3,
        "evidence_chains": 3,
        "counterevidence": 3,
        "meaning": 3,
        "explicit_judgments": 3,
        "predictions": 3,
        "internal_source_links": 3,
        "external_urls": 3,
        "source_section_external_urls": 3,
        "unique_source_hosts": 2,
    }
    for key, minimum in requirements.items():
        if int(metrics[key]) < minimum:
            failures.append(f"{key}={metrics[key]} below minimum {minimum}")
    if metrics["body_cross_links"]:
        failures.append(f"body_cross_links={metrics['body_cross_links']} must be 0")
    if metrics["future_source_dates"]:
        failures.append(f"future_source_dates={len(metrics['future_source_dates'])} must be 0")
    if missing_source_ids:
        failures.append("undefined_source_ids=" + ",".join(f"S{value}" for value in missing_source_ids))
    forbidden_sections = re.findall(
        r"^## (分主题分析|详细证据矩阵|证据矩阵|行动清单|风险与反证|改进建议)\s*$",
        text,
        re.MULTILINE,
    )
    if forbidden_sections:
        failures.append("forbidden_sections=" + ",".join(forbidden_sections))
    quality_match = re.search(
        r"^## (?:执行概况与数据质量|数据质量与覆盖)\s*$\n(?P<section>.*?)(?=^## |\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    quality_text = quality_match.group("section") if quality_match else text[:3000]
    claims_all_pass = bool(re.search(r"全部\s*(?:任务\s*)?pass", quality_text, re.IGNORECASE))
    reports_failure = bool(re.search(r"\b(?:fail|failed|failing|overdue|needs-review)\b", quality_text, re.IGNORECASE))
    if claims_all_pass and reports_failure:
        failures.append("status_contradiction=claims all pass while reporting fail/overdue")
    return {"ok": not failures, "path": str(path), "profile": "daily", "metrics": metrics, "failures": failures}


def validate_research(path: Path, text: str) -> dict[str, object]:
    metrics = {
        **common_metrics(path, text),
        "evidence_mentions": len(re.findall(r"证据|evidence|来源", text, re.IGNORECASE)),
        "counterevidence_mentions": len(re.findall(r"反证|counter.?evidence|alternative explanation|限制", text, re.IGNORECASE)),
        "judgment_mentions": len(re.findall(r"判断|结论|finding|thesis", text, re.IGNORECASE)),
        "prediction_mentions": len(re.findall(r"预测|情景|forecast|scenario|下一轮", text, re.IGNORECASE)),
        "freshness_mentions": len(re.findall(r"48h|24h|72h|最近\s*\d+|数据截至|时间戳|as of|published", text, re.IGNORECASE)),
    }
    failures = []
    requirements = {
        "bytes": 4000,
        "external_urls": 3,
        "source_section_external_urls": 2,
        "unique_source_hosts": 2,
        "evidence_mentions": 2,
        "counterevidence_mentions": 1,
        "judgment_mentions": 2,
        "prediction_mentions": 1,
        "freshness_mentions": 1,
    }
    for key, minimum in requirements.items():
        if int(metrics[key]) < minimum:
            failures.append(f"{key}={metrics[key]} below minimum {minimum}")
    if metrics["future_source_dates"]:
        failures.append(f"future_source_dates={len(metrics['future_source_dates'])} must be 0")
    return {"ok": not failures, "path": str(path), "profile": "research", "metrics": metrics, "failures": failures}


def validate(path: Path, profile: str = "daily") -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    type_match = re.search(r"^type:\s*(?P<type>[\w-]+)\s*$", text, re.MULTILINE)
    report_type = type_match.group("type") if type_match else "unknown"
    if report_type == "owl-night-audit":
        return {
            "ok": True,
            "path": str(path),
            "profile": "audit",
            "skipped": True,
            "reason": "owl-night-audit is a run audit, not a research report",
            "metrics": {"bytes": len(text.encode("utf-8")), "report_type": report_type},
            "failures": [],
        }
    selected = profile
    if profile == "auto":
        selected = "daily" if report_type == "owl-research-daily" else "research"
    return validate_daily(path, text) if selected == "daily" else validate_research(path, text)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--profile", choices=["auto", "daily", "research"], default="daily")
    args = parser.parse_args()
    if not args.report.is_file():
        print(json.dumps({"ok": False, "path": str(args.report), "failures": ["file missing"]}, ensure_ascii=False))
        return 1
    result = validate(args.report, args.profile)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
