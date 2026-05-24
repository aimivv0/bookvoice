# 0003 - MVP TTS 选 Edge-TTS,主声 zh-CN-YunyangNeural

- **Status**: Accepted
- **Date**: 2026-05-23
- **Deciders**: 用户 + Claude

## Context and Problem Statement

BookVoice 需要把生成的脚本合成中文音频。需要选 MVP 阶段的 TTS 引擎。约束:免费、中文质量好、内存友好、Voice 适合"解读"风格(不是讲故事不是新闻播报硬读)。

## Decision Drivers

- ✅ 完全免费
- ✅ 中文质量好,有"解读 / 讲书"风格的 voice
- ✅ 不占本地内存
- ✅ License 兼容(详见 ADR 0005)
- ✅ 支持情感 / 停顿标注(SSML 或类似)

## Considered Options

1. **Edge-TTS** — 调用 Microsoft Azure 神经语音,**免费**,中英文多 voice,有 SSML 支持
2. **CosyVoice2** — 阿里开源,Apache-2.0,情感控制更强,**需本地部署 + GPU**
3. **Fish-Speech** — 开源,本地部署
4. **OpenAI TTS** — 质量最好,**收费**
5. **ElevenLabs** — 多口音,**收费**

## Decision Outcome

**Chosen option**: **Edge-TTS,主声 `zh-CN-YunyangNeural`**

备选 voice:
- `zh-CN-XiaoxiaoNeural`(女声,newscast style 适合解读)
- `zh-CN-YunxiNeural`(男声,温暖)
- `zh-CN-YunjianNeural`(男声,运动解说,适合活泼的商业书)

### 理由

- **免费**: 调用 Microsoft Azure 神经 TTS 不需要 key,完全免费
- **中文质量**: Azure 神经语音是中文 TTS 第一梯队
- **`YunyangNeural` 最适合 BookVoice**: 新闻播报感,稳定有力,适合"老师讲书"基调
- **内存零负担**: 云端合成,本地零 ML 模型
- **SSML 支持**: 可以控制情感、停顿、语速

### 关于 License

Edge-TTS Python 客户端是 GPL-3.0,但**只是调用 Microsoft Azure 公共服务的瘦客户端**,不构成 GPL 传染。详见 ADR 0005。

### 正面后果

- ✅ MVP 阶段零成本零部署
- ✅ 中文质量保证
- ✅ 多 voice 可切换,匹配不同 SKILL

### 负面后果 / 取舍

- ❌ 依赖 Microsoft Azure 服务(可能某天政策变化导致免费 tier 取消)— 接受,届时切换到 CosyVoice2
- ❌ 情感控制不如 CosyVoice2 — 接受,MVP 不追求极致情感
- ❌ 需要联网 — 接受

## 升级路径(Phase 2 或 3)

如果 MVP 跑通后用户对 Edge-TTS 不满意:

1. **CosyVoice2-0.5B**(Apache-2.0): 本地部署,2025 年 vLLM 加速版本,质量更好,情感更强
2. **OpenAI TTS**(opt-in 付费): 用户愿意花钱时
3. **Fish-Speech**(本地): 可定制声音

升级时通过 `core/tts_engine.py` 的抽象层切换,业务代码不动。

## Pros and Cons of the Options

### Edge-TTS
- ✅ 免费、零部署、中文好
- ⚠️ License 有 GPL 客户端(已通过 ADR 0005 澄清不传染)

### CosyVoice2
- ✅ 开源 Apache-2.0,情感最强
- ❌ 本地部署 + GPU 友好(用户机器吃力)

### Fish-Speech
- ✅ 开源
- ❌ 中文不如 CosyVoice 强

### OpenAI TTS / ElevenLabs
- ✅ 质量最高
- ❌ 收费,违反用户硬约束

## Links

- Edge-TTS: https://github.com/rany2/edge-tts
- Azure 中文 TTS Voice 列表: https://learn.microsoft.com/azure/cognitive-services/speech-service/language-support
- ADR 0005(license 澄清)
- CosyVoice: https://github.com/FunAudioLLM/CosyVoice
