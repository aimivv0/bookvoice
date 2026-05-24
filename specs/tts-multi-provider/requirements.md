# tts-multi-provider — Requirements

**Status**: Approved
**Owner**: 主对话(orchestrator)
**Priority**: P2(MVP 后首个 Phase 2 feature)
**Created**: 2026-05-24

---

## 用户故事

作为 BookVoice 用户,我希望**默认听到自然度更高的中文 TTS**(SiliconFlow CosyVoice 2),同时**无 API key 时仍能用 Edge-TTS 跑通**,以便我**升级体验的同时不失去零配置可用性**。

作为未来想接更多 TTS provider(豆包 Seed-TTS / Qwen3-TTS / 等)的开发者,我希望**TTS 调用走统一抽象层**,以便**加新 provider 不改业务代码**(与 `core/llm.py` 的多 provider 设计同构)。

## 验收标准(EARS 语法)

### A 类:默认 provider 与零配置(Q1-B)

1. WHEN 用户运行 CLI 且**未设** `--tts-provider` 也**未设** `BOOKVOICE_TTS_PROVIDER` 环境变量,THE SYSTEM SHALL **默认使用 `cosyvoice` provider**。
2. WHEN 用户**未设** `SILICONFLOW_API_KEY` 环境变量且 provider 解析为 `cosyvoice`,THE SYSTEM SHALL **自动 fallback 到 `edge` provider** 并在 stderr 打印 warning(中文,告知用户当前是 fallback 模式与如何配置 key 升级)。
3. WHEN 用户**显式**指定 `--tts-provider cosyvoice` 但**未设** `SILICONFLOW_API_KEY`,THE SYSTEM SHALL **报错退出**(显式指定时不静默 fallback,因为用户明确要 cosyvoice)。
4. WHEN 用户指定 `--tts-provider edge` 或环境变量 `BOOKVOICE_TTS_PROVIDER=edge`,THE SYSTEM SHALL **强制使用 Edge-TTS**(不需要任何 key,永久免费路径)。

### B 类:provider 选择与配置

5. WHEN 用户设置 `BOOKVOICE_TTS_PROVIDER` 环境变量,THE SYSTEM SHALL 用此值作为 provider 默认值,但**`--tts-provider` CLI flag 优先级更高**(优先级:CLI > env > 内置默认 `cosyvoice`)。
6. WHEN provider 名称不在 `{cosyvoice, edge}` 集合内,THE SYSTEM SHALL **报错退出**并列出支持的 provider 名。
7. WHEN 系统启动并需要调 CosyVoice,THE SYSTEM SHALL 从环境变量读 `SILICONFLOW_API_KEY` 与可选 `SILICONFLOW_BASE_URL`(默认 `https://api.siliconflow.com/v1`)。

### C 类:voice 参数(Q2-C)

8. WHEN 用户**未指定** `--voice`,THE SYSTEM SHALL 用当前 provider 的**默认 voice**:
   - `cosyvoice` → `FunAudioLLM/CosyVoice2-0.5B:alex`(待 design 阶段确认实际可用的中文音色名)
   - `edge` → `zh-CN-YunyangNeural`(P1 已定)
9. WHEN 用户指定 `--voice <id>`,THE SYSTEM SHALL 把该 ID **原样传给当前 provider**,**不做跨 provider 翻译**。
10. WHEN voice ID 在当前 provider 不识别,THE SYSTEM SHALL 让底层 SDK 报错,业务层包装为 `TTSError` 并友好提示(包含 provider 名 + 该 voice ID 字符串)。

### D 类:失败重试(Q3-C)

11. WHEN CosyVoice 合成**单段**时遇到瞬时错误(超时 / 5xx / RateLimitError 等),THE SYSTEM SHALL **指数退避重试 3 次**(1s → 4s → 16s,与 LLM 重试策略一致)。
12. WHEN 单段重试 3 次仍失败,THE SYSTEM SHALL 抛 `TTSError`(包含段号 + provider 名 + 底层 SDK 错误信息),**不跨 provider 自动 fallback**。
13. WHEN 非瞬时错误(配置错 / 认证失败 / 余额耗尽 / 不可重试错误),THE SYSTEM SHALL **立即报错**,不重试。

### E 类:抽象层契约(AGENTS.md 5.3)

14. WHEN 业务代码(`cli.py` / `dryrun.py` / 其他)需要 TTS 合成,THE SYSTEM SHALL **只通过 `core/tts_engine.synthesize()` 入口调用**,**不允许**任何业务代码直接 `import edge_tts` 或 `import openai`(给 TTS 用)。
15. WHEN 新增第三个 provider(例如未来的豆包),THE SYSTEM SHALL **只改 `core/tts_engine.py` 与新建 provider 实现文件**,业务代码与测试 fixture 零改动(回归测试通过)。

### F 类:CLI 接口

