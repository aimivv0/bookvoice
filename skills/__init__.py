"""五种解读 SKILL。

每种 SKILL 对应一个 prompt 模板 (prompts/<skill>.txt) + 一个 Python 模块。
**核心解读规则只写在 prompt 里**,Python 模块只负责加载 + 调 LLM(见 AGENTS.md 5.2)。

| SKILL        | book_type            | 适用 |
|--------------|----------------------|------|
| storyteller  | fiction              | 小说 |
| analyst      | business / science   | 商业 / 科普 |
| teacher      | practical / tech     | 工具书 / 技术 |
| philosopher  | philosophy           | 哲学 |
| narrator     | history / biography  | 历史 / 传记 |
"""
