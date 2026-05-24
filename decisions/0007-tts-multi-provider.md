# 0007 - TTS 多 provider 抽象层(Edge-TTS + SiliconFlow CosyVoice 2)

- **Status**: Accepted
- **Date**: 2026-05-24
- **Deciders**: 用户 + Claude(architect)

## Context and Problem Statement

P1 MVP 完成后,用户最大反馈是 **「Edge-TTS 声音不自然」**(activeContext.md 已记录)。同时项目 Phase 2 路线图明确要支持多家 TTS provider(豆包 Seed-TTS / Qwen3-TTS / SiliconFlow CosyVoice 等)。

当前 `core/tts_engine.py`(~110 行)硬绑 Edge-TTS:无配置选择、无 provider 抽象。要满足两件事:

1. **默认升级 TTS 质量**:接入 SiliconFlow CosyVoice 2(MOS 5.53,流式 150ms,中文字符错误率显著低于 Edge-TTS),但保留零配置场景下 Edge-TTS 永久可用
2. **建立抽象层**:future 加豆包 / Qwen3-TTS / Fish-Speech 时**零业务代码改动**(类比 `core/llm.py` 的 LLM 多 provider 抽象)

本 ADR 锁定**抽象层的具体实现策略**与**P2 第一个 provider 选 CosyVoice 2** 的理由。

## Decision Drivers

- ✅ **用户已明确反馈 Edge-TTS 不自然** — 升级 TTS 是 P2 第一痛点
- ✅ **AGENTS.md 5.1**: 不破坏五层 Pipeline 边界 — 抽象层只动 Layer 5 内部
- ✅ **AGENTS.md 5.3**: 业务代码禁止直接 import TTS SDK,所有调用走 `core/tts_engine.synthesize()` 单一入口
- ✅ **零配置仍可用** — 新人 / 离线 / 不愿注册 key 的用户必须能跑通(Edge-TTS 永久 fallback)
- ✅ **License 干净** — 不引入 GPL/AGPL 传染源(MIT/Apache/BSD 优先)
- ✅ **维护成本可控** — 不引入大型抽象库(如 `tts-toolkit` / `LiteLLM for TTS`),与 `core/llm.py` 单文件 + protocol 分派同构
- ✅ **未来 provider 扩展低门槛** — 加豆包只需新建 `core/tts_providers/doubao.py` + `PROVIDERS` 表添一行

## Considered Options

### Provider 选型(P2 第一个升级 provider)

1. **SiliconFlow CosyVoice 2-0.5B**(OpenAI 兼容 API,$7.15/M UTF-8 字节,新人 14 元免费额度 ≈ 28 万中文字符,流式 150ms,MOS 5.53)
2. **字节豆包 Seed-TTS 2.0**(火山引擎控制台,定价更优惠但需企业认证,中文情感更丰富)
3. **阿里 Qwen3-TTS**(阿里百炼,与豆包定价接近,中文方言强)
4. **Fish-Speech 本地推理**(开源 MIT,但 7B 模型 + GPU 推理,违反 < 4GB 内存约束)

### 抽象层架构

A. **函数式 dispatch**(类似 `core/parser.py` 按文件后缀分派) — 一个大 `synthesize()` 内 if-elif provider 名
B. **类 + Protocol**(每个 provider 一个 class,顶层 dispatch 按 provider 名实例化) — 配合 `TTSProviderConfig` 数据类
C. **PROVIDERS 表 + protocol 字段**(类似 `core/llm.py` 的 `ProviderConfig` + `_build_anthropic_call` / `_build_openai_call` 分派) — 数据驱动 + 协议分派两层
D. **引入第三方抽象库**(如 `tts-toolkit` 或自建大型多 provider middleware)

## Decision Outcome

**Chosen options**:
- **Provider**: SiliconFlow CosyVoice 2-0.5B(作为默认升级路径)+ Edge-TTS(永久免费 fallback)
- **架构**: **选项 B + C 的组合** — `PROVIDERS` 配置表 + 具体 Provider 类(Protocol structural typing)+ 顶层 dispatch

### 具体策略

1. **新建 `core/tts_providers/` 子包**:
   - `__init__.py`:`PROVIDERS` 表 + `TTSProviderConfig` 数据类 + `DEFAULT_PROVIDER = "cosyvoice"`
   - `base.py`:`TTSProvider` Protocol + 共享异常体系(`TTSError` / `TTSConfigError` / `FFmpegNotFoundError`)+ `get_retryable_exceptions(protocol)` 工厂
   - `edge.py`:`EdgeProvider` 类(P1 `_synthesize_section` 逻辑迁过来)
   - `cosyvoice.py`:`CosyVoiceProvider` 类(复用 `openai>=1.50` SDK)

