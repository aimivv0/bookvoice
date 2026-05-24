---
name: update-memory
description: 当用户说"update memory bank"、"更新记忆"、"保存状态"、"准备下班了"、"我们这一段先停下"等表示要保存进度时使用。这个 skill 会按 Cline Memory Bank 标准流程审查并更新六个 memory-bank 文件。
---

# Skill: 更新 Memory Bank

当用户触发"保存状态"意图时,**逐个审查所有 6 个 memory-bank 文件**,**重点更新** `activeContext.md` 和 `progress.md`(其他文件大部分时候不需要改)。

## 流程

### 1. 先读全部六个文件

不要跳过任何一个。即使你觉得 `projectbrief.md` 不会变,也要读 — 用来确认本次变更没偏离根本目标。

文件顺序:
1. `memory-bank/projectbrief.md`
2. `memory-bank/productContext.md`
3. `memory-bank/systemPatterns.md`
4. `memory-bank/techContext.md`
5. `memory-bank/activeContext.md`
6. `memory-bank/progress.md`

### 2. 对每个文件判断"是否需要更新"

| 文件 | 触发更新的条件 |
|---|---|
| `projectbrief.md` | 项目根本目标/定位发生变化(极罕见) |
| `productContext.md` | 用户体验目标变化、新增/删除核心痛点 |
| `systemPatterns.md` | 架构变了、新增模式、修改组件关系 |
| `techContext.md` | 技术栈变了、新增/移除依赖、环境约束变化 |
| `activeContext.md` | **几乎每次都更新**:当前焦点、下一步、最近决策 |
| `progress.md` | **几乎每次都更新**:完成了什么、新遇到的问题 |

### 3. 更新时的纪律

- ✅ **真实状态**: progress.md 写实际状态,"已完成"必须真的能跑通
- ✅ **绝对日期**: 写"2026-05-23",不写"昨天"、"上周"(时间相对引用会过期)
- ✅ **简短为美**: 每个文件保持精炼,不要灌水。 activeContext.md 控制在 200 行内
- ✅ **删旧的**: 不要让 activeContext.md 变成历史日记,过时焦点要清理(历史在 git log)
- ✅ **顺手处理 ADR**: 本次有架构级决策的话,新增 `decisions/NNNN-*.md`(参考 `decisions/_template.md`)

### 4. 把 task list 反映到 progress.md

如果用户用 TaskCreate/TaskUpdate 管理任务,把当前任务清单的状态同步到 progress.md 的"已完成 / 进行中 / 待办"三段。

### 5. 最后的输出

更新完成后,给用户一份**简短摘要**:

```
✅ Memory Bank 已更新:
- activeContext.md: <一句话总结改了什么>
- progress.md: <一句话总结改了什么>
- (其他改动的文件)
- (新增的 ADR,如有)

下次打开项目时,Claude 会从 activeContext.md 接着干: <一句话说下次该做什么>
```

## 关键提醒

- ❌ **不要只更新 activeContext** 就声称"完成了"。其他文件也要扫一遍,即使不改。
- ❌ **不要重写整个文件**,优先用 Edit 工具做精确修改。
- ❌ **不要在 progress.md 美化数据**。如果某个任务 80% 完成但卡住了,就写 80% 卡住,不写"接近完成"。
