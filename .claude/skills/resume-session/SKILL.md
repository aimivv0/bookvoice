---
name: resume-session
description: 当用户说"接着干"、"上次做到哪了"、"回顾一下我们之前的工作"、"我回来了"、"我们在哪一步"或类似表示"恢复上下文"时使用。这个 skill 会按 aitk 标准 SOP 重新加载项目状态,告诉用户上次停在哪、当前焦点、下一步该做什么。
---

# Skill: 恢复会话上下文

当用户表示"回来继续做"时,**不要**直接根据印象动手。按以下 SOP 重新加载状态:

## SOP

### 1. 读必读文件(按顺序)

1. `AGENTS.md` — 项目工作原则
2. `memory-bank/projectbrief.md` — 项目本质
3. `memory-bank/activeContext.md` — **上次停在哪、当前焦点**
4. `memory-bank/progress.md` — 完成/待办/已知问题

如果 SessionStart hook 已经把 activeContext + progress 注入了 context,第 3、4 步可以跳过。但 **`AGENTS.md` 和 `projectbrief.md` 必须每次都读** — 它们不会自动注入。

### 2. 检查 task list

调用 TaskList 工具看当前 task 状态。

### 3. 按需读 specs

如果 `activeContext.md` 提到"正在做 feature X",读 `specs/<X>/{requirements, design, tasks}.md`。

### 4. 给用户简短汇报

输出格式:

```
📍 上次停在: <activeContext.md 的"现在在做什么">

✅ 已完成:
  - <progress.md 最近完成的 2-3 项>

🔄 进行中:
  - <progress.md 进行中的事>

⏳ 下一步建议:
  <activeContext.md 的"下一步"或基于 progress 推断>

⚠️ 阻塞/待澄清:
  - <如果有>

(任务管理用 task list 跟踪,当前 N 个 pending,M 个 in_progress)
```

### 5. 确认理解

用一句话问用户:"按这个状态继续 <下一步>,可以吗?"

## 关键纪律

- ✅ **必须读 4 个核心文件**,不要凭印象
- ✅ **如果发现 activeContext 信息过期**(例如说要做的事用户已经在对话里说改方向了),提醒用户先 `update-memory`
- ❌ **不要直接动手**,先汇报状态给用户确认
- ❌ **不要复述全部 progress.md**,只摘最近 2-3 项 + 进行中 + 阻塞
