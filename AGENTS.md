# AGENTS.md — BookVoice 项目工作约定

> 本项目基于 [aitk 框架](../aitk/),沿用 aitk 的全部 SOP。本文件**只列出 BookVoice 项目特有的约定**,通用规则参见 aitk 的 AGENTS.md。

---

## 1. 项目身份

- **名称**: BookVoice
- **目标**: 上传任意书籍 → 自动深度解读 → 合成中文有声音频
- **当前阶段**: Phase 1 MVP
- **语言**: 中文(代码标识符英文,注释/文档中文)
- **License**: MIT

## 2. 必读顺序(开始任何任务前)

1. 本文件(`AGENTS.md`)
2. `memory-bank/projectbrief.md` — 项目本质
3. `memory-bank/activeContext.md` — **上次停在哪、当前焦点**
4. `memory-bank/progress.md` — 完成什么、还剩什么
5. 涉及架构时按需读 `memory-bank/systemPatterns.md` / `techContext.md` / `decisions/`
6. 在做某 feature 时读 `specs/<feature>/`

Claude Code 已通过 `CLAUDE.md` 的 `@import` 自动加载第 2-4 步。

## 3. 任务结束前(必做)

- 评估更新 `memory-bank/activeContext.md` 与 `progress.md`
- 产生架构决策时写 ADR(`decisions/NNNN-*.md`)
- 用户说"update memory bank"时,逐个审查全部六个 memory-bank 文件

## 4. 角色分工(沿用 aitk)

5 个 subagent:`pm / architect / developer / tester / reviewer`。
详见 `.claude/agents/<role>.md`。

主对话作为 orchestrator,通过 Task 工具按需 spawn subagent。

## 5. BookVoice 特有的工作约束

### 5.1 五层 Pipeline 不变量

任何代码改动**不允许**破坏五层 Pipeline 的顺序与边界:

```
Parser → Analyzer → Style Router → Script Generator → TTS Engine
```

- 每层接受上一层的标准化输出
- 每层输出标准化 JSON 给下一层
- 不允许跨层直接调用(Parser 不能直接调 TTS)

### 5.2 SKILL 不重复实现解读逻辑

五种 SKILL(Storyteller / Analyst / Teacher / Philosopher / Narrator)的核心解读逻辑**只在 `prompts/` 下的 prompt 模板里**。`skills/*.py` 只是加载 + 调用 LLM,不写解读规则。

### 5.3 LLM 抽象层强约束

- 所有 LLM 调用走 `core/llm.py` 的统一接口
- **不允许**在业务代码里直接 import `openai` / `anthropic` SDK
- 切换 provider 通过环境变量或 `config.yaml`,不改业务代码

### 5.4 中文 prompt 写作约定

- prompt 主体用中文(便于阅读和维护)
- 变量名 / 字段名用英文(`{book_type}` 不用 `{书籍类型}`)
- 给 LLM 的输出格式约束用 JSON Schema,不用自然语言描述

### 5.5 测试用书的真实性

- 单元测试用合成/小段文本
- 集成测试**必须用真实书籍**(至少 1 本小说 + 1 本商业书)
- 真实书籍放 `tests/fixtures/`(注意 gitignored,版权)

## 6. License 与依赖严格规则

**项目目标后续可能商业化**,因此:

- ✅ 允许: MIT / Apache-2.0 / BSD / ISC / MPL-2.0
- ❌ 禁用: AGPL-3.0 / GPL-3.0(传染性)
- ⚠️ 谨慎: LGPL(动态链接 OK,静态链接慎重)
- ⚠️ 特例: Edge-TTS 客户端 GPL-3,**仅作为外部进程调用 Azure 服务,不修改源码**,不构成传染。详见 `decisions/0005-edge-tts-gpl-not-tainted.md`

任何引入新依赖,在 `architect` 评估后产 ADR,先检查 license。

## 7. 文件位置速查(BookVoice 特有)

| 你想做的事 | 去哪里 |
|---|---|
| 看项目当前进度 | `memory-bank/activeContext.md` + `progress.md` |
| 看为什么选 DeepSeek / MinerU / Edge-TTS | `decisions/0001-` 到 `0005-` |
| 看五层 Pipeline 设计 | `memory-bank/systemPatterns.md` |
| 看技术栈 / 依赖 / license | `memory-bank/techContext.md` |
| 看原始需求文档 | `docs/legacy/`(参考资料,**不是最新**) |
| 加新 SKILL | `prompts/<skill_name>.txt` + `skills/<skill_name>.py` + ADR |

## 8. 历史背景

本项目原为 Kiro AI 起草的需求设计,2026-05-23 整合进 aitk 框架后,**原 4 份 md 已归档到 `docs/legacy/`**。这些文件**仅供参考**,不再维护。最新状态以 `memory-bank/` 为准。
