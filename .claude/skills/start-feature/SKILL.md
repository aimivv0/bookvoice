---
name: start-feature
description: 用户表示要开始一个新功能/feature 时使用。例如说"我想加一个 X 功能"、"开始做 Y"、"我们来实现 Z"。这个 skill 会引导走完 Spec→Design→Tasks 的标准流程,而不是直接跳到写代码。
---

# Skill: 启动新 Feature

当用户表示要做新功能时,**不要**直接开始写代码。按以下流程走:

## 步骤 1: 命名与初始化

1. 和用户确认 feature 名称(kebab-case,例如 `pdf-parser`、`genre-router`)
2. 创建 `specs/<feature-name>/` 目录
3. 从 `specs/_template/` 复制三个空模板:`requirements.md`、`design.md`、`tasks.md`

## 步骤 2: Spec 阶段(PM)

通过 Task 工具 spawn `pm` subagent:

> PM,请为 feature `<name>` 起草 requirements.md。用户的初始描述是: <用户原话>

PM 会:
- 用 AskUserQuestion 澄清需求
- 输出符合 EARS 语法的验收标准
- 标记边界(不做什么)

完成后,**让用户确认** requirements.md 的 Status 改为 `Approved`,再进下一步。

## 步骤 3: Design 阶段(Architect)

requirements 通过后,spawn `architect`:

> Architect,基于 `specs/<name>/requirements.md`,请输出 design.md。

Architect 会:
- 评估候选方案
- 产出架构与接口设计
- 对关键决策产出 `decisions/NNNN-*.md`

完成后,**让用户确认** design.md 的 Status 改为 `Approved`,再进下一步。

## 步骤 4: Tasks 阶段(Developer)

design 通过后,spawn `developer`:

> Developer,基于 `specs/<name>/design.md`,请拆 tasks.md(可独立验证的小任务清单)。**还不要开始写代码**。

完成后,**让用户确认任务粒度合理**,再进入实现。

## 步骤 5: 实现循环

每个 task:
1. spawn `developer` 实现一个 task
2. spawn `tester` 写/跑测试
3. 完成后更新 `tasks.md` 的勾选
4. 更新 `memory-bank/progress.md`
5. 进入下一个 task

## 步骤 6: 合并前

全部 task 完成后,spawn `reviewer` 做最终审查。Reviewer Approved 后:
- 更新 `memory-bank/activeContext.md`:focus 转向下一件事
- 更新 `memory-bank/progress.md`:整个 feature 标记完成
- 把 spec 的 Status 全部改为 `Done`

## 关键纪律

- ❌ **不要跳阶段**: spec 没 Approved 不进 design;design 没 Approved 不进 tasks
- ❌ **不要让一个 subagent 干别的角色的活**(PM 不写代码,Architect 不实现)
- ✅ **每个阶段产出 markdown 文档**,过程有迹可循
- ✅ **每次 spawn subagent 前**,主对话(orchestrator)先简短说明上下文
