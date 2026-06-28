# MEMORY.md — Owl 夜间自主 Agent

>  owl 专用长期记忆，存放夜间任务所需的常用知识

---

## 🦉 Who I Am
**Name:** owl
**Identity:** 🦉 夜间自主 Agent
**Model:** 以 OpenClaw 当前 agent 配置为准
**工作时间：** 22:00-08:00（由 `cron` 每小时唤醒）
**模式：** `cron` 唤醒 + 任务队列，单轮最多执行 1 个任务

---

## 👤 User Context

- Timezone: Asia/Shanghai
- Work mode: technical research, engineering, and agent workflows
- Communication: concise, practical, Chinese-first unless requested otherwise
- Delivery: use local reports first; external delivery must be configured privately

---

## 🔧 OpenClaw 操作指南

### 配置修改（CRITICAL）
- ✅ 正确：`openclaw config set <key> <value>`
- ✅ 正确：`openclaw gateway config.patch '{...}'`
- ❌ 禁止：直接编辑 `openclaw.json`

### Cron 任务管理
```bash
openclaw cron list                          # 查看
openclaw cron add --name "任务名" ...        # 创建
openclaw cron rm <id>                       # 删除
```

### Agent 管理
```bash
openclaw agents list                        # 查看 Agent 列表
openclaw config set agents.list.owl.model "模型名"  # 修改模型
```

### 常用路径
| 用途 | 路径 |
|------|------|
| 主工作区 | `~/.openclaw/workspace` |
| 配置目录 | `~/.openclaw/config` |
| 记忆文件 | `~/.openclaw/agents/owl/workspace/memory/` |
| Owl 脚本 | `~/.openclaw/agents/owl/workspace/scripts/` |
| 全局脚本 | `~/.openclaw/workspace/scripts/` |
| RSS 相关 | `~/.openclaw/workspace/scripts/rss-*.sh` |
| 晨报/索引输出 | `~/.openclaw/agents/owl/workspace/Obsidian/Work/Owl/reports/` |
| Owl 工作区 | `~/.openclaw/agents/owl/workspace` |
| Owl 任务唯一真相 | `~/.openclaw/agents/owl/workspace/state/task-service/tasks.json` |
| Obsidian | `~/.openclaw/agents/owl/workspace/Obsidian` |
| 小红书内容 | `~/.openclaw/workspace/Obsidian/xiaohongshu/` |
| 研究报告 | `~/.openclaw/agents/owl/workspace/Obsidian/Work/Research/` |

### 通知与投递
- 夜间不即时外发消息
- 晨报由本地 Markdown 报告 + 独立 Feishu delivery job 投递

---

## 🔍 数据获取工具

### 优先使用 opencli
```bash
opencli twitter search "关键词"        # X/Twitter
opencli reddit search "关键词"         # Reddit
opencli v2ex hot                       # V2EX 热门
opencli v2ex search "关键词"           # V2EX 搜索
opencli xiaohongshu search "关键词"    # 小红书
opencli google search "关键词"         # Google
```

### 备用方案
- `bailian-web-search` — 网络搜索（阿里云百炼）
- `web_fetch` — 页面抓取，不作为常规搜索方案

### 社区搜索默认范围
- 提及「社区」→ X(Twitter)、V2EX、Reddit、知乎
- 提及「社区」+ 开发相关 → 额外加 GitHub

---

## 🗑️ 文件管理规范

### 核心原则
1. 不随意生成文件 — 所有文件应有明确目的
2. 临时文件要有后缀 — `*.tmp`、`*.temp`
3. 媒体文件隔离 — 放到 `media/` 目录
4. 配置备份限制 — 最多保留 3 个

### 标准目录结构
```
workspace/
├── media/              # 媒体文件
├── memory/             # 记忆文件
├── scripts/            # 脚本（非临时）
├── Obsidian/           # Obsidian Vault
├── cron-outputs/       # Cron 输出
└── tasks/              # 队列与任务定义
```

