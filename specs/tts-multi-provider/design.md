# tts-multi-provider — Design

**Status**: Approved
**Based on**: requirements.md @ 2026-05-24(Approved)
**Created**: 2026-05-24
**Author**: Architect

---

## 1. 高层架构

把当前 Edge-TTS 单一实现重构为「顶层抽象层 + 多 provider 实现」,与 `core/llm.py` 的 protocol 分派模式同构(参考 ADR 0006)。

```
              ┌─────────────────────────────────────────────────┐
              │           core/tts_engine.synthesize()          │
              │              (Layer 5 单一入口)                │
              └─────────────────────────────────────────────────┘
                                    │
                ┌───────────────────┴───────────────────┐
                │  resolve provider (CLI > env > 默认)   │
                │  resolve voice (--voice > provider 默认) │
                │  resolve API key + base_url            │
                │  CosyVoice 无 key 时静默 fallback Edge │
                └───────────────────┬───────────────────┘
                                    │
                          dispatch by provider name
                                    │
              ┌─────────────────────┴─────────────────────┐
              │                                           │
              ▼                                           ▼
   ┌──────────────────────┐                  ┌──────────────────────┐
   │  EdgeProvider        │                  │  CosyVoiceProvider   │
   │  (tts_providers/     │                  │  (tts_providers/     │
   │   edge.py)           │                  │   cosyvoice.py)      │
   │  - edge_tts SDK      │                  │  - openai SDK 复用    │
   │  - 默认 YunyangNeural│                  │  - 默认 alex         │
   └──────────┬───────────┘                  └──────────┬───────────┘
              │                                           │
              │   synthesize_section(text, voice) → bytes (MP3)
              │                                           │
              └─────────────────────┬─────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────┐
                  │  顶层 synthesize() 循环 sections    │
                  │  → 落 tmp 文件                     │
                  │  → pydub.AudioSegment.from_mp3     │
                  │  → 加 pause_before/after 静音       │
                  │  → 串联 → 写 output_path.mp3       │
                  └─────────────────────────────────────┘
```

### 关键不变量

- ✅ **AGENTS.md 5.1**: Layer 5 内部重构,Parser/Analyzer/Router/ScriptGen 零改动
- ✅ **AGENTS.md 5.3**: 业务代码(`cli.py` / `dryrun.py` / 其他)只 import `core.tts_engine`,**不允许**直接 import `edge_tts` 或 `openai`(给 TTS 用)
- ✅ 现有调用方签名兼容:`synthesize(script, output_path, *, voice=...)` 仍可用,新增 `provider=` 关键字参数

---

## 2. 模块拆分

| 模块 | 职责 | 输入 | 输出 |
|---|---|---|---|
| `core/tts_engine.py` | 顶层抽象 + provider 路由 + 配置解析 + 拼接 | `Script`, `output_path`, `provider?`, `voice?` | `Path`(写好的 MP3) |
| `core/tts_providers/__init__.py` | provider registry + 类型(`PROVIDERS` dict + `Protocol`) | — | — |
| `core/tts_providers/base.py` | 抽象基类 / Protocol 定义 + 共享异常体系 + retry 装饰器工厂 | — | — |
| `core/tts_providers/edge.py` | Edge-TTS 实现(原 `_synthesize_section` 移过来) | `text, voice, tmp_path` | 写好的 MP3 文件 |
| `core/tts_providers/cosyvoice.py` | SiliconFlow CosyVoice 实现(openai SDK 复用) | `text, voice, tmp_path` | 写好的 MP3 文件 |

### 新增数据类(类比 `LLM` 的 `ProviderConfig`)

