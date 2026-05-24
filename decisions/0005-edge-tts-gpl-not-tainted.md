# 0005 - Edge-TTS 客户端 GPL-3 不构成传染(license 例外说明)

- **Status**: Accepted
- **Date**: 2026-05-23
- **Deciders**: 用户 + Claude

## Context and Problem Statement

ADR 0004 明确**禁用 GPL 依赖**。但 ADR 0003 选了 Edge-TTS 作为 MVP TTS,而 [edge-tts](https://github.com/rany2/edge-tts) Python 客户端的 license 是 GPL-3.0。表面看冲突。

本 ADR 澄清:为什么 Edge-TTS 不构成 GPL 传染,本项目可以合规使用。

## Decision Drivers

- ✅ 必须法律上站得住脚(用户商业化考虑)
- ✅ 不能误判,否则未来打官司有风险
- ✅ 决策可追溯,审查者(包括未来的我们自己)能复核

## 法律分析

### 关键事实

1. **edge-tts 是一个客户端库**,它的全部功能是:
   - 向 Microsoft Azure 的公共 TTS 端点(`speech.platform.bing.com`)发 WebSocket 请求
   - 接收 Azure 返回的音频流
   - 提供 Python API 让用户调用
2. **Microsoft Azure 服务本身不是 GPL**,是 Microsoft 私有服务
3. **音频内容**(用户合成出的 mp3)是 Azure 生成的,不是 edge-tts 库本身生成

### GPL 传染的法律条件

GPL-3.0 传染发生在:
- 你**修改** GPL 代码
- 或 **静态/动态链接** GPL 代码到你的产品中**分发**

GPL 传染**不**发生在:
- 你**通过网络/IPC 调用**一个 GPL 程序作为外部进程
- 你的输出(产生的音频)不包含 GPL 代码

### Edge-TTS 的具体情况

BookVoice 使用 edge-tts 的方式有两种可能:

#### 方案 A: 通过 `subprocess` 调用 `edge-tts` 命令行(推荐)

```python
subprocess.run(["edge-tts", "--voice", "zh-CN-YunyangNeural", "--text", "..."])
```

- ✅ **完全不传染**: 这就是"调用 GPL 程序",FSF 官方明确说过这种用法不传染
- ✅ edge-tts 作为独立可执行文件,通过命令行调用
- ✅ BookVoice 代码与 edge-tts 代码完全分离

#### 方案 B: `import edge_tts` 作为 Python 库

```python
import edge_tts
communicate = edge_tts.Communicate(text, voice)
```

- ⚠️ **理论上可能传染**: import 等同动态链接
- ⚠️ FSF 立场认为 Python import 不一定构成"linking"(因为是脚本解释),但保守起见避免

### 我们的选择

**采用方案 A: subprocess 调用**。

实施细节:
- `core/tts_engine.py` 通过 `subprocess.run` 调用 `edge-tts` CLI
- **不 `import edge_tts`**
- BookVoice 的 `requirements.txt` 把 edge-tts 标记为**系统依赖**(类似 ffmpeg),用户 `pip install edge-tts` 但 BookVoice 代码不 import
- README 明确说明 edge-tts 是外部工具

### 进一步保险

如果未来法律审查认为方案 A 仍有风险,fallback:

1. 切换到 [Azure TTS REST API 直接调用](https://learn.microsoft.com/azure/cognitive-services/speech-service)— 不通过 edge-tts,直接 HTTP POST 到 Azure(需要 Azure 订阅)
2. 切换到 CosyVoice2(Apache-2.0)— 本地部署,license 完全干净
3. 切换到 OpenAI TTS(收费但 SDK 是 MIT)

## Decision Outcome

**Accepted**: Edge-TTS 通过 subprocess 调用方式使用,**不构成 GPL 传染**,符合 ADR 0004 的 license 政策。

### 强制实施纪律

- ❌ **禁止**在业务代码里 `import edge_tts`
- ✅ **只通过** `subprocess.run(["edge-tts", ...])` 调用
- ✅ `requirements.txt` 中 edge-tts **作为可选 / 外部依赖标注**
- ✅ README 与 `techContext.md` 中明确"edge-tts 是外部工具,不是项目代码"

### 风险与缓解

- ⚠️ 法律解释存在灰度空间(FSF 与一些法律学者对 IPC 调用与 fork-exec 的定义有争论)
- ✅ 缓解: 采用最保守路径(subprocess),并预留 fallback 方案

## Pros and Cons of the Options

### subprocess 调用(选择)
- ✅ 法律最干净
- ⚠️ 性能略损(进程启动开销)

### import edge_tts
- ✅ 性能好
- ❌ 法律灰度

### 直接调 Azure REST API(fallback)
- ✅ 完全绕开 edge-tts
- ❌ 需要 Azure 订阅(失去免费优势)

## Links

- FSF GPL FAQ - "Aggregation": https://www.gnu.org/licenses/gpl-faq.html#MereAggregation
- FSF "Communicating at arms length": https://www.gnu.org/licenses/gpl-faq.html#GPLPlugins
- edge-tts: https://github.com/rany2/edge-tts
- ADR 0003(TTS 选型)
- ADR 0004(license 政策)