16. WHEN 用户运行 `python cli.py --help`,THE SYSTEM SHALL 列出 `--tts-provider [cosyvoice|edge]` 选项与默认值说明。
17. WHEN 用户跑完整 pipeline(非 --no-tts),THE SYSTEM SHALL 在 console 输出当前使用的 provider 名(类似 `[5/5] TTS (provider=cosyvoice, voice=...) ...`)。

### G 类:配置与环境

18. WHEN 用户复制 `.env.example` 到 `.env`,THE SYSTEM SHALL 在 example 中包含 `SILICONFLOW_API_KEY` / `SILICONFLOW_BASE_URL`(可选)/ `BOOKVOICE_TTS_PROVIDER`(可选)三个新变量及注释。
19. WHEN 用户读 `config.yaml`,THE SYSTEM SHALL 在 `tts.provider` 字段允许值列表中包含 `cosyvoice` 与 `edge`。

## 边界(不做什么)

- ❌ **不做本地开源 TTS 模型**(CosyVoice 2 本地推理 / Fish-Speech / Qwen3-TTS 本地)— 违反 < 4GB 峰值内存约束,GPU 依赖也不符合"零配置可跑"
- ❌ **不做 emotion → SSML / speech_style 映射**(CosyVoice 2 据说支持情感,但本 feature 不映射 `ScriptSection.emotion`,留 P3)
- ❌ **不做 voice 跨 provider 翻译表**(--voice male1 → 各 provider 的内部 ID),走 Q2-C 简单路线
- ❌ **不做 `--list-voices` 子命令**(P3 候选,本 feature 不加)
- ❌ **不做 Web UI 的 provider 切换**(Gradio UI 整体留 Phase 2 后续 feature)
- ❌ **不做跨 provider 自动 fallback**(CosyVoice 失败不切 Edge,避免计费意外与隐藏问题)
- ❌ **不做豆包 / Qwen3-TTS 接入**(本 feature 只验证抽象层 + 接 CosyVoice,豆包/Qwen3 留 P2 后续 feature,届时**应该零业务代码改动**)
- ❌ **不改 Layer 1-4**(本 feature 严格只动 Layer 5,符合 AGENTS.md 5.1)

## 依赖

- **SiliconFlow API 账号**:用户需要去 siliconflow.com 注册,拿 `SILICONFLOW_API_KEY`(新人送 14 元免费额度,够跑 ~80 本 15min 书)
- **openai Python SDK**:已装(>=1.50,P1 custom provider 用过),CosyVoice 走 OpenAI 兼容协议复用
- **edge-tts**:已装(P1 已用)
- **pydub + ffmpeg**:已装(P1 已用,拼接音频)
- **tenacity**:已装(P1 已用,重试)
- **core/llm.py 的多 provider 抽象**:作为参考结构,本 feature 与之同构

## 开放问题

- ✅ **CosyVoice 2 中文音色名** → **已解决**(见 design.md 决策 7):SiliconFlow 文档明确 8 个预置音色(alex/anna/bella/benjamin/charles/claire/david/diana)**全部支持中文合成**,只是名字英文。默认选 `FunAudioLLM/CosyVoice2-0.5B:alex`(沉稳男声,与 P1 `zh-CN-YunyangNeural` 调性接近,用户迁移最小惊讶)
- ✅ **CosyVoice 2 单次调用字符上限** → **已解决**(见 design.md 第 8 节风险评估):SiliconFlow `/audio/speech` 端点 `input` 字段允许 **1-128,000 字符**,远超 ScriptSection 单段(100-300 字),**无需二次分块**
- ✅ **`response_format` 选 mp3 还是 wav** → **已解决**(见 design.md 决策 6):**选 mp3**。与 P1 Edge-TTS 链路完全一致(`AudioSegment.from_mp3` / `export(format="mp3")`),零改造;wav 文件体积大 8-10 倍且需二次编码 — 取舍后选 mp3。`TTSProviderConfig.response_format` 字段留好,future 可单点切换

## 关联资料

- **用户反馈**(activeContext.md):"Edge-TTS 声音不自然"
- **CosyVoice 2 性能数据**(2026-05-24 调研):
  - MOS 5.53(对比 v1.0 的 5.4)
  - 流式延迟 150ms
  - 字符错误率显著低于 Edge-TTS
- **SiliconFlow 定价**:CosyVoice2-0.5B $7.15/M UTF-8 bytes,折人民币 ≈ ¥50/百万中文字符,新人送 14 元 ≈ 28 万中文字符
- **同构参考**:`core/llm.py` 的 `PROVIDERS` 表 + `_build_anthropic_call` / `_build_openai_call` 分派模式
- **现有代码**:`core/tts_engine.py`(~110 行,仅 Edge-TTS)/ `tests/test_tts_engine.py`(8 个测试)
- **决策对比表**(本对话):见上文 TTS provider 对比(永久免费 / 小额免费 / 本地开源 三类)