```python
# core/tts_providers/__init__.py
from dataclasses import dataclass
from typing import Literal

TTSProtocol = Literal["edge", "openai_compat"]

@dataclass(frozen=True)
class TTSProviderConfig:
    name: str                      # "edge" | "cosyvoice"
    protocol: TTSProtocol          # "edge" → edge_tts SDK; "openai_compat" → openai SDK
    base_url: str | None           # cosyvoice → "https://api.siliconflow.com/v1"; edge → None
    api_key_env: str | None        # cosyvoice → "SILICONFLOW_API_KEY"; edge → None
    base_url_env: str | None       # cosyvoice → "SILICONFLOW_BASE_URL"(可选 override)
    default_voice: str             # edge → "zh-CN-YunyangNeural"; cosyvoice → "FunAudioLLM/CosyVoice2-0.5B:alex"
    default_model: str | None      # cosyvoice → "FunAudioLLM/CosyVoice2-0.5B"; edge → None
    response_format: str           # cosyvoice → "mp3"; edge → "mp3"(原生)
    needs_api_key: bool            # edge → False; cosyvoice → True

PROVIDERS: dict[str, TTSProviderConfig] = {
    "edge": TTSProviderConfig(
        name="edge",
        protocol="edge",
        base_url=None,
        api_key_env=None,
        base_url_env=None,
        default_voice="zh-CN-YunyangNeural",
        default_model=None,
        response_format="mp3",
        needs_api_key=False,
    ),
    "cosyvoice": TTSProviderConfig(
        name="cosyvoice",
        protocol="openai_compat",
        base_url="https://api.siliconflow.com/v1",
        api_key_env="SILICONFLOW_API_KEY",
        base_url_env="SILICONFLOW_BASE_URL",
        default_voice="FunAudioLLM/CosyVoice2-0.5B:alex",
        default_model="FunAudioLLM/CosyVoice2-0.5B",
        response_format="mp3",
        needs_api_key=True,
    ),
}

DEFAULT_PROVIDER = "cosyvoice"  # Q1-B 决议:默认 cosyvoice,无 key 时自动 fallback
```

---

## 3. 关键接口

### 3.1 顶层入口(`core/tts_engine.py`)

```python
def synthesize(
    script: Script,
    output_path: Path,
    *,
    provider: str | None = None,         # 新增:None → resolve from env / 默认
    voice: str | None = None,            # 新增:None → 用 provider 默认 voice
    api_key: str | None = None,          # 新增:显式 key(测试 / 程序化场景)
    base_url: str | None = None,         # 新增:显式 base_url
    max_retries: int = 3,                # 新增:与 LLM 一致
    timeout_sec: float = 120.0,          # 新增:TTS 长段可能 30-60s
) -> Path:
    """把 Script 合成为单个 MP3 文件。

    Provider 优先级:
        provider 参数 > BOOKVOICE_TTS_PROVIDER env > DEFAULT_PROVIDER ("cosyvoice")

    Voice 优先级:
        voice 参数 > PROVIDERS[provider].default_voice

    若 provider 被 "解析" 为 cosyvoice 但 SILICONFLOW_API_KEY 缺失:
        - **隐式默认场景**(用户未设 provider 参数也未设 env): fallback 到 edge,stderr 打 warning
        - **显式指定场景**(provider 参数 = "cosyvoice" 或 env = "cosyvoice"): 抛 TTSConfigError

    Raises:
        TTSConfigError: 配置错(未知 provider / 显式指定 cosyvoice 但缺 key)
        TTSError: 空 sections / 单段重试 3 次仍失败
        FFmpegNotFoundError: pydub 找不到 ffmpeg
    """
```

**保持向后兼容**:`synthesize(script, output_path, voice="zh-CN-XiaoxiaoNeural")` 现有调用方式继续工作 — 不传 provider → resolve → cosyvoice 无 key → fallback 到 edge → voice 是 edge voice ID → 正常工作。

> ⚠️ **兼容性边界**:如果用户原本不传 voice,但 voice 默认值从 `zh-CN-YunyangNeural` 变成「provider 决定」,在 cosyvoice fallback 路径里仍是 `zh-CN-YunyangNeural`,与 P1 行为一致。**如果用户**明确传 `voice=` 且想配 cosyvoice voice 名,可能会在 fallback 后传给 edge_tts 报错 — 这种边界需要测试覆盖。

### 3.2 Provider 实现契约(`core/tts_providers/base.py`)

