---
description: 查看 aitk 项目当前状态(active context、进度、阻塞、task 摘要)
---

读以下文件并给用户一份**项目状态卡片**:

1. `memory-bank/activeContext.md`
2. `memory-bank/progress.md`
3. TaskList 工具

输出格式:

```
📍 当前焦点
  <activeContext.md 的"现在在做什么"一句话>

📊 进度(最近)
  ✅ 已完成: <progress.md 最近 3 项>
  🔄 进行中: <progress.md 进行中>
  ⏳ 待办:   <progress.md 主要待办,最多 3 项>

⚠️ 阻塞/已知问题
  <progress.md 已知问题部分>

📋 Task list
  <TaskList 结果摘要,只显示 in_progress 和最近的 pending>

📂 当前 feature
  <如果在做某个 specs/<name>/,显示它的 Status>
```

不要超过 30 行。
