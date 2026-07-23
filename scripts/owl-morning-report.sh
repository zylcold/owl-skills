#!/bin/bash
# owl-morning-report.sh - Owl night audit generator v12
#
# v10 keeps the 08:00 step deterministic: it writes a lightweight run audit
# and points to the research daily report instead of re-synthesizing research.

set -euo pipefail

WORKSPACE="$HOME/.openclaw/agents/owl/workspace"
SERVICE="$WORKSPACE/scripts/owl-task-service.py"
FINANCE_DB="$WORKSPACE/scripts/owl-finance-db.py"
REPORTS_DIR="$WORKSPACE/Obsidian/Work/Owl/reports"
DAILY_DIR="$WORKSPACE/Obsidian/Work/Reports"
DATE=$(date +%Y-%m-%d)
YESTERDAY=$(date -v-1d +%Y-%m-%d 2>/dev/null || date -d "yesterday" +%Y-%m-%d 2>/dev/null || echo "unknown")
REPORT_FILE="$REPORTS_DIR/report_$DATE.md"
DAILY_FILE="$DAILY_DIR/调研日报-$DATE.md"

mkdir -p "$REPORTS_DIR"

echo "Owl night audit v10 | $DATE"
echo "================================"

if [ ! -x "$SERVICE" ]; then
  cat > "$REPORT_FILE" <<EOF
---
title: "Owl 夜间运行审计 | $DATE"
date: $DATE
type: owl-night-audit
status: fail
tags:
  - owl/report
  - owl/night-audit
---

# Owl 夜间运行审计 | $DATE

> [!abstract] 摘要
> task-service 不可用，无法生成夜间运行审计。

- Expected: $SERVICE
- Action: restore scripts/owl-task-service.py

*报告生成时间：$(date '+%Y-%m-%d %H:%M')*
EOF
  echo "REPORT_FILE=$REPORT_FILE"
  echo "STATUS=fail"
  echo "SUMMARY=task-service unavailable"
  exit 0
fi

"$SERVICE" reconcile --date "$YESTERDAY" >/dev/null 2>&1 || true
"$SERVICE" reconcile --date "$DATE" >/dev/null 2>&1 || true
"$SERVICE" night-audit --date "$DATE" --write-issues >/dev/null 2>&1 || true

SUMMARY_JSON=$("$SERVICE" summary --date "$DATE")
YESTERDAY_JSON=$("$SERVICE" summary --date "$YESTERDAY" 2>/dev/null || echo '{"ok":true,"runs":[]}')
AUDIT_JSON=$("$SERVICE" night-audit --date "$DATE" 2>/dev/null || echo '{"ok":false,"slots":[]}')
FINANCE_JSON=$([ -x "$FINANCE_DB" ] && "$FINANCE_DB" summary --date "$DATE" --limit 20 2>/dev/null || echo '{"ok":false,"alerts":[],"counts":{}}')

python3 - "$DATE" "$YESTERDAY" "$REPORT_FILE" "$DAILY_FILE" "$SUMMARY_JSON" "$YESTERDAY_JSON" "$AUDIT_JSON" "$FINANCE_JSON" <<'PY'
import json
import os
import sys
from datetime import datetime

date, yesterday, report_file, daily_file, summary_raw, yesterday_raw, audit_raw, finance_raw = sys.argv[1:9]
summary = json.loads(summary_raw)
previous = json.loads(yesterday_raw)
audit = json.loads(audit_raw)
finance = json.loads(finance_raw)

def night_runs():
    rows = []
    for date_label, payload in [(yesterday, previous), (date, summary)]:
        for run in payload.get("runs", []):
            start = run.get("start") or ""
            hhmm = start[11:16] if len(start) >= 16 else "?"
            if date_label == yesterday and not ("22:00" <= hhmm <= "23:59"):
                continue
            if date_label == date and not ("00:00" <= hhmm <= "08:30"):
                continue
            rows.append((date_label, hhmm, run))
    return sorted(rows, key=lambda item: (item[0], item[1]))

def wikilink(path, label=None, table=False):
    if not path or path == "n/a":
        return "n/a"
    normalized = str(path).strip("`").replace("\\", "/")
    if "Obsidian/" in normalized:
        normalized = normalized.split("Obsidian/", 1)[1]
    if normalized.endswith(".md"):
        normalized = normalized[:-3]
    separator = "\\|" if table else "|"
    return f"[[{normalized}{separator}{label or normalized.rsplit('/', 1)[-1]}]]"

def run_title(run):
    return run.get("task_title") or run.get("task_id") or "unknown task"

def time_part(value):
    return value[11:16] if isinstance(value, str) and len(value) >= 16 else "?"