```python
from typing import Protocol, runtime_checkable
from pathlib import Path

@runtime_checkable
class TTSProvider(Protocol):
    """单个 provider 的实现契约。Provider 不感知 pydub / pause / 拼接。"""

    name: str  # "edge" | "cosyvoice"

    def synthesize_section(
        self,
        text: str,
        voice: str,
        output_file: Path,
    ) -> None:
        """合成单段文本到指定 MP3 文件路径。

        Args:
            text: 段落文本(已剥离前后空格)
            voice: voice ID(原样传给底层 SDK,不翻译)
            output_file: 落盘的 MP3 路径(provider 自行决定写入方式)

        Raises:
            TTSError: 永久失败(认证错 / 不可重试错)
            其他 SDK 异常: 由外层 retry 装饰器决定是否重试
        """
        ...


class TTSError(Exception):
    """TTS 合成相关错误的基类(原 tts_engine.py 已有,移到 base.py 共享)。"""


class TTSConfigError(TTSError):
    """配置错误(未知 provider / 缺 api key / 显式 provider 但配置不全)。"""


class FFmpegNotFoundError(TTSError):
    """pydub 找不到 ffmpeg(原 tts_engine.py 已有,迁过来)。"""


def get_retryable_exceptions(protocol: str) -> tuple[type[BaseException], ...]:
    """与 core/llm.py::_retryable_exceptions 同构。"""
    if protocol == "openai_compat":
        try:
            from openai import (
                APIConnectionError,
                APITimeoutError,
                InternalServerError,
                RateLimitError,
            )
            return (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
        except ImportError:
            return ()
    # edge_tts 没有正式的 exception hierarchy;按经验把 asyncio.TimeoutError / OSError 当瞬时
    return (TimeoutError, OSError)
```

### 3.3 Edge 实现(`core/tts_providers/edge.py`)

```python
import asyncio
from pathlib import Path

from core.tts_providers.base import TTSProvider

class EdgeProvider:
    """Edge-TTS 实现 — 原 tts_engine._synthesize_section / _edge_tts_save 迁过来,逻辑不变。"""

    name = "edge"

    def synthesize_section(self, text: str, voice: str, output_file: Path) -> None:
        asyncio.run(self._save(text, voice, output_file))

    async def _save(self, text: str, voice: str, output_file: Path) -> None:
        import edge_tts
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(output_file))
```

### 3.4 CosyVoice 实现(`core/tts_providers/cosyvoice.py`)

```python
from pathlib import Path
import httpx
from core.tts_providers.base import TTSProvider

class CosyVoiceProvider:
    """SiliconFlow CosyVoice 2 实现 — 走 openai SDK 的 audio.speech 接口。"""

    name = "cosyvoice"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_sec: float,
    ) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_sec,
            max_retries=0,  # 重试在外层装饰器统一管理
            http_client=httpx.Client(trust_env=False, timeout=timeout_sec),
        )
        self._model = model

    def synthesize_section(self, text: str, voice: str, output_file: Path) -> None:
        # 用 with_streaming_response 流式写盘,避免大段时一次性 load 到内存
        with self._client.audio.speech.with_streaming_response.create(
            model=self._model,
            voice=voice,
            input=text,
            response_format="mp3",
        ) as response:
            response.stream_to_file(str(output_file))
```

> **复用 openai SDK 的理由**: SiliconFlow 官方文档明确给出 OpenAI 兼容协议的代码示例,SDK 已在 ADR 0006 装好(`openai>=1.50`)。`httpx.Client(trust_env=False)` 跳过 Windows 注册表代理(P1 已踩过的坑)。

### 3.5 配置解析(`core/tts_engine.py` 内部)

```python
def _resolve_provider(explicit: str | None) -> tuple[str, bool]:
    """返回 (provider_name, was_explicit)。was_explicit 决定无 key 时报错还是 fallback。"""
    if explicit:
        return explicit, True
    env_provider = os.getenv("BOOKVOICE_TTS_PROVIDER")
    if env_provider:
        return env_provider, True   # env 也算"显式" — 与 Q1-B 一致
    return DEFAULT_PROVIDER, False  # 内置默认 — 允许静默 fallback


def _resolve_voice(provider_cfg: TTSProviderConfig, explicit: str | None) -> str:
    return explicit if explicit else provider_cfg.default_voice


def _resolve_api_key(cfg: TTSProviderConfig, explicit: str | None) -> str | None:
    if explicit:
        return explicit
    if cfg.api_key_env:
        return os.getenv(cfg.api_key_env)
    return None  # edge 不需要 key


def _resolve_base_url(cfg: TTSProviderConfig, explicit: str | None) -> str | None:
    if explicit is not None:
        return explicit
    if cfg.base_url_env:
        env_url = os.getenv(cfg.base_url_env)
        if env_url:
            return env_url
    return cfg.base_url


def _build_provider(name: str, *, api_key, base_url, timeout_sec) -> TTSProvider:
    """工厂:按 provider 名构造对应 Provider 实例。"""
    cfg = PROVIDERS[name]
    if cfg.protocol == "edge":
        return EdgeProvider()
    # openai_compat
    return CosyVoiceProvider(
        api_key=api_key,
        base_url=base_url,
        model=cfg.default_model,
        timeout_sec=timeout_sec,
    )
```

