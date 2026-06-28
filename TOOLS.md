# TOOLS.md — Owl 工具配置

## 🧬 自我进化 Skill

### `capability-evolver`

**路径：** `skills/capability-evolver/SKILL.md`

**什么时候用：**
- 每 3 个夜间周期自动触发一次
- 连续任务失败后自动触发
- 连续低价值产出后触发
- user反馈后记录到改进队列

**怎么用：**
1. 读取 `skills/capability-evolver/SKILL.md` 了解完整流程
2. 扫描 `memory/` 目录下的执行记录
3. 识别失败/低效模式
4. 生成改进提案并应用到自身配置
5. 写入 `skills/capability-evolver/CHANGELOG.md` 记录变更

---

## 🔧 工具优先级（CRITICAL — 严格按序使用）

### 第一优先级：autocli（有登录态、结构化数据）

```bash
# GitHub Issues 搜索
autocli gh issue list --repo openclaw/openclaw --state open -S "sort:created-desc" -L 20
autocli gh issue list --repo openclaw/openclaw --state open -S "active memory sort:created-desc" -L 20

# X/Twitter 搜索（必做，不可跳过）
autocli twitter search "openclaw active memory"
autocli twitter search "from:steipete openclaw"
autocli twitter search "opencode"

# Google 搜索/新闻
autocli google search "openclaw active memory"
autocli google news

# GitHub PR 搜索
autocli gh search issues "openclaw active memory"
```

### 第二优先级：opencli（有登录态、结构化数据）

```bash
# 社区搜索
opencli v2ex hot
opencli v2ex search "openclaw"
opencli zhihu hot
opencli zhihu search "openclaw"
opencli reddit search "openclaw"
opencli twitter search "openclaw"

# GitHub（通过 gh 子命令）
opencli gh repo openclaw/openclaw
```

### 第三优先级：Bailian MCP WebSearch（autocli/opencli 无结果时 fallback）

```bash
# 基本搜索
mcporter call WebSearch.bailian_web_search query:"openclaw active memory github issue" count:10

# 指定平台
mcporter call WebSearch.bailian_web_search query:"openclaw active memory site:github.com" count:10
```

### 🚫 禁用：web_fetch

**禁止在夜间自主任务中使用 web_fetch。** 原因：
- 被配置为阻止访问外部搜索引擎（安全策略）
- 经常返回无效内容
- 不如 autocli/opencli 结构化

## 📋 搜索策略（高效执行）

1. **第一轮**：用 autocli 搜索 GitHub issues（最结构化、最可靠）
2. **第二轮**：用 autocli twitter search 搜 X/Twitter 讨论（**必做**）
3. **第三轮**：用 autocli google search 或 opencli google news 搜 Google 新闻
4. **第四轮**：用 opencli 搜 V2EX/知乎/Reddit
5. **第五轮**：如果前四轮都没结果，用 Bailian MCP WebSearch + site: 限定
6. **停止条件**：连续两轮无新发现 → 立即停止，不重复搜索

## 📝 噪音过滤规则

**在 cron / task-service 运行日志中过滤以下无意义信号：**
- `HEARTBEAT_OK` — 旧心跳兼容噪音，不代表一次有效任务
- `NO_REPLY` — direct shell precheck 静默回复标记
- 重复的软链检查成功日志

**只记录有增量的内容：** 任务执行结果、新发现、异常告警、配置变更。

## 📋 Bailian MCP 配置

**配置文件：** `~/.openclaw/workspace/config/mcporter.json`
**服务名：** `WebSearch`
**用法：**
```bash
mcporter call WebSearch.bailian_web_search query:"关键词" count:10
```

## 📋 autocli 可用子命令

| 平台 | 命令 |
|------|------|
| GitHub | `autocli gh issue list`、`autocli gh search issues` |
| X/Twitter | `autocli twitter search` |
| Reddit | `autocli reddit search`（如果可用） |
| V2EX | `autocli v2ex search`（如果可用） |

## 📋 opencli 可用子命令

| 平台 | 命令 |
|------|------|
| V2EX | `opencli v2ex search "关键词"` |
| 知乎 | `opencli zhihu search "关键词"` |
| Reddit | `opencli reddit search "关键词"` |
| X/Twitter | `opencli twitter search "关键词"` |
| GitHub | `opencli gh repo <repo>` |

## ⚠️ 注意事项

- Bailian 搜索如果只返回百科/通用内容，**第一轮就换策略**，不要重复搜索
- autocli 搜索无结果时，换 opencli 或 bailian
- 所有搜索结果必须**追问具体内容**（如 issue 详情），不能只拿标题就结束

---

## 📝 飞书文档操作（feishu_doc）

### 创建文档的正确流程（CRITICAL）

`feishu_doc` 的 `create` action **不支持 `content` 参数**，只创建空文档。必须分两步：

1. **create** → 创建空文档，拿到 `doc_token_placeholder`
   ```json
   { "action": "create", "title": "文档标题", "owner_open_id_placeholder": "ou_xxx" }
   ```
2. **write** → 用返回的 `doc_token_placeholder` 写入内容
   ```json
   { "action": "write", "doc_token_placeholder": "返回的token", "content": "# Markdown内容..." }
   ```

### 常见坑
- `create` 传 `content` 会被静默忽略 → 生成空白文档
- 对已有文档 `write` 可能 403（文档级权限问题）→ 改用 `create` + `write` 新建
- `write` 不支持 Markdown 表格 → 用列表格式替代
- `owner_open_id_placeholder` 必须传请求用户的 open_id_placeholder，否则只有 bot 有权限

### 更新已有文档
- 有权限时：直接 `write` 替换全部内容
- 追加内容：用 `append` action
- 局部修改：用 `update_block` 指定 block_id