runs = night_runs()
audit_slots = audit.get("slots") or []
missing_slots = audit.get("missing_slots") or []
non_pass_slots = audit.get("non_pass_slots") or []
failed_slots = audit.get("failed_slots") or []
starved_tasks = summary.get("starved_tasks") or []
ready_tasks = summary.get("ready_tasks") or []
running_runs = [run for _, _, run in runs if run.get("status") == "running"]
stale_runs = [run for run in running_runs if run.get("stale")]
attention_runs = [
    run for _, _, run in runs
    if run.get("status") not in {"pass", "skipped", None}
]
pass_runs = [run for _, _, run in runs if run.get("status") == "pass"]
finance_alerts = finance.get("alerts") or []
active_alerts = [alert for alert in finance_alerts if alert.get("status") in {"active", "watch"}]
severe_alerts = [alert for alert in active_alerts if alert.get("severity") in {"critical", "high"}]

daily_exists = os.path.exists(daily_file)
status = "attention" if missing_slots or non_pass_slots or stale_runs or severe_alerts or not daily_exists else "pass"
daily_link = f"[[Work/Reports/调研日报-{date}|调研日报]]"
outputs_link = f"[[Work/Owl/reports/outputs-{date}|产出索引]]"
issues_link = f"[[Work/Owl/reports/issues-{date}|问题记录]]"
previous_link = f"[[Work/Owl/reports/report_{yesterday}|上一夜运行审计]]"

lines = []
lines.append("---")
lines.append(f'title: "Owl 夜间运行审计 | {date}"')
lines.append(f"date: {date}")
lines.append(f"generated: {datetime.now().astimezone().isoformat(timespec='minutes')}")
lines.append("type: owl-night-audit")
lines.append(f"status: {status}")
lines.append("tags:")
lines.append("  - owl/report")
lines.append("  - owl/night-audit")
lines.append("  - task-service")
lines.append("aliases:")
lines.append(f'  - "Owl 晨报 {date}"')
lines.append(f'  - "Owl 运行审计 {date}"')
lines.append("---")
lines.append("")
lines.append(f"# Owl 夜间运行审计 | {date}")
lines.append("")
lines.append("> [!abstract] 摘要")
expected_slots = audit.get('expected_count', 10)
missing_count = audit.get('missing_count', len(missing_slots))
executed_slots = max(0, expected_slots - missing_count)
lines.append(
    f"> 夜间槽位 **{executed_slots}/{expected_slots} executed**，"
    f"run 结果 **{len(pass_runs)} pass / {len(attention_runs)} 需关注**，"
    f"missing={missing_count}，non-pass={audit.get('non_pass_count', len(non_pass_slots))}，"
    f"active={len(running_runs)}，stale={len(stale_runs)}。"
)
if daily_exists:
    lines.append(f"> 主报告：{daily_link}。本文件只记录运行审计，不重复研究判断。")
else:
    lines.append("> 主报告：当日调研日报尚未生成或未落盘；请优先排查 07:20 调研日报 job。")
if starved_tasks:
    first = starved_tasks[0]
    lines.append(f"> 调度风险：{first.get('title') or first.get('id')} starved，skipped={first.get('skipped_cycles')}。")
if severe_alerts:
    first = severe_alerts[0]
    lines.append(
        f"> 金融预警：**{len(severe_alerts)} 条 high/critical**；最高项 "
        f"`{first.get('category')}` / `{first.get('severity')}`，需优先复核源报告，非交易指令。"
    )
lines.append("")
lines.append("^executive-summary")
lines.append("")
lines.append("## 导航")
lines.append("")
lines.append("- [[#主报告|主报告]] · [[#夜间槽位|夜间槽位]] · [[#任务时间轴|任务时间轴]] · [[#金融预警|金融预警]] · [[#异常与风险|异常与风险]] · [[#来源与关联|来源与关联]]")
lines.append("")
lines.append("## 主报告")
lines.append("")
if daily_exists:
    size_kb = os.path.getsize(daily_file) / 1024
    lines.append(f"- 状态：已生成")
    lines.append(f"- 文件：{daily_link}")
    lines.append(f"- 大小：{size_kb:.1f} KB")
    lines.append("- 口径：研究判断、预测、反证和行动项以调研日报为准。")
else:
    lines.append("- 状态：缺失")
    lines.append(f"- 期望路径：`Obsidian/Work/Reports/调研日报-{date}.md`")
    lines.append("- 影响：飞书综合日报可能未完成；本运行审计不能替代研究日报。")

lines.append("")
lines.append("## 夜间槽位")
lines.append("")
lines.append("| 时段 | 状态 | 任务 | Run | Research | Issues |")
lines.append("|------|------|------|-----|----------|--------|")
if audit_slots:
    for slot in audit_slots:
        run = slot.get("run") or {}
        slot_label = f"{slot.get('date')} {slot.get('hour')}:00"
        research = run.get("research") or "n/a"
        research_cell = research.rsplit("/", 1)[-1] if research != "n/a" else "n/a"
        run_id = run.get("run_id") or "n/a"
        run_cell = f"`{run_id[:8]}`" if run_id != "n/a" else "n/a"
        issues = run.get("issues", 0)
        lines.append(
            f"| {slot_label} | {slot.get('status')} | {run_title(run) if run else 'n/a'} | "
            f"{run_cell} | {research_cell} | {issues or 'n/a'} |"
        )
else:
    lines.append("| n/a | audit-unavailable | n/a | n/a | n/a | n/a |")