---

## 4. 数据流

### 4.1 主流程(单次 synthesize 调用)

```
1. cli.py 调 synthesize(script, output, provider="cosyvoice", voice=None)
   或:dryrun.py 调 synthesize(script, output)  ← 走默认

2. tts_engine.synthesize():
   a. _resolve_provider("cosyvoice") → ("cosyvoice", was_explicit=True)
   b. _resolve_api_key(cfg, None) → os.getenv("SILICONFLOW_API_KEY")
      - 若 None 且 was_explicit=True → raise TTSConfigError("显式指定 cosyvoice 但缺 SILICONFLOW_API_KEY")
      - 若 None 且 was_explicit=False → 切到 edge,stderr 打 warning,继续
   c. _resolve_voice(cfg, None) → "FunAudioLLM/CosyVoice2-0.5B:alex"
   d. _build_provider("cosyvoice", api_key=..., base_url=..., timeout=120) → CosyVoiceProvider 实例

3. 进入 with TemporaryDirectory() 临时目录,for section in script.sections:
   a. tmp_file = tmp/section_NN.mp3
   b. retry_call(provider.synthesize_section)(text=section.text, voice=voice, output_file=tmp_file)
      - retry 装饰器:tenacity, stop_after_attempt(3), wait_exponential(1→4→16),
        retry_if_exception_type(get_retryable_exceptions(cfg.protocol))
      - 重试耗尽 / 非瞬时异常 → 包装为 TTSError(段号, provider名, 底层异常)
   c. segment = AudioSegment.from_mp3(tmp_file)
   d. 加 pause_before / pause_after 静音
   e. combined += segment

4. combined.export(output_path, format="mp3")
   → 若 FileNotFoundError → 包装为 FFmpegNotFoundError(P1 行为不变)

5. return output_path
```

### 4.2 Fallback 序列图(隐式默认 + 缺 key)

```
User: python cli.py -i book.txt -o out.mp3       # 不指定 --tts-provider,无 SILICONFLOW_API_KEY
  │
  ▼
cli.py 解析 args:
  tts_provider = None      # CLI 没传
  tts_voice = None         # CLI 没传
  │
  ▼
synthesize(script, "out.mp3", provider=None, voice=None)
  │
  ▼
_resolve_provider(None):
  - env BOOKVOICE_TTS_PROVIDER 没设
  - 用 DEFAULT_PROVIDER = "cosyvoice", was_explicit = False
  │
  ▼
_resolve_api_key(cosyvoice_cfg, None):
  - os.getenv("SILICONFLOW_API_KEY") = None
  │
  ▼
判定: was_explicit=False && api_key=None
  → sys.stderr.write("[警告] 默认 provider 'cosyvoice' 需要 SILICONFLOW_API_KEY,
                      已自动 fallback 到 'edge'。若要升级 TTS 质量,请...\n")
  → provider_name = "edge", cfg = PROVIDERS["edge"]
  │
  ▼
_resolve_voice(edge_cfg, None) → "zh-CN-YunyangNeural"
  │
  ▼
_build_provider("edge", ...) → EdgeProvider()
  │
  ▼
按 P1 路径合成
```

### 4.3 显式 cosyvoice + 缺 key(报错)