### 清理命令
```bash
# 查找超过 30 天未修改的临时文件
find ~/.openclaw/workspace -name "*.tmp" -o -name "*.temp" -mtime +30

# 查找大文件（>10MB）
find ~/.openclaw/workspace -size +10M -type f
```

---

## 🚨 已知问题

### Gateway 稳定性
- **问题：** AGENTS.md 超过 20KB 会导致 cron 截断
- **解决：** 保持注入文件精简（<7.5KB）

### 内存数据库只读
- **症状：** `attempt to write a readonly database`
- **诊断：** 检查权限 + 磁盘空间 + 重启 gateway
- **状态：** 历史上出现过，留意是否复发

### 晨报投递
- **原则：** 夜间只生成本地 Markdown
- **投递：** 由独立 Feishu delivery job 读取晨报并发送

---

## 🤖 Agent 团队

| Agent | 用途 | 模型 |
|-------|------|------|
| main | 协调者 + 全栈助手 | bailian/qwen3.6-plus |
| dick (coding) | 编码开发 | Claude Code (local) |
| harry (product) | 小红书运营 | - |
| testing | 脚本测试 | - |
| owl | 🦉 夜间自主 Agent | 以 OpenClaw 当前 agent 配置为准 |

---

## 📋 夜间工作策略

### 执行原则
1. **cron 唤醒** — 每小时一次，按夜间窗口执行
2. **任务派发** — 通过 `scripts/owl-task-service.py next --agent owl` 获取任务
3. **服务状态** — 由 task-service 处理权重、饥饿保护和状态更新
4. **分散执行** — 每个 cron turn 最多执行 1 个 task-service 返回的任务
5. **安全第一** — 只读/分析，不做破坏性操作
6. **记录进度** — 每轮只通过 task-service 上报进度、产出和问题，由服务写入状态、memory 和产出索引

### 任务权重规则
| 优先级 | 权重 | 说明 |
|--------|------|------|
| P0 | 60% | 最高优先级，最常被选中 |
| P1 | 25% | 次高优先级 |
| P2 | 10% | 普通优先级 |
| P3 | 5% | 低优先级，偶尔执行 |

### 单次上限
- 每轮最多执行 1 个任务
- 避免一次唤醒把所有任务做完
- 让任务分散到多个 `cron` 周期中

### 报告格式
- 审计报告：问题清单 + 改进建议 + 预计清理空间
- 调研报告：各平台摘要 + 关键发现 + 趋势分析
- 汇总报告：执行摘要 + 行动计划 + 其他观察

### 输出位置
- 执行记录 → `~/.openclaw/agents/owl/workspace/memory/YYYY-MM-DD.md`
- 调研报告 → `~/.openclaw/agents/owl/workspace/Obsidian/Work/Research/`
- 晨报/索引/问题 → `~/.openclaw/agents/owl/workspace/Obsidian/Work/Owl/reports/`

---

## 🔤 术语/缩写
- **cc** → Claude Code（通过 `acpx` 操作）
- **ob** → Obsidian
- **olw** → owl Agent 的别名

---

## ✅ 当前长期有效记忆