2. **`core/tts_engine.py` 顶层重构**:
   - `synthesize()` 签名新增 `provider=None, voice=None, api_key=None, base_url=None, max_retries=3, timeout_sec=120.0`
   - 解析路径:`_resolve_provider` / `_resolve_voice` / `_resolve_api_key` / `_resolve_base_url`(与 `core/llm.py` 同构)
   - **隐式默认场景下无 key 静默 fallback edge**,**显式指定 cosyvoice 无 key 报错**(EARS 2 / 3)
   - 顶层循环 sections,每段用 tenacity 装饰器重试 3 次(1s → 4s → 16s)

3. **配置侧**:
   - `.env.example` 加 `SILICONFLOW_API_KEY` / `SILICONFLOW_BASE_URL` / `BOOKVOICE_TTS_PROVIDER`
   - `config.yaml` 的 `tts.provider` 加 `cosyvoice` 允许值
   - `cli.py` 加 `--tts-provider [cosyvoice|edge]` 选项

4. **CosyVoice 走 OpenAI 兼容协议**:`openai.OpenAI(base_url="https://api.siliconflow.com/v1").audio.speech.with_streaming_response.create(...)`,与 ADR 0006 的 LLM custom provider 同 SDK

### 理由

- **Provider 选 CosyVoice 2**:
  - 价格友好(14 元免费额度跑 ~80 本 15 分钟书)— 与"完全免费"约束兼容(注册即免费 tier)
  - OpenAI 兼容协议 — openai SDK 已装,零新依赖
  - 中文质量公认优秀(MOS 5.53 vs Edge-TTS),用户实测痛点直接解决
  - 豆包 / Qwen3-TTS 接入门槛更高(企业认证 / 复杂签名)留 P3 评估
- **架构选 B+C 组合**:
  - **PROVIDERS 表(选项 C)**:配置数据集中、`--help` / 文档可一次性读取、新 provider 加表里一行
  - **Provider 类(选项 B)**:每个 provider 一个文件,职责单一,SDK 调用与拼接逻辑分离
  - **Protocol(structural typing)**:不强制继承,Python 风格,future 加 provider 不考虑 MRO
  - 与 `core/llm.py` 的 `_build_anthropic_call` / `_build_openai_call` 同构,但 LLM 是 1 协议 N 方法,TTS 是 N provider 1 方法 — Protocol 更合适
  - 选项 D(第三方抽象库)引入额外依赖 + 自定义错误体系,与 `core/llm.py` 不一致,**过度工程**

### 正面后果

- ✅ **用户体验**:默认 TTS 质量从 Edge-TTS(机械)升到 CosyVoice 2(MOS 5.53,人耳接近真人)
- ✅ **零配置仍可用**:无 SILICONFLOW_API_KEY 静默 fallback edge,新人不被卡(EARS 2)
- ✅ **业务代码 0 改动**:`cli.py` / `dryrun.py` 只透传 `--tts-provider` 参数,所有逻辑封装在 `core/tts_engine`(EARS 14)
- ✅ **未来扩展低门槛**:加豆包 = 新建 `core/tts_providers/doubao.py` + 表加一行,业务代码 0 改动(EARS 15)
- ✅ **与 LLM 抽象层同构**:开发者学习一次范式,两边通用
- ✅ **License 干净**:`openai` MIT、`edge-tts` GPL-3 客户端(ADR 0005 已澄清)、`pydub` MIT、`tenacity` Apache-2.0

### 负面后果 / 取舍

- ❌ **代码量增加**:`core/tts_engine.py` 从 110 行 → 总计约 350 行(顶层 200 + 4 个 provider 文件 150)— 可接受,与 LLM 抽象层规模相当
- ❌ **新增运行依赖**:SiliconFlow 账号(用户自注册,送 14 元免费额度)— 业务代码上无强制依赖,fallback 兜底
- ❌ **CosyVoice 计费**:虽然免费额度足够 ~80 本书,但用完后是付费(¥50/百万中文字符)— 用户需自己监控,文档要写清楚
- ❌ **MP3 拼接 click 噪音风险**:不同编码器的帧边界拼接可能引入微弱 click(见 design.md 风险 2)— pause 静音段 mask + future crossfade 缓解
- ❌ **单段失败 sunken cost**:30 分钟书 ≈ 25 段,最后一段失败浪费前面所有 SiliconFlow 计费 — 本 feature 不做 checkpoint,留 P3
- ❌ **Voice ID 跨 provider 不可移植**:`zh-CN-YunyangNeural`(edge)≠ `FunAudioLLM/CosyVoice2-0.5B:alex`(cosyvoice),用户切 provider 时需重学 voice ID — 接受(原样透传,不做翻译表)