```
User: python cli.py --tts-provider cosyvoice ...
  │
  ▼
_resolve_provider("cosyvoice") → ("cosyvoice", True)
  │
  ▼
_resolve_api_key(cosyvoice_cfg, None) → None
  │
  ▼
was_explicit=True && api_key=None
  → raise TTSConfigError(
      "Provider 'cosyvoice' 需要 SILICONFLOW_API_KEY。"
      "请在 .env 设置或访问 https://siliconflow.cn 注册获取。"
    )
  │
  ▼
cli.py 的 _run_step 捕获,包装为 click.ClickException 退出码 1
```

---

## 5. 关键决策(本 design 内部)

### 决策 1:Provider 实现用 Protocol(duck typing)而不是抽象基类

- **做什么**:`core/tts_providers/base.py` 用 `typing.Protocol` 定义 `TTSProvider` 契约,具体类 `EdgeProvider` / `CosyVoiceProvider` **不继承**它
- **理由**:
  - 与 Python 风格一致(structural typing),`@runtime_checkable` 可在测试里 `isinstance(x, TTSProvider)` 验证
  - 不强制继承,future 加 provider 时不用考虑 MRO / 共享状态
  - `core/llm.py` 没用 ABC,本模块保持同构(都是单方法接口)
- **替代**:`abc.ABC` + `@abstractmethod` — 更"正式"但本场景只一个方法,过度

### 决策 2:CosyVoice 复用 openai SDK,而不是 httpx 裸写

- **做什么**:`CosyVoiceProvider` 用 `openai.OpenAI(...).audio.speech.with_streaming_response.create(...)`,不直接打 httpx 请求
- **理由**:
  - openai SDK 已在 ADR 0006 装好(MIT,~5MB)— 0 新依赖
  - SiliconFlow 官方代码示例就用 openai SDK,生态最稳
  - SDK 内置 retry/timeout/error 分类,与 LLM 路径一致
  - 流式 `with_streaming_response` 避免大段一次性 load 到内存(虽然 CosyVoice 单段 100-300 字也不大)
- **替代**:httpx 裸写 — 多 100 行错误处理代码,无收益

### 决策 3:Retry 装饰器在「顶层 synthesize 循环」内,不在 provider 内

- **做什么**:`tts_engine.synthesize()` 循环 sections 时,每段调用包一层 tenacity retry 装饰器
- **理由**:
  - Provider 类只负责"调底层 SDK + 落盘",单一职责
  - 重试策略(stop_after_attempt=3, wait=1→4→16)由顶层统一,future 加 provider 不重复实现
  - retry_if_exception_type 用 `get_retryable_exceptions(protocol)` 动态决定 — 与 `core/llm.py` 同构
  - 单段失败的错误包装(加段号 + provider 名)也在顶层,Provider 不感知 section.id
- **替代**:Provider 内部自带 retry — 重复代码,跨 provider 不一致

### 决策 4:Voice 默认值定义在 `TTSProviderConfig.default_voice`,不在 Provider 类常量

- **做什么**:每个 provider 的默认 voice 放 `PROVIDERS` 表的 `default_voice` 字段
- **理由**:
  - 配置数据集中在一处,测试 / 文档 / `--help` 可一次读取
  - Provider 类只负责"接 voice 参数调 SDK",不知道默认是什么
  - 与 LLM 的 `default_model` 字段对称
- **替代**:`EdgeProvider.DEFAULT_VOICE = ...` 类常量 — 配置分散,加 provider 时容易漏

### 决策 5:CLI 的 fallback 判定放在 `tts_engine.synthesize()` 内,**不在 CLI 层**

- **做什么**:`cli.py` 不做 provider 解析,只把 `--tts-provider` 透传(可能是 None)给 `synthesize()`;静默 fallback / 显式报错的判定全在 `synthesize` 内
- **理由**:
  - 单一职责:provider 解析 + fallback 是 TTS 抽象层的事,CLI 只是 thin wrapper
  - `dryrun.py` 走同一路径,fallback 行为一致
  - 用户从代码调 `synthesize()`(非 CLI 场景)也享受 fallback
  - was_explicit 判定:**CLI 没传 + env 没设 = 隐式默认**,其他 = 显式
- **替代**:CLI 解析后传 resolved provider 给 synthesize — `dryrun.py` 要重复一遍 fallback 逻辑

