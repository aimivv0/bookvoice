# 0006 - 加入 custom provider 支持 OpenAI 兼容中转站

- **Status**: Accepted
- **Date**: 2026-05-24
- **Deciders**: 用户 + Claude

## Context and Problem Statement

ADR 0001 锁定了 DeepSeek/GLM/Claude 三家,全部走 Anthropic API 兼容端点。但用户实际场景里很常见用 **OpenAI 兼容的中转站 / freemodel 网关**(one-api / new-api / 各类 GPT 中转),URL 形如 `.../v1/chat/completions`。这类端点不被现有 `anthropic` SDK 直接消费。需要扩展 LLM 抽象层以支持。

## Decision Drivers

- ✅ 用户已有 OpenAI 兼容中转站 key,要能直接接入
- ✅ 不破坏现有三家(DeepSeek/GLM/Claude)的接入
- ✅ License 干净(必须 MIT/Apache,不能引入 GPL/AGPL)
- ✅ 维护成本可控(不增加大型抽象层依赖)
- ✅ 保持 `core/llm.py` 单一入口、`LLMMessage`/`LLMResponse` 协议不变

## Considered Options

1. **加 `openai` SDK + 在 `LLM` 类内按 protocol 分派** — 引入官方 SDK,新增 `custom` provider 走 openai 协议,其余三家不动
2. **改用 LiteLLM 统一抽象** — 用 LiteLLM 替换 anthropic SDK,LiteLLM 同时支持 anthropic/openai 等十几家
3. **httpx 直连 + 手写翻译** — 不引入新 SDK,手写 request/response 转换
4. **不支持 OpenAI 兼容,要求用户找 anthropic 兼容的中转站** — 拒绝场景

## Decision Outcome

**Chosen option**: **选项 1,引入 `openai` SDK 加 custom provider**。

### 具体策略

- `ProviderConfig` 新增 `protocol: Literal["anthropic", "openai"]` 字段
- 新增 `custom` provider,`protocol="openai"`,`base_url` / `default_model` 默认 None
- 三个新 env 变量(仅 custom provider 解析):
  - `BOOKVOICE_LLM_BASE_URL` — 中转站地址(如 `https://api.proxy.com/v1`)
  - `BOOKVOICE_LLM_API_KEY` — 中转站 key
  - `BOOKVOICE_LLM_MODEL` — 模型名(如 `gpt-4o` / `deepseek-chat` / `claude-sonnet-4-5`)
- `LLM.chat()` 按 protocol 分派 `_chat_anthropic()` / `_chat_openai()`
- 现有 DeepSeek/GLM/Claude 三家**完全不变**

### 理由

- `openai` SDK 是官方维护、MIT license、与现有 `anthropic` SDK 用法对称,几乎零学习成本
- LiteLLM 看起来更通用,但引入额外抽象层 + 自定义错误体系 + 600KB+ 二级依赖,**对一个单文件需求过度**
- 手写 httpx 等于重新发明轮子(重试、流式、超时、错误分类),省 1 个依赖换 100 行代码,不划算
- 中转站场景非常普遍,值得做"正规"接入而非临时 hack

### 正面后果

- ✅ 用户的 OpenAI 兼容 key 可直接填进 `.env`,无需改业务代码
- ✅ 现有三家与现有测试 0 影响
- ✅ `core/llm.py` 仍是唯一 LLM 入口(满足 AGENTS.md 5.3)
- ✅ 未来再加 provider(Gemini API / Bedrock)同样的 protocol 分派模式

### 负面后果 / 取舍

- ❌ 多一个 SDK 依赖(`openai>=1.50`,MIT,~5MB 含 typing 数据)— 可接受
- ❌ `LLM` 类多一条分支,代码量从 ~190 → ~280 行 — 可接受
- ❌ 用户用 custom provider 时无法享受 anthropic SDK 的某些专属功能(如 ephemeral cache control)— MVP 不需要,留 future

## Pros and Cons of the Options

### 选项 1: openai SDK + custom provider
- ✅ 官方 SDK,MIT,与 anthropic SDK 用法对称
- ✅ 现有代码 0 破坏
- ✅ 错误重试、超时直接复用 SDK
- ❌ 多一个依赖、多一条 chat() 分支

### 选项 2: LiteLLM 替换
- ✅ 一个 SDK 通吃 10+ 家
- ❌ 引入大型中间层(600KB+ 二级依赖)
- ❌ 错误体系自定义,重试/超时语义可能与 anthropic SDK 微妙不同
- ❌ 现有所有测试 mock anthropic.Anthropic,要全改

### 选项 3: httpx 直连 + 手写翻译
- ✅ 不引入新 SDK
- ❌ 重新发明轮子(重试、流式、错误分类、tokens 统计)
- ❌ 维护负担长期高

### 选项 4: 不支持,要求 anthropic 兼容中转
- ❌ 用户实际拿到的就是 OpenAI 兼容 key,场景被堵死
- ❌ 拒绝合理需求

## Links

- ADR 0001 - LLM provider 选型(DeepSeek/GLM/Claude)
- OpenAI Python SDK: https://github.com/openai/openai-python (MIT)
- one-api 中转开源项目: https://github.com/songquanpeng/one-api(参考中转站协议)
