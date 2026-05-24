# <Feature Name> — Tasks

**Status**: Draft
**Based on**: design.md @ <commit hash 或日期>
**Created**: YYYY-MM-DD

> 在 design.md 进入 `Approved` 状态后再填写本文件。任务粒度:每个 task 可在 1-2 小时内独立验证。

---

## 任务清单

按依赖顺序列出。每个 task 必须有可观察的"验收方式"。

- [ ] **T1**: <任务标题>
  - 描述: <做什么>
  - 验收: <怎么验证完成,例如:运行 `pytest tests/test_X.py` 全部通过>
  - 依赖: 无 | T0
  - 角色: developer | tester | ...

- [ ] **T2**: <任务标题>
  - 描述: ...
  - 验收: ...
  - 依赖: T1
  - 角色: ...

- [ ] **T3**: ...

## 当前进度

**完成**: (任务编号列表)
**进行中**: (任务编号)
**阻塞**: 无 | <任务编号> — 原因: <什么>

## 关联 commit

(记录关键 commit 与对应的 task,方便回溯)

- T1 完成: <commit hash>
- T2 完成: <commit hash>