### 决策 6:Response_format 选 `mp3`,不选 `wav`

- **做什么**:CosyVoice 与 Edge 都用 mp3 输出
- **理由**:
  - 与 P1 链路完全一致(`AudioSegment.from_mp3` / `export(format="mp3")`)— 零改造
  - SiliconFlow CosyVoice 原生支持 mp3,无需 client 端 wav→mp3 重编码
  - wav 文件大约 8-10 倍(无压缩),临时目录占用高,网络传输也慢
  - **取舍**:wav 拼接质量略好(MP3 frame 边界可能有微弱 click 噪音),但需要最终再编码到 mp3,反而引入第二次有损压缩
- **未来扩展**:`TTSProviderConfig.response_format` 字段已留好,future 想换 wav 改一处即可
- **风险记录**:见第 8 节「MP3 拼接 click 噪音」

### 决策 7:CosyVoice 默认 voice 选 `FunAudioLLM/CosyVoice2-0.5B:alex`

- **做什么**:`PROVIDERS["cosyvoice"].default_voice = "FunAudioLLM/CosyVoice2-0.5B:alex"`
- **理由**:
  - SiliconFlow 8 个预置音色(alex/anna/bella/benjamin/charles/claire/david/diana)**全部支持中文合成**(名字英文,音色不分语言 — 模型本身多语言)
  - `alex` 官方定位「沉稳男声」,与 P1 Edge `zh-CN-YunyangNeural`(成熟男声)调性相近 — 用户迁移最小惊讶
  - SiliconFlow 调用格式:`model_prefix:voice_name`,即 `FunAudioLLM/CosyVoice2-0.5B:alex`
- **替代**:`charles`(磁性)/ `benjamin`(低沉)— 都是男声,可作为未来 voice library docs 列表
- **用户可覆盖**:`--voice FunAudioLLM/CosyVoice2-0.5B:claire`(温柔女声)等 — 见 EARS 9

### 决策 8:Warning 输出到 stderr,不污染 rich console / stdout

- **做什么**:fallback warning 用 `sys.stderr.write("[警告] ...")` 直接打到 stderr
- **理由**:
  - rich console 在非 TTY 场景(脚本管道 / CI)的渲染不可控,简单 stderr 更通用
  - 与 unix 习惯一致:正常输出 stdout,告警/错误 stderr
  - 用户 grep 输出时 warning 不污染主数据流
- **取舍**:在 CLI 模式下 warning 看起来不如 rich 美观,可接受

---

## 6. 技术栈

- **语言**: Python 3.12
- **新依赖**: 无(全部已装)
  - `openai>=1.50` — CosyVoice OpenAI 兼容调用 — MIT — ✅ 已装(ADR 0006)
  - `edge-tts` — Edge-TTS — GPL-3 客户端,仅外部调用 Azure(ADR 0005)— ✅ 已装
  - `pydub>=0.25` — MP3 拼接 — MIT — ✅ 已装
  - `tenacity>=8.2` — retry 装饰器 — Apache-2.0 — ✅ 已装
  - `httpx>=0.27` — 跳过 Windows 代理 — BSD — ✅ 已装(随 openai/anthropic SDK)
- **运行时依赖**:`ffmpeg`(系统,用户自装,已是 P1 要求)

License 复核 ✅ 全部满足 AGENTS.md 第 6 节(MIT / Apache / BSD / GPL-3 客户端例外)。

---

## 7. 测试策略

### 7.1 单元测试(全 mock,不依赖真实 API)

**`tests/test_tts_engine.py`(重构 P1 旧文件,从 8 个测试扩展到 ~25 个)**:

- **Provider 解析与 fallback**(7 个):
  1. 默认 provider = cosyvoice + 有 SILICONFLOW_API_KEY → 走 cosyvoice
  2. 默认 + 无 key → fallback edge + stderr warning
  3. 显式 `provider="cosyvoice"` + 无 key → raise TTSConfigError
  4. 显式 `provider="edge"` → 强制 edge,无视 SILICONFLOW_API_KEY
  5. env `BOOKVOICE_TTS_PROVIDER=edge` → edge
  6. CLI 参数优先级:provider 参数 > env > 默认
  7. 未知 provider 名 → TTSConfigError 列出支持的 provider