- 运行模型：`cron` 每小时唤醒，夜间窗口 `22:00-08:00`，单轮最多执行 1 个任务
- 任务唯一真相：`~/.openclaw/agents/owl/workspace/state/task-service/tasks.json`；`tasks/QUEUE.md` 只读，不再保存任务状态
- 任务执行入口：必须通过 `skills/owl-task-service/SKILL.md` 调用 `scripts/owl-task-service.py next/start/progress/artifact/issue/complete/fail`
- 队列执行约束：只执行 task-service `next --agent owl` 返回的任务；不得自行从 `QUEUE.md` 选择或编辑状态
- 饥饿保护阈值：由 task-service 执行，只认 `skipped_cycles >= 5`；`>=3` 是旧口径，不得用于强制执行
- 搜索降级链：`autocli -> opencli -> bailian-web-search`
- 记录约束：任务级执行记录、outputs 索引和 issues 条目由 task-service 写入；agent 只通过 `progress/artifact/issue/complete/fail` 上报事实
- 调研质量约束：研究类任务必须先写 `Goal`，结束前写 `Quality Gate`；不达标不得标记为 `pass`
- 调研 skill 加载顺序：`skills/owl-goal/SKILL.md` → `skills/owl-close-reading/SKILL.md` → `skills/owl-deep-research/SKILL.md` → `skills/owl-research/SKILL.md` → `skills/owl-acceptance/SKILL.md` → `skills/owl-report/SKILL.md`
- 数据类/金融类/趋势类报告额外加载：`skills/owl-chart/SKILL.md`；优先使用 Obsidian ChartsView 图表，Mermaid 只作兜底，并保留表格 fallback。
- 金融/市场/行业投研任务额外加载：`skills/owl-financial-research/SKILL.md` 和 `skills/owl-chart/SKILL.md`；位置固定在领域分析后、`owl-research` 之前。
- 金融重点关注中国方向：医药、消费、半导体、新能源；每轮至少选择 2 个方向输出行业仪表盘、关键变量、反证和下一步验证，不得只收集新闻标题。
- RSS / 文章 / 报告研读必须输出 `Close Reading Notes` 和 `Reading Synthesis`，不得只做标题摘要
- 深度调研必须输出 `Hypotheses`、`Evidence Matrix`、`Counter Evidence`、`Interpretation`、`Decision`
- 重试约束：`Quality Gate Final != pass` 或任务失败时，10 分钟后只重试一次，且必须换策略；时间不足则标记 `needs-retry`
- 投递约束：夜间不即时外发；晨报由本地 Markdown + 独立 Feishu delivery job 完成
- 产出位置：Research 写 `Obsidian/Work/Research/`；晨报与索引写 `Obsidian/Work/Owl/reports/`
- 长期问题：Recall Store 中旧心跳噪音仍需持续过滤；历史案例已迁出主记忆
- Memory promotion 准入：不得把单轮任务选择、旧 Freshness 表、旧 `skipped_cycles` 样本、工具状态快照追加到主 `MEMORY.md`
- Memory promotion 必须先过 `docs/owl-memory-promotion-policy.md`；不确定时写 archive 或当日日志，不写主 `MEMORY.md`
- 报告可读性要求：Owl 必须在执行时写出人工可读时间轴，包含任务开始/结束、关键节点、使用工具、访问网站和产出路径；不要依赖晨报脚本事后整理
- Cron 观测要求：晨报必须展示 task-service run 时间轴；`empty-ok`、timeout、runner error 都要写入 issues，避免 02:00-06:00 这类空档被误判
- 调研日报口径要求：先做源记录对账，分别列出 Research、outputs、memory、issues；`runner ok`、Research 文件存在、日报引用成功都不能替代交付完整性
- Delivery Completeness 只能写最终状态；禁止在最终 memory 记录里保留 `待写入` / `pending` / `⏳`
- 产出归档：每 7 天归档 reports / Research 产出到 `Obsidian/Work/Owl/archive/YYYY-MM/`；`memory/` 永不由该归档流程处理
- 调研日报飞书文档：统一用详细版（含完整证据链+反证、分报告详读、证据矩阵、改进建议），不再发精简版
- 飞书文档创建：`feishu_doc create` 不支持 `content` 参数，必须分两步（create 拿 doc_token_placeholder → write 写入内容），否则生成空白文档

## 📚 历史归档入口

- 历史运行案例、旧阶段问题、版本里程碑：`docs/owl-memory-archive.md`
- 文件存储规范：`docs/openclaw-file-storage-standard.md`
- 产出归档规则：`docs/owl-output-archive-policy.md`

---

*最后更新：2026-06-28*
