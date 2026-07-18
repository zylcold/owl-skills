# Owl Task Definition Template

> 用于 `task-add --file` 的输入。任务定义只包含稳定配置，不包含运行状态。

```json
{
  "id": "stable-english-slug",
  "title": "Readable task title",
  "agent": "owl",
  "priority": "P1",
  "weight": 25,
  "schedule": {"every_hours": 24},
  "night_window": true,
  "market_sensitive": false,
  "description": "Question, scope, expected value and artifact",
  "sources": [
    "specific official/API/community source"
  ],
  "acceptance": [
    "observable evidence requirement",
    "artifact path requirement",
    "quality and prohibited-output requirement"
  ],
  "skills": ["owl-research"],
  "notes": []
}
```

主技能只选一个：

- 通用研究：`owl-research`
- 金融市场与中国行业：`owl-financial-research`
- 黄金：`owl-gold-research`
- 重点科技公司：`owl-megacap-equity-research`
- RSS：`owl-rss-daily-workflow`
- Hermes：`owl-hermes-ecosystem`

创建与验证：

```bash
python3 scripts/owl-task-service.py task-add --file tasks/definitions/<id>.json
python3 scripts/owl-task-service.py task-show --task-id <id>
```

不要在输入中加入 `status`、`last_run`、`next_due`、`fail_count`、`value_score` 或 `skipped_cycles`；这些字段由 task-service 状态机维护。
