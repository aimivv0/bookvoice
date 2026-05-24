---
name: write-adr
description: 当出现"为什么选 A 不选 B"、"应该用 X 还是 Y"、"我们要决定..."等架构/技术选型讨论时使用。这个 skill 会把讨论结果落地为 decisions/NNNN-*.md(MADR 格式)。
---

# Skill: 写架构决策记录 (ADR)

任何架构级 / 技术选型 / 影响多 feature 的决策**必须**落地为 ADR。口头讨论无效。

## 何时触发

- 选了一个技术方案("我们用 X 不用 Y")
- 引入新的核心依赖
- 改变现有约定(目录结构、命名、流程)
- 涉及 License / 商业化的决定
- 用户问"为什么选 X"且回答涉及多个候选方案

## 流程

### 1. 找下一个编号

```bash
ls decisions/ | grep -E '^[0-9]{4}-' | sort -r | head -1
```

下一个编号 = 上面结果的数字 + 1,补齐 4 位。

### 2. 命名规则

`decisions/NNNN-kebab-case-标题.md`

例如:
- `0001-claude-code-native-not-orchestrator.md`
- `0007-use-edge-tts-for-mvp.md`

### 3. 写 ADR

参考 `decisions/_template.md`,**全部字段**都要填,不要留 TODO。

### 必填章节

```markdown
# NNNN - <决策标题>

- **Status**: Accepted
- **Date**: YYYY-MM-DD
- **Deciders**: <谁参与了决策>

## Context and Problem Statement
<2-4 句话说清楚问题与背景>

## Decision Drivers
- 约束 1
- 约束 2

## Considered Options
1. **<选项 1>** — 一句话
2. **<选项 2>** — 一句话

## Decision Outcome
**Chosen option**: <选项 X>

### 理由
<为什么>

### 正面后果
- 好处 1

### 负面后果 / 取舍
- 代价 1

## Pros and Cons of the Options
(每个选项的优缺点)

## Links
- 相关 ADR
- 调研来源
```

### 4. Status 的生命周期

- `Proposed`: 提案阶段,还在讨论
- `Accepted`: 已采纳,执行中(默认状态)
- `Superseded by NNNN`: 被新决策替代(必须引用新 ADR 编号)
- `Deprecated`: 废弃但未被替代(少见)

**已 Accepted 的 ADR 不可修改**。如要推翻,新增一个 superseding ADR,引用旧的。

### 5. 写完后

- 在 `memory-bank/systemPatterns.md` 或 `techContext.md` 增加一行链接到本 ADR
- 在 `memory-bank/activeContext.md` 提及"产生了新 ADR"
- 在 `memory-bank/progress.md` 的"已完成"加一条

## 关键纪律

- ❌ **不要追溯改 ADR**: 不要因为后来发现选错了就改旧 ADR。新增 superseding ADR。
- ❌ **不要写空泛理由**: "因为更好"不算理由。要有具体事实(star/license/性能/调研结论)。
- ❌ **不要省略 Considered Options**: 即使只有一个选项也要列出来,说明"为什么没考虑其他"。
- ✅ **每个 ADR 独立完整**: 读 ADR 不需要回去翻对话历史就能理解决策。
