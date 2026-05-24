---
description: 生成交接摘要(切换对话、关电脑、换工具前用)。会自动 update memory bank,然后给用户一份"下次怎么接着干"的摘要。
---

执行**交接流程**,准备让下一个对话/会话/工具(可能是 Codex / Cursor)无缝接续:

## 步骤 1: 触发 update-memory skill

确保 `memory-bank/activeContext.md` 和 `progress.md` 是最新真实状态。

## 步骤 2: 检查未提交变更

```bash
git status
```

如果有未提交的关键变更,提醒用户:"建议先 commit 再交接,否则状态会丢"。

## 步骤 3: 输出交接摘要

```
🤝 交接摘要(给下一个 session/agent)

📌 项目: <projectbrief 一句话>

📍 上次停在
  <activeContext.md 的"现在在做什么">

📊 关键进度
  - <progress.md 最近完成的 3 项>

⏭️ 下次该做的事(按优先级)
  1. <activeContext.md 下一步>
  2. ...

⚠️ 需要注意
  - <阻塞/未澄清的事>

📂 关键文件
  - 看 memory-bank/activeContext.md 知道焦点
  - 看 specs/<当前 feature>/ 知道在做什么
  - 看 decisions/ 知道历史决策

🔧 给下一个 agent 的开场提示
  "我刚回到这个项目,请先按 aitk SOP 恢复上下文:
   1. 读 AGENTS.md
   2. 读 memory-bank/projectbrief.md
   3. 读 memory-bank/activeContext.md 和 progress.md
   4. 给我一份当前状态汇报,然后我们继续。"
```

把这段输出给用户,他可以直接复制粘贴到新对话或新工具里启动恢复。