## Pros and Cons of the Options

### Provider 选型对比

#### 选项 1: SiliconFlow CosyVoice 2-0.5B(选中)
- ✅ OpenAI 兼容协议,openai SDK 直接用
- ✅ 14 元新人免费额度,实际能跑 ~80 本 15 分钟书
- ✅ MOS 5.53,中文字符错误率显著低于 Edge-TTS
- ✅ 流式 150ms 延迟(虽然本 feature 不用 streaming)
- ✅ 8 个预置音色,中英日韩 + 中文方言(粤语/四川/上海/天津)
- ❌ 免费额度用完后付费(¥50/百万中文字符)
- ❌ 个人开发者注册门槛(手机号),不是完全零配置

#### 选项 2: 字节豆包 Seed-TTS 2.0
- ✅ 中文情感表现丰富(官方 demo 听感最强)
- ✅ 火山引擎账号体系成熟
- ❌ 需要企业认证或复杂控制台流程,个人门槛高
- ❌ API 签名机制复杂(非 OpenAI 兼容),需新 SDK
- ❌ 定价不透明,免费额度政策频繁变化

#### 选项 3: 阿里 Qwen3-TTS
- ✅ 阿里百炼 API,文档齐全
- ✅ 中文方言强(粤语 / 四川话)
- ❌ 非 OpenAI 兼容,需引入 dashscope SDK
- ❌ 与 Qwen 系列绑定,后续如果切其他 LLM provider 不友好

#### 选项 4: Fish-Speech 本地推理
- ✅ 完全开源 MIT,免费
- ❌ 7B 模型,本地推理需 GPU + 8GB+ VRAM
- ❌ 违反 < 4GB 内存约束(projectbrief.md)
- ❌ 不符合"零配置可跑"目标

### 抽象层架构对比

#### 选项 A: 函数式 dispatch
- ✅ 最简单,~100 行可搞定
- ❌ 顶层函数臃肿,if-elif provider 名不可扩展
- ❌ Edge / CosyVoice 的 SDK 初始化逻辑混在一处
- ❌ 与 `core/llm.py` 风格不一致

#### 选项 B+C(选中): PROVIDERS 表 + Provider 类
- ✅ 配置数据集中,业务逻辑分散到 provider 类
- ✅ Protocol structural typing 不强制继承,Python 风格
- ✅ 与 `core/llm.py` 同构(`ProviderConfig` + `_build_*_call`)
- ✅ Future 加 provider 改动最小(一个新文件 + 表加一行)
- ❌ 4 个文件比 1 个文件复杂,学习成本略高
- ❌ Protocol vs ABC 选择需要解释(design.md 决策 1)

#### 选项 B 单独(只用类,不用 PROVIDERS 表)
- ✅ 类继承结构清晰
- ❌ provider 默认值散落在各类 `DEFAULT_VOICE` 常量,文档难一处读
- ❌ `--help` 列 provider 时需要遍历所有类,反模式

#### 选项 D: 第三方抽象库
- ✅ 一次性接 N 家
- ❌ 引入大型依赖(类比 LiteLLM,本项目 ADR 0006 已拒绝)
- ❌ 错误体系自定义,与现有 LLM 抽象不一致
- ❌ 抽象库本身可能不维护 / 半路弃坑(Python TTS 生态没有公认的事实标准)

## Links

- **本项目 ADR 0006**:custom LLM provider 加 OpenAI 兼容协议 — 本 ADR 直接借用 openai SDK 和 protocol 分派思路
- **本项目 ADR 0003**:Edge-TTS 选型 — 本 ADR 不推翻,Edge-TTS 作为永久 fallback 保留
- **本项目 ADR 0005**:Edge-TTS GPL-3 客户端不传染澄清 — 抽象层重构后此论证仍成立(EdgeProvider 仍是外部进程调用 Azure)
- **本 feature requirements**:`specs/tts-multi-provider/requirements.md`
- **本 feature design**:`specs/tts-multi-provider/design.md`
- **SiliconFlow CosyVoice 2 文档**:https://docs.siliconflow.cn/cn/api-reference/audio/create-speech
- **SiliconFlow TTS 用户指南**:https://docs.siliconflow.cn/en/userguide/capabilities/text-to-speech
- **CosyVoice 2 模型主页**:https://www.siliconflow.com/models/funaudiollm-cosyvoice2-0-5b
- **CosyVoice 2 论文**:https://funaudiollm.github.io/pdf/CosyVoice_2.pdf
- **openai Python SDK**:https://github.com/openai/openai-python(MIT)