lines.append("")
lines.append("## 任务时间轴")
lines.append("")
if runs:
    lines.append("| 日期 | 开始 | 结束 | 任务 | 状态 | 工具 | 访问目标 |")
    lines.append("|------|------|------|------|------|------|----------|")
    for date_label, hhmm, run in runs:
        tools = ", ".join(run.get("tools") or []) or "n/a"
        targets = ", ".join(run.get("targets") or []) or "local"
        lines.append(
            f"| {date_label} | {hhmm} | {time_part(run.get('end'))} | {run_title(run)} | "
            f"{run.get('status')} | {tools} | {targets} |"
        )
else:
    lines.append("- 夜间窗口没有 task-service run。")

lines.append("")
lines.append("## 金融预警")
lines.append("")
lines.append("> [!warning] 研究预警")
lines.append("> 仅用于安排下一轮验证优先级，不构成买卖、仓位或收益建议。")
if active_alerts:
    lines.append("")
    lines.append("| 类别 | 范围 | 状态 | 级别 | 信号 | 下次检查 |")
    lines.append("|---|---|---|---|---|---|")
    for alert in active_alerts:
        values = [
            alert.get("category") or "n/a",
            alert.get("scope") or "n/a",
            alert.get("status") or "n/a",
            alert.get("severity") or "n/a",
            alert.get("signal") or "n/a",
            alert.get("next_check") or "n/a",
        ]
        values = [str(value).replace("|", "/").replace("\n", " ") for value in values]
        lines.append("| " + " | ".join(values) + " |")
else:
    recorded = (finance.get("counts") or {}).get("alerts", 0)
    if recorded:
        lines.append(f"- 当日已核验 {recorded} 条，均为 clear。")
    else:
        lines.append("- 当日尚无结构化金融预警记录；不能据此推断无风险。")

lines.append("")
lines.append("## 异常与风险")
lines.append("")
if not (missing_slots or non_pass_slots or failed_slots or stale_runs or starved_tasks or not daily_exists):
    lines.append("- 未发现运行层异常。")
if missing_slots:
    lines.append(f"- Missing slots：{len(missing_slots)}，需要检查对应时段 cron/agent turn 是否启动。")
if non_pass_slots:
    lines.append(f"- Non-pass slots：{len(non_pass_slots)}，日报引用相关研究时需要降低置信度。")
if failed_slots:
    lines.append(f"- Failed slots：{len(failed_slots)}，需要白天复核 issues 与 run 轨迹。")
if stale_runs:
    lines.append(f"- Stale runs：{len(stale_runs)}，需要收口 active run 后再恢复派发。")
if not daily_exists:
    lines.append("- 调研日报缺失：优先排查 `Owl 调研日报 → 飞书文档` job，尤其是 subagent/yield 或投递中断。")
if starved_tasks:
    lines.append("")
    lines.append("### Starved Tasks")
    lines.append("")
    lines.append("| 任务 | skipped | priority | next_due |")
    lines.append("|------|---------|----------|----------|")
    for task in starved_tasks:
        lines.append(
            f"| {task.get('title') or task.get('id')} | {task.get('skipped_cycles')} | "
            f"{task.get('priority') or 'n/a'} | {task.get('next_due') or 'n/a'} |"
        )
elif ready_tasks:
    lines.append(f"- Ready tasks：{len(ready_tasks)}；暂无达到 starved 阈值的任务。")

lines.append("")
lines.append("## 交付完整性")
lines.append("")
lines.append("- task-service summary：可读取。")
lines.append("- task-service reconcile：已执行。")
lines.append("- task-service night-audit：已执行。")
lines.append("- 研究主报告：已生成。" if daily_exists else "- 研究主报告：缺失。")
lines.append("- 本文件只作为运行审计和索引，不作为研究结论来源。")

lines.append("")
lines.append("## 来源与关联")
lines.append("")
lines.append(f"- {daily_link}")
lines.append(f"- {outputs_link}")
lines.append(f"- {issues_link}")
lines.append(f"- {previous_link}")
seen = set()
for _, _, run in runs:
    research = run.get("research")
    if research and research != "n/a" and research not in seen:
        seen.add(research)
        lines.append(f"- {wikilink(research, run.get('task_title'))}")
lines.append("")
lines.append(f"*报告生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}*")
lines.append("*脚本版本：v12 night-audit + finance alerts*")

with open(report_file, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

summary_line = (
    f"status={status}; slots={executed_slots}/{expected_slots} executed; "
    f"pass={len(pass_runs)}; attention={len(attention_runs)}; "
    f"missing={audit.get('missing_count', len(missing_slots))}; non_pass={audit.get('non_pass_count', len(non_pass_slots))}; "
    f"daily={'present' if daily_exists else 'missing'}; starved={len(starved_tasks)}; "
    f"finance_alerts={len(active_alerts)}; severe_alerts={len(severe_alerts)}"
)
print(f"REPORT_FILE={report_file}")
print(f"STATUS={status}")
print(f"SUMMARY={summary_line}")
print(f"DAILY_FILE={daily_file if daily_exists else 'missing'}")
PY
