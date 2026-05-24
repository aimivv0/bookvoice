# <Feature Name> — Design

**Status**: Draft
**Based on**: requirements.md @ <commit hash 或日期>
**Created**: YYYY-MM-DD

> 在 requirements.md 进入 `Approved` 状态后再开始填写本文件。

---

## 高层架构

(ASCII 架构图或简短文字描述)

```
[输入] → [模块 A] → [模块 B] → [输出]
```

## 模块拆分

| 模块 | 职责 | 输入 | 输出 |
|---|---|---|---|
| A | ... | ... | ... |
| B | ... | ... | ... |

## 关键接口

```python
# 例子:模块 A 的对外接口
def parse(file_path: str) -> ParsedBook:
    """..."""
```

## 数据流

(描述数据怎么在模块间流转,可能用序列图或步骤列表)

1. 用户上传文件 → ...
2. ...

## 关键决策

(本 feature 内部的小决策直接列在这里;跨 feature 的重大决策另开 `decisions/NNNN-*.md`)

- **决策 1**: <做什么>
  - 理由: <为什么>
- **决策 2**: ...

## 技术栈

- 语言: <Python 3.10+ / TypeScript / ...>
- 主要依赖:
  - `<package>` (version) — <用途> — License: MIT/Apache/...

## 测试策略

- 单元测试: 覆盖 <哪些>
- 集成测试: 覆盖 <哪些>
- E2E: 覆盖 <哪些>

## 已知风险

- ⚠️ <风险 1> → 缓解: <怎么应对>

## 不在本 design 范围

- <明确说明哪些是后续 feature 的事,避免 scope creep>