- **Voice 解析**(3 个):
  8. voice 不传 → 用 provider 默认 voice
  9. voice 显式传 → 原样传给 provider
  10. 不做跨 provider voice 翻译(传 zh-CN-... 给 cosyvoice 会让底层报错,业务层包装 TTSError)

- **Retry**(4 个):
  11. cosyvoice 瞬时错(RateLimitError)重试 3 次后成功
  12. cosyvoice 重试耗尽 → TTSError(段号 + provider 名)
  13. cosyvoice 非瞬时错(AuthenticationError)立即抛,不重试
  14. edge 瞬时错(asyncio.TimeoutError)重试

- **拼接行为(继承 P1)**(8 个):
  15-22. 单段 / 多段 / pause_before / pause_after / 父目录创建 / 空 sections / FFmpegNotFoundError / voice 透传

- **错误包装**(3 个):
  23. cosyvoice openai SDK 异常包装 TTSError 含 provider 名 + 段号
  24. edge edge_tts 异常包装 TTSError 含 provider 名 + 段号
  25. FFmpeg 缺失统一 FFmpegNotFoundError

**Mock 策略**:
- Edge:patch `edge_tts.Communicate.save`(P1 已有)
- CosyVoice:patch `openai.OpenAI`,返回 mock client,`with_streaming_response.create.return_value` 是 context manager,其 `stream_to_file` 写一个最小 mp3 fixture(或 patch `_synthesize_section` 直接复制 fixture)
- pydub:沿用 P1 的 ffmpeg-required skip 标记

**`tests/test_cli.py` 新增**(~3 个):
- 26. `--tts-provider edge` 透传到 synthesize
- 27. `--tts-provider cosyvoice` 透传
- 28. `--help` 包含 `--tts-provider [cosyvoice|edge]` 选项

### 7.2 集成测试(可选,需真实 key)

**`tests/integration/test_tts_cosyvoice_live.py`(标 `@pytest.mark.live`,默认 skip)**:
- 用 `SILICONFLOW_API_KEY` 真实跑 1 段 50 字中文,验证 MP3 落盘且 pydub 可加载
- CI 不跑(无 key),开发者本地手动 `pytest -m live`

### 7.3 端到端(手动)

- `python cli.py -i tests/fixtures/demo_book.txt -o out_edge.mp3 --tts-provider edge --duration 15`
- `python cli.py -i tests/fixtures/demo_book.txt -o out_cosyvoice.mp3 --tts-provider cosyvoice --duration 15`
- 听一耳朵对比

---

## 8. 已知风险

### ⚠️ 风险 1:SiliconFlow 中文 voice ID 实际效果未真跑通

- **现象**:文档说 8 个预置音色都支持中文合成,但 voice ID 是英文名(`alex` / `claire`)— 真实中文段落听感如何尚未验证
- **缓解**:
  - P2 task 第一步就跑通真实集成测试(1 段中文 → MP3 → 听一耳朵)
  - 若 `alex` 中文效果差,临时切 `charles`(磁性男声)或 `claire`(温柔女声)— 改 `PROVIDERS["cosyvoice"].default_voice` 一行
  - 8 个 voice 都不满意 → 留 P3 评估其他 provider(豆包 / Qwen3-TTS)

### ⚠️ 风险 2:MP3 拼接产生轻微 click 噪音(MP3 帧边界对齐问题)

- **现象**:每段独立 MP3 编码,在帧边界(每 1152 样本 / ~26ms)拼接处可能有 click / pop 噪音。Edge-TTS 时代 P1 用户没明显反馈,但 CosyVoice 不同编码器可能更敏感
- **缓解**:
  - 短期(本 feature):pydub 拼接前后,在每段 pause 区域(`pause_before_ms` / `pause_after_ms` 默认 800ms 静音)天然 mask 帧边界
  - 中期:若用户反馈,改用 `crossfade` 重叠 50ms 平滑过渡(`combined.append(segment, crossfade=50)`)
  - 长期:全程切到 wav,最后一次性 mp3 编码(本 feature 不做,见决策 6)

### ⚠️ 风险 3:单段失败重试 3 次后整个任务 sunken cost 高

