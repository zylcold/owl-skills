# Owl Output Archive Policy

> 每 7 天归档 Owl 产出文件，避免 reports 和 Research 目录无限增长。`memory/` 不在本策略范围内。

---

## Scope

归档范围：

- `Obsidian/Work/Owl/reports/*.md`
- `Obsidian/Work/Research/*.md`

明确排除：

- `memory/`
- `MEMORY.md`
- `AGENTS.md`
- `SOUL.md`
- `docs/`
- 脚本和配置文件

## Archive Location

归档目标：

```text
Obsidian/Work/Owl/archive/YYYY-MM/reports/
Obsidian/Work/Owl/archive/YYYY-MM/research/
```

按文件修改时间所属月份归档。

## Retention Rule

- 默认归档超过 7 天未修改的 `.md` 产出文件
- 当前 7 天内的 reports / Research 文件留在活跃目录
- 归档是移动文件，不压缩，方便 Obsidian 继续索引和搜索

## Command

Dry-run:

```bash
~/.openclaw/agents/owl/workspace/scripts/owl-archive-outputs.sh --dry-run --days 7
```

Apply:

```bash
~/.openclaw/agents/owl/workspace/scripts/owl-archive-outputs.sh --apply --days 7
```

## Automation

当前自动化入口：`scripts/owl-nightly.sh`。

每次 Owl 夜间启动时，`owl-nightly.sh` 会检查：

- `.state/output-archive-last-run`
- 距上次归档是否已满 7 天
- `scripts/owl-archive-outputs.sh` 是否可执行

满足条件时自动运行：

```bash
~/.openclaw/agents/owl/workspace/scripts/owl-archive-outputs.sh --apply --days 7
```

归档日志写入：

```text
Obsidian/Work/Owl/reports/archive-YYYY-MM-DD.log
```

可选方案：也可以注册为独立 weekly cron job：

```text
0 9 * * 1 ~/.openclaw/agents/owl/workspace/scripts/owl-archive-outputs.sh --apply --days 7
```

原因：

- 归档是维护动作，不应占用 Owl 夜间研究任务轮次
- 归档可能移动较多文件，应在白天可观察时段执行
- `memory/` 保持不动，避免破坏执行复盘链

---

*Last updated: 2026-05-21*
