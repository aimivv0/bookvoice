# 0001 - LLM 选 DeepSeek 为主,GLM-4-Flash 为备,Claude 为高端选项

- **Status**: Accepted
- **Date**: 2026-05-23
- **Deciders**: 用户 + Claude

## Context and Problem Statement

BookVoice 需要做书籍分析、脚本生成等大量 LLM 调用。一本 8 万字的书,Map+Reduce+脚本生成总共约 38000 token。用户的约束是"完全免费 + 保证质量 + 中文优先"。需要确定默认 LLM 与抽象层支持的 provider 列表。

## Decision Drivers

- ✅ 完全免费或接近免费(用户硬约束)
- ✅ 中文质量好
- ✅ 不占用本地内存(用户机器 8-16GB,跑不动 7B+ 本地模型)
- ✅ 灵活切换(避免 vendor lock-in)
- ✅ License 干净(SDK 不能传染)

## Considered Options

1. **OpenAI GPT-4o** — 质量最强,中文好,**收费**
2. **Anthropic Claude 3.5** — 质量强,中文好,**收费**
3. **DeepSeek-V3 API** — 中文最强(国产),**1元/100万 token**(几乎免费),Anthropic API 兼容
4. **智谱 GLM-4-Flash** — **完全免费 tier**,中文质量良好,Anthropic API 兼容
5. **本地 Qwen2.5-7B** — 完全免费,但需 16GB+ 内存 / GPU
6. **本地 Llama 3.1** — 同上

## Decision Outcome

**Chosen option**: **DeepSeek 默认** + GLM-4-Flash 备 + Claude opt-in。

### 具体策略

- **默认 provider**: DeepSeek-V3
- **完全免费 fallback**: GLM-4-Flash(用户没付费意愿时)
- **高端 opt-in**: Claude(用户想要最高质量时)
- **抽象层 `core/llm.py`** 统一接口,切换不动业务代码

### 理由

- DeepSeek 一本书成本 ≈ ¥0.04,实质等于免费,且中文质量是国产模型 SOTA
- GLM-4-Flash 完全免费但质量略低,作为兜底
- Claude 给愿意付费的用户(质量天花板)
- 本地模型排除:用户内存不够
- 三个 provider 都通过 Anthropic API 兼容层接入(`ANTHROPIC_BASE_URL` 切换),抽象层实现极简

### 正面后果

- ✅ 默认即免费/极廉价,符合用户硬约束
- ✅ 中文质量有保证
- ✅ 用户可一行配置切换 provider
- ✅ License 干净(三家 SDK 都 MIT)
- ✅ 与 aitk 的 LLM 配置一致(`.claude/settings.local.json.example`)

### 负面后果 / 取舍

- ❌ DeepSeek/GLM 偶尔 API 故障 — 抽象层做重试 + fallback
- ❌ 国产 LLM 在某些题材上可能比 Claude 弱(如哲学深度) — 用户可 opt-in Claude
- ❌ 不支持离线 — 接受(用户机器跑不动本地模型)

## Pros and Cons of the Options

### GPT-4o
- ✅ 质量最强
- ❌ 收费(违反用户约束)

### Claude
- ✅ 质量强,符合 Anthropic API 标准
- ❌ 收费,不能做默认 — 作为 opt-in 选项

### DeepSeek
- ✅ 中文最强,几乎免费,Anthropic API 兼容
- ⚠️ 国产 API 偶尔不稳

### GLM-4-Flash
- ✅ 完全免费
- ⚠️ 质量略低于 DeepSeek-V3

### 本地 Qwen / Llama
- ❌ 内存不够,排除

## Links

- DeepSeek Anthropic 兼容文档: https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code
- 智谱 GLM: https://bigmodel.cn/
- aitk 的 `.claude/settings.local.json.example` 已配置三种 provider 示例