- **现象**:30 分钟书 ≈ 20-30 段,假设第 25 段网络异常重试耗尽,前 24 段成功合成被丢弃,用户从零重跑代价高
- **缓解**:
  - 本 feature:**不做 checkpoint**(YAGNI),用户重跑成本可接受(SiliconFlow 14 元免费额度跑 ~80 本)
  - 失败时,在 stderr 给「已成功 N/M 段,可手动从 N+1 重试」提示 — 但 P2 不实现,留 P3
  - 替代:tts_engine 增加 `--resume` 接 cache_dir 已生成的段 — 留 future feature
  - **不在本 design 范围,显式说明**

### ⚠️ 风险 4:CosyVoice voice ID 命名变更可能(SiliconFlow 政策)

- **现象**:`FunAudioLLM/CosyVoice2-0.5B:alex` 这种 `model:voice` 拼接格式由 SiliconFlow 维护,他们换格式 / 改 prefix 我们就 break
- **缓解**:
  - voice ID 完全交给 `PROVIDERS["cosyvoice"].default_voice` 字段,一处修改
  - 用户可显式 `--voice` 覆盖,绕开默认
  - 集成测试 catch 这类破坏(若真跑通则文档 ID 仍有效)

### ⚠️ 风险 5:Windows 代理坑(P1 已踩过)

- **现象**:Windows 注册表代理设置会让 openai SDK 走本地代理工具,导致 SSL 握手失败
- **缓解**:`CosyVoiceProvider.__init__` 注入 `httpx.Client(trust_env=False)`(与 `core/llm.py` 一致)— 已在设计内

### ⚠️ 风险 6:`with_streaming_response` 在 SiliconFlow 中转端的兼容性

- **现象**:openai SDK 的 streaming response API 是为 OpenAI 官方设计,SiliconFlow 实现是否完全兼容未验证
- **缓解**:
  - 集成测试覆盖 — 不通就切非 streaming `client.audio.speech.create(...)`
  - SDK 文档说 `with_streaming_response` 接受 OpenAI 兼容服务,大概率没问题
  - 后备方案:用 `response.read()` 把整个 body load 内存再写盘(50 字段一般 < 1MB)

---

## 9. 不在本 design 范围

明确**不做**(scope creep 防火墙):

- ❌ **emotion → SSML / speech_style 映射**(CosyVoice 2 据说支持 `<|endofprompt|>` 控制情感,本 feature 不映射 `ScriptSection.emotion`,留 P3)
- ❌ **voice 跨 provider 翻译表**(--voice male1 → 各 provider 的内部 ID,本 feature 走原样透传)
- ❌ **`--list-voices` 子命令**(列出当前 provider 支持的 voices,P3 候选)
- ❌ **跨 provider 自动 fallback**(CosyVoice 失败不自动切 Edge,避免计费意外)
- ❌ **豆包 Seed-TTS / Qwen3-TTS / Fish-Speech 接入**(本 feature 验证抽象层 + 接 CosyVoice,后续 provider 应零业务代码改动)
- ❌ **checkpoint / 断点续传**(风险 3 的根治,留 P3)
- ❌ **本地开源 TTS 模型**(违反内存约束)
- ❌ **改 Layer 1-4**(严格只动 Layer 5)
- ❌ **Gradio UI 的 provider 切换 dropdown**(UI 整体留后续 feature)

## 10. 关联资料

- requirements.md:`specs/tts-multi-provider/requirements.md`
- ADR 0006:`decisions/0006-custom-llm-provider.md`(同构 LLM 抽象层范本)
- ADR 0007:`decisions/0007-tts-multi-provider.md`(本 design 的关键决策记录)
- 当前实现:`core/tts_engine.py`(~110 行,本 feature 重构对象)
- 同构参考:`core/llm.py`(190+ 行,本 feature 的 mirror)
- SiliconFlow 官方 TTS 文档:https://docs.siliconflow.cn/cn/api-reference/audio/create-speech
- SiliconFlow CosyVoice 用户指南:https://docs.siliconflow.cn/en/userguide/capabilities/text-to-speech
- CosyVoice 2 论文:https://funaudiollm.github.io/pdf/CosyVoice_2.pdf
