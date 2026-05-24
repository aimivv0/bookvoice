# tts-multi-provider — Tasks

**Status**: Approved
**Based on**: design.md @ 2026-05-24 (Approved)
**Created**: 2026-05-24
**Author**: Developer

> 把 Edge-TTS 单一实现重构为「顶层抽象层 + 多 provider」。新增 SiliconFlow CosyVoice 2,Edge-TTS 永久 fallback。

---

## 依赖图

```
T1 → T2 → T3 → T4 ┐
              T3 → T5 ┘
         T2/T3/T4/T5 → T6a → T6b → T7 → T8 → T9 → T10 → T11 → T12
```

T4 与 T5 是兄弟(都依赖 T3),可并行。T6 拆为 T6a(主重构 + 核心测试)与 T6b(P1 回归 + 错误包装收尾)。

---

## 任务清单

### 准备阶段

- [x] **T1**: 创建 `core/tts_providers/` 子包骨架
  - 描述: 新建目录 `core/tts_providers/`,加 `__init__.py`(空 + 包级 docstring 标注职责)。**不导出任何符号**,仅占位。
  - 验收:
    - `python -c "import core.tts_providers"` 不报错
    - `pytest tests/test_smoke.py` 通过(P1 已有 6 个 smoke)
    - `pytest` 全套 150/150 仍通过
  - 依赖: 无
  - 角色: developer
  - Commit 建议: `chore(tts): 创建 core/tts_providers/ 子包骨架`

- [x] **T2**: 写 `core/tts_providers/__init__.py` 完整内容
  - 描述:
    - 定义 `TTSProtocol = Literal["edge", "openai_compat"]`
    - 定义 `@dataclass(frozen=True) TTSProviderConfig`(字段:name / protocol / base_url / api_key_env / base_url_env / default_voice / default_model / response_format / needs_api_key,按 design 第 2 节)
    - 填 `PROVIDERS: dict[str, TTSProviderConfig]`,含 `edge` 与 `cosyvoice` 两项(默认值见 design)
    - 定义 `DEFAULT_PROVIDER = "cosyvoice"`
    - 从 `core.tts_providers.base` re-export `TTSProvider` Protocol(T3 完成后顺手补)
  - 验收:
    - 新建 `tests/test_tts_providers_config.py`(~6 测试):
      - PROVIDERS 含且仅含 `{edge, cosyvoice}` 两键
      - edge 的 `needs_api_key=False`,`default_voice="zh-CN-YunyangNeural"`,`protocol="edge"`
      - cosyvoice 的 `needs_api_key=True`,`default_voice="FunAudioLLM/CosyVoice2-0.5B:alex"`,`protocol="openai_compat"`,`base_url="https://api.siliconflow.com/v1"`,`api_key_env="SILICONFLOW_API_KEY"`,`base_url_env="SILICONFLOW_BASE_URL"`,`default_model="FunAudioLLM/CosyVoice2-0.5B"`
      - 两个 config 的 `response_format="mp3"`
      - `DEFAULT_PROVIDER == "cosyvoice"`
      - dataclass 是 frozen(尝试改字段抛 FrozenInstanceError)
    - `pytest tests/test_tts_providers_config.py` 通过
    - `pytest` 全套(150 + 6 = 156)通过
  - 依赖: T1
  - 角色: developer
  - Commit 建议: `feat(tts): 加 TTSProviderConfig 与 PROVIDERS 配置表`

### Provider 实现

- [x] **T3**: 写 `core/tts_providers/base.py` — Protocol + 异常体系 + retry 工厂
  - 描述:
    - 定义 `@runtime_checkable class TTSProvider(Protocol)`,含 `name: str` 属性与 `synthesize_section(self, text: str, voice: str, output_file: Path) -> None` 方法
    - 把 `TTSError` / `FFmpegNotFoundError` 从 `core/tts_engine.py` 迁过来(原文件后续在 T6a 引用而非定义);新增 `TTSConfigError(TTSError)`
    - 实现 `get_retryable_exceptions(protocol: str) -> tuple[type[BaseException], ...]`:
      - `protocol == "openai_compat"` → openai 的 `APIConnectionError / APITimeoutError / RateLimitError / InternalServerError`,延迟 import + 容错(找不到 SDK 返回空 tuple)
      - 否则 → `(TimeoutError, OSError)`(含 `asyncio.TimeoutError`,Py3.11+ 已是 TimeoutError 别名)
  - 验收:
    - 新建 `tests/test_tts_providers_base.py`(~6 测试):
      - 异常继承层次:`TTSConfigError` / `FFmpegNotFoundError` 都是 `TTSError` 子类
      - `TTSProvider` 是 `Protocol` 且 `runtime_checkable`(用 `typing.get_protocol_members` 或 `isinstance` 测一个 fake 实现)
      - `get_retryable_exceptions("openai_compat")` 返回的 tuple 包含 `openai.RateLimitError`
      - `get_retryable_exceptions("openai_compat")` 在 openai SDK 临时缺失时(`monkeypatch.setitem(sys.modules, "openai", None)`)返回 `()`
      - `get_retryable_exceptions("edge")` 返回 `(TimeoutError, OSError)`
      - `get_retryable_exceptions("unknown")` 默认走 edge 分支(返回 `(TimeoutError, OSError)`)
    - `pytest tests/test_tts_providers_base.py` 通过
    - `pytest` 全套通过(此时 `core/tts_engine.py` 仍 import 自己内部的 `TTSError`,等 T6a 收尾)
  - 依赖: T2
  - 角色: developer
  - Commit 建议: `feat(tts): 加 TTSProvider Protocol 与异常体系`

- [x] **T4**: 写 `core/tts_providers/edge.py` — `EdgeProvider` 类(P1 逻辑迁移)
  - 描述:
    - 新建 `EdgeProvider` 类,`name = "edge"`,实现 `synthesize_section(text, voice, output_file)`
    - 内部把 P1 `tts_engine._synthesize_section` 中的 edge-tts 调用 + `_edge_tts_save` 合并 — `asyncio.run(self._save(text, voice, output_file))`,`_save` 内 `edge_tts.Communicate(text, voice).save(str(output_file))`
    - **不**触碰 pydub:provider 只负责把 MP3 落到 `output_file`,pydub load 是顶层 `tts_engine` 的事
    - 不在 provider 内做 retry,不做 pause(单一职责)
  - 验收:
    - 新建 `tests/test_edge_provider.py`(~5 测试,沿用 P1 mock 模式):
      - skipif ffmpeg 缺失(沿用 P1 `shutil.which("ffmpeg")` 模式)— 但这里不强制 ffmpeg,只要能写 mp3 占位即可;若实现绕开 pydub 则可去掉 skipif
      - `name == "edge"`
      - mock `edge_tts.Communicate`,调用 `synthesize_section("你好", "zh-CN-YunyangNeural", tmp/x.mp3)` → 文件存在 + 记录的 text/voice 正确
      - voice 透传:`synthesize_section("x", "zh-CN-YunxiNeural", ...)` 记录 voice == "zh-CN-YunxiNeural"
      - `isinstance(EdgeProvider(), TTSProvider)`(runtime_checkable)
      - mock 让 `save` 抛 `RuntimeError("boom")` → 错误**原样冒泡**(不在 provider 内包装)
    - `pytest tests/test_edge_provider.py` 通过
    - `pytest` 全套通过
  - 依赖: T3
  - 角色: developer
  - Commit 建议: `feat(tts): 加 EdgeProvider(P1 edge-tts 逻辑迁移)`

- [x] **T5**: 写 `core/tts_providers/cosyvoice.py` — `CosyVoiceProvider` 类
  - 描述:
    - 新建 `CosyVoiceProvider` 类,`name = "cosyvoice"`
    - `__init__(*, api_key, base_url, model, timeout_sec)`:
      - 延迟 import `openai.OpenAI` 与 `httpx`
      - `self._client = OpenAI(api_key=..., base_url=..., timeout=timeout_sec, max_retries=0, http_client=httpx.Client(trust_env=False, timeout=timeout_sec))`(`trust_env=False` 跳过 Windows 注册表代理,见 design 风险 5)
      - `self._model = model`
    - `synthesize_section(text, voice, output_file)`:
      - `with self._client.audio.speech.with_streaming_response.create(model=self._model, voice=voice, input=text, response_format="mp3") as resp: resp.stream_to_file(str(output_file))`
      - 不做 retry / 不做异常分类(交给 T6a 顶层)
  - 验收:
    - 新建 `tests/test_cosyvoice_provider.py`(~6 测试,全 mock openai SDK):
      - `name == "cosyvoice"`
      - 构造:mock `openai.OpenAI`,断言被以 `api_key="sk-test" / base_url=".../v1" / max_retries=0 / timeout=120.0` 调用,且 `http_client` 是 `httpx.Client` 且 `trust_env=False`(用 `hasattr(http_client, "_trust_env")` 或 mock httpx.Client 记录 kwargs)
      - 合成:mock `client.audio.speech.with_streaming_response.create` 返回 context manager,验证以 `model=..., voice=..., input="你好", response_format="mp3"` 调用,且 `stream_to_file` 被以 `str(tmp/x.mp3)` 调用
      - voice 透传:不同 voice 字符串原样进入 `create()` 调用
      - text 透传:不同 text 字符串原样进入 `create()` 调用 `input=`
      - SDK 异常原样冒泡:让 `create()` 抛 `openai.RateLimitError` → provider 不吞,直接 raise
      - `isinstance(CosyVoiceProvider(api_key="x", base_url="y", model="z", timeout_sec=120), TTSProvider)`
    - `pytest tests/test_cosyvoice_provider.py` 通过
    - `pytest` 全套通过
  - 依赖: T3(可与 T4 并行)
  - 角色: developer
  - Commit 建议: `feat(tts): 加 CosyVoiceProvider(SiliconFlow OpenAI 兼容)`

### 顶层重构

- [x] **T6a**: 重构 `core/tts_engine.py` — 抽象层 + 配置解析 + provider 工厂 + retry + fallback
  - 描述:
    - 重写 `core/tts_engine.py`(保留 module docstring,更新说明)
    - 顶部 `from core.tts_providers import PROVIDERS, DEFAULT_PROVIDER, TTSProviderConfig`,`from core.tts_providers.base import TTSError, TTSConfigError, FFmpegNotFoundError, TTSProvider, get_retryable_exceptions`(P1 旧异常类**改为 re-export**,确保 `from core.tts_engine import TTSError` 等向后兼容)
    - **保留** `DEFAULT_VOICE = PROVIDERS["edge"].default_voice`(向后兼容,cli.py / dryrun.py 当前 import 这个常量)
    - 新签名:`def synthesize(script, output_path, *, provider=None, voice=None, api_key=None, base_url=None, max_retries=3, timeout_sec=120.0) -> Path`
    - 内部辅助函数(全部 module-level,便于 test):
      - `_resolve_provider(explicit) -> tuple[str, bool]`:返回 `(name, was_explicit)`(env 也算 explicit,见 design 4.1)
      - `_resolve_voice(cfg, explicit) -> str`
      - `_resolve_api_key(cfg, explicit) -> str | None`
      - `_resolve_base_url(cfg, explicit) -> str | None`(env override → cfg.base_url)
      - `_maybe_fallback_to_edge(name, was_explicit, cfg, api_key) -> tuple[str, TTSProviderConfig]`:
        - cfg.needs_api_key 且 api_key 缺:was_explicit=True → `raise TTSConfigError(...)`;was_explicit=False → stderr 打 warning + 返回 edge cfg
        - 否则原样返回
      - `_build_provider(name, *, api_key, base_url, timeout_sec) -> TTSProvider`(按 protocol 分派 EdgeProvider / CosyVoiceProvider)
      - `_synthesize_with_retry(provider, text, voice, output_file, *, max_retries, retryable_excs)`:用 tenacity 包装,`stop_after_attempt(max_retries)`,`wait_exponential(multiplier=1, min=1, max=16)`,`retry=retry_if_exception_type(retryable_excs)`
    - `synthesize` 主循环:
      1. resolve → fallback → build provider
      2. 验证 `provider` 名在 PROVIDERS 否则 `TTSConfigError("未知 provider 'xxx',支持: cosyvoice, edge")`
      3. `script.sections` 空 → `TTSError("Script.sections 为空,无可合成内容")`
      4. `tmpdir` 内逐段 retry 调用 provider,`FileNotFoundError` → `FFmpegNotFoundError`,`RetryError` / 其他异常 → `TTSError(f"第 {N} 段 ({title!r}) 合成失败 [provider={name}]: ...")`
      5. pydub 加载 + pause + 拼接(沿用 P1 逻辑)
      6. export → 同样处理 `FileNotFoundError`
    - Fallback warning 文案(中文,stderr):`[警告] 未设置 SILICONFLOW_API_KEY,默认 cosyvoice 已 fallback 到 edge。如需升级 TTS 质量,请到 https://siliconflow.cn 注册获取 key 并写入 .env。`
  - 验收:
    - 重写 `tests/test_tts_engine.py`,在保留 P1 行为的同时扩展到 ~25 测试,**P1 现有 8 测试全部仍然通过**(可能需要小改 mock 路径,但行为不变):
      - **Provider 解析与 fallback**(7 个,EARS A 类 1-4 + B 类 5-7):
        - 默认 + 有 SILICONFLOW_API_KEY → cosyvoice 路径(mock `_build_provider` 或 mock openai SDK,验证 CosyVoiceProvider 被构造)
        - 默认 + 无 key → fallback edge + stderr 含「fallback」/「edge」关键字(用 `capsys.readouterr().err`)
        - `provider="cosyvoice"` + 无 key → `TTSConfigError` 含 "SILICONFLOW_API_KEY"
        - `provider="edge"` → 强制 edge,即使设置了 `SILICONFLOW_API_KEY` 也不切走
        - env `BOOKVOICE_TTS_PROVIDER=edge` → edge(monkeypatch env)
        - 参数 > env:`provider="edge"` + env `cosyvoice` → edge
        - 未知 provider `"foo"` → `TTSConfigError` 列出 "cosyvoice" 与 "edge"
      - **Voice 解析**(3 个,EARS C 类 8-10):
        - voice=None → provider 默认 voice 被传到 provider.synthesize_section
        - voice="xxx" → 原样透传
        - 不做翻译:`voice="zh-CN-XXX"` + `provider="cosyvoice"` 时原样透传(让底层 SDK 报错,业务包装为 TTSError)— mock cosyvoice 抛 `openai.BadRequestError`,断言 TTSError 含段号 + provider 名
      - **Retry**(4 个,EARS D 类 11-13):
        - cosyvoice mock RateLimitError 前 2 次,第 3 次成功 → 完成,call count == 3
        - cosyvoice mock RateLimitError × 3 → TTSError(含 "段" + "provider=cosyvoice")
        - cosyvoice AuthenticationError → 立即抛 TTSError,call count == 1(非瞬时不重试)
        - edge mock TimeoutError 前 1 次后成功 → 完成
      - **拼接行为(P1 8 个继承)**(8 个,EARS 不直接覆盖但 P1 回归)— 用 `provider="edge"` 显式跳过 fallback,完全复刻 P1 测试断言:
        - single section / multiple sections 顺序 / voice override / 父目录创建 / pause_after 影响时长 / pause_before + after 双向 / 空 sections / 单段失败包装(P1 的 `test_section_synthesis_failure_wrapped`,断言 TTSError 含 "第 2 段")
      - **错误包装**(3 个):
        - cosyvoice openai 异常包装 TTSError 含 `provider=cosyvoice` + 段号
        - edge 异常包装含 `provider=edge` + 段号
        - pydub 抛 FileNotFoundError → FFmpegNotFoundError(P1 行为)
    - `pytest tests/test_tts_engine.py` 通过(~25 测试)
    - **`from core.tts_engine import TTSError, FFmpegNotFoundError, DEFAULT_VOICE, synthesize` 仍可用**(cli.py / dryrun.py 不改)
  - 依赖: T4 + T5
  - 角色: developer
  - Commit 建议: `refactor(tts): 顶层抽象 + provider 工厂 + retry + fallback`

- [x] **T6b**: P1 回归验证 + 收尾
  - 描述:
    - 跑全套测试,核对 P1 现有 150 测试不破坏
    - 跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/regression.json --no-tts --duration 15`(不调真实 TTS,只验 import 链与 CLI 不 break)
    - 跑 `python -c "from core.tts_engine import synthesize, TTSError, FFmpegNotFoundError, DEFAULT_VOICE; print('ok')"` 确认向后兼容 import
    - 检查 `core/tts_engine.py` 与 P1 行为差异点是否仅在 design 已声明的范围内
  - 验收:
    - `pytest` 全套预期 ~168 测试通过(150 + T2 6 + T3 6 + T4 5 + T5 6 - T6a 重写 P1 8 + T6a 新增 25 = 实际数以最终为准,不少于 150)
    - 上述 CLI 命令正常退出码 0
    - `from core.tts_engine import ...` 兼容 import 通过
  - 依赖: T6a
  - 角色: developer
  - Commit 建议: (可合入 T6a,无需独立 commit;若发现回归问题则单独 fix commit)

### 业务侧适配

- [x] **T7**: `cli.py` 加 `--tts-provider` 选项与 provider/voice 输出
  - 描述:
    - 加 `@click.option("--tts-provider", type=click.Choice(["cosyvoice", "edge"]), default=None, help="TTS provider。默认读 BOOKVOICE_TTS_PROVIDER 环境变量,再 fallback cosyvoice(无 SILICONFLOW_API_KEY 时自动 fallback edge)。")`
    - main() 增加 `tts_provider: str | None` 参数
    - 头部 console 输出加一行 `  tts-provider = {tts_provider or os.getenv("BOOKVOICE_TTS_PROVIDER") or "(默认: cosyvoice)"}`
    - Layer 5 调用改为 `synthesize(script, output_path, provider=tts_provider, voice=voice)`(voice 仍透传)
    - Layer 5 label 改为 `f"[5/5] TTS"`(具体 provider 由 synthesize 内 stderr 决定,CLI 层不展示 resolved provider — 留给 dryrun / synthesize 内部输出)
    - **注意**:CLI 的 `--voice` 默认值 `DEFAULT_VOICE` 是 edge 的 voice。`--tts-provider cosyvoice` + 未指定 `--voice` 时会把 `zh-CN-YunyangNeural` 传给 cosyvoice 报错。修复:把 `--voice` 默认值从 `DEFAULT_VOICE` 改为 `None`,让 synthesize 内 resolve(见 T6a 的 `_resolve_voice`);console 输出改为 `f"  voice = {voice or '(provider 默认)'}"`
  - 验收:
    - `tests/test_cli.py` 加 3 测试(mock synthesize):
      - `--tts-provider edge` → synthesize 被以 `provider="edge"` 调用
      - `--tts-provider cosyvoice` → synthesize 被以 `provider="cosyvoice"` 调用
      - `--help` 输出包含 `--tts-provider` 与两个选项 `cosyvoice / edge`
    - `pytest tests/test_cli.py` 通过(原 12 + 3 = 15)
    - `pytest` 全套通过
    - 手动:`python cli.py --help` 看到新选项
  - 依赖: T6a
  - 角色: developer
  - Commit 建议: `feat(cli): 加 --tts-provider 选项`

- [x] **T8**: 更新 `.env.example` 与 `config.yaml`
  - 描述:
    - `.env.example` 新增注释块(放在 LLM 配置块下):
      ```
      # ---------- TTS Provider 配置 ----------
      # 默认 cosyvoice(质量更好),无 key 时自动 fallback edge(永久免费)
      # SILICONFLOW_API_KEY=sk-xxx       # https://siliconflow.cn 注册送 14 元
      # SILICONFLOW_BASE_URL=...         # 可选 override(默认 https://api.siliconflow.com/v1)
      # BOOKVOICE_TTS_PROVIDER=cosyvoice # 可选,优先级低于 CLI --tts-provider
      ```
    - `config.yaml` 的 `tts.provider` 允许值列表加 `cosyvoice`(若 P1 没有 enum 注释,在该字段加注释 `# 可选值: cosyvoice | edge`)
  - 验收:
    - `git diff` 检查:`.env.example` 含 `SILICONFLOW_API_KEY` / `SILICONFLOW_BASE_URL` / `BOOKVOICE_TTS_PROVIDER` 三个关键字
    - `git diff` 检查:`config.yaml` 的 tts.provider 字段附近含 `cosyvoice` 字符串
    - `pytest` 全套通过(此任务不引入新测试,但不能破坏)
  - 依赖: T7(或并行,不依赖代码逻辑)
  - 角色: developer
  - Commit 建议: `docs(tts): .env.example + config.yaml 加 cosyvoice provider 配置`

### 集成验证

- [x] **T9**: 集成测试占位 — `tests/integration/test_tts_cosyvoice_live.py`
  - 描述:
    - 新建目录 `tests/integration/`,加 `__init__.py`
    - 新建 `test_tts_cosyvoice_live.py`,文件级 `pytestmark = pytest.mark.live` + `pytest.mark.skipif(not os.getenv("SILICONFLOW_API_KEY"), reason="...")`
    - 写 1 个测试:`test_cosyvoice_real_short_chinese`,合成 ~50 字中文(写死字符串),验证 MP3 落盘 + `AudioSegment.from_mp3` 能加载 + duration > 1s
    - 在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 加 `markers = ["live: 需要真实 API key,默认 skip"]`(若已有 markers section 则追加)
    - **CI 默认 skip**,开发者本地 `pytest -m live` 才跑
  - 验收:
    - `pytest`(不带 `-m live`)全套通过且 live 测试 collect 但 skip
    - `pytest -m live`(无 key 时)skip 显示原因
    - `pytest --markers` 列出 "live" marker
    - `pytest tests/integration/ -m live` 结构正确(无 collect error)
  - 依赖: T7
  - 角色: developer + tester
  - Commit 建议: `test(tts): 加 cosyvoice 集成测试占位(@pytest.mark.live)`

- [ ] **T10**: 端到端真实跑 — 主对话 + 用户协作
  - 描述:
    - **不写代码**。主对话引导用户:
      1. 注册 SiliconFlow → 拿 key → 写 `.env` 的 `SILICONFLOW_API_KEY=sk-xxx`
      2. 跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/cosyvoice_smoke.mp3 --tts-provider cosyvoice --duration 15`
      3. 跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/edge_smoke.mp3 --tts-provider edge --duration 15` 做对比
      4. 用户听一耳朵两版,在 activeContext.md 记反馈
    - 若 T9 集成测试也想跑:`pytest -m live`
    - 已知风险检查(design 第 8 节):
      - 风险 1(中文 voice 实际效果):听感记录到 progress.md
      - 风险 2(MP3 拼接 click 噪音):若听到明显 click,加到 known issues
      - 风险 6(`with_streaming_response` 兼容性):若失败,fallback 到 `client.audio.speech.create(...).read()` 写盘(本 task 不实现,记 issue)
  - 验收:
    - 用户确认 cosyvoice MP3 可播放、音色质量主观 OK
    - 两版 MP3 大小/时长记录到 progress.md 度量表
  - 依赖: T7 + T8(+ T9 可选)
  - 角色: 主对话 + 用户
  - Commit 建议: (无代码 commit;若发现 bug 则单独 fix commit)

### 收尾

- [x] **T11**: 更新 `memory-bank/activeContext.md` 与 `progress.md`
  - 描述:
    - `activeContext.md`:
      - 顶部「当前阶段」改为 P2 第一个 feature 完成状态
      - 「现在在做什么」section 标 tts-multi-provider Done,列实测对比
      - 「下一步」候选移除 TTS 升级(已做),按用户反馈刷新排序
      - 「重要的最近变更」加 2026-05-24 条目记录本 feature
    - `progress.md`:
      - 「路线图」表 Phase 2 状态从 ⏳ 改为 🟡 进行中(第一个 feature 完成,但还没整体收官)
      - 「已完成」section 加 `### tts-multi-provider 完成(2026-05-24)` 子段,记录文件清单 / 测试数 / 真实跑通数据
      - 「度量」更新文件数 / 行数 / 测试数
    - 不写不真实的状态;若 T10 用户体感差,如实记录
  - 验收:
    - `git diff memory-bank/` 显示两文件更新
    - 关键数字与实际 `find core/tts_providers -type f | wc -l` / `pytest --collect-only | grep -c "<Function>"` 对得上
  - 依赖: T10
  - 角色: 主对话
  - Commit 建议: `docs(memory): 更新 tts-multi-provider 完成状态`

- [ ] **T12**: spec 三文件 Status 改为 Done
  - 描述:
    - `specs/tts-multi-provider/requirements.md` 顶部 `Status: Approved` → `Status: Done`
    - `specs/tts-multi-provider/design.md` 顶部 `Status: Approved` → `Status: Done`
    - `specs/tts-multi-provider/tasks.md`(本文件)顶部 `Status: Draft` → `Status: Done`,把任务清单全部勾上 [x],「当前进度」section 填实际状态
    - 不删任何历史内容(保留作为决策记录)
  - 验收:
    - 三文件 `Status: Done` 字符串在 git diff 中可见
    - tasks.md 内 12 个 task 全部勾上
  - 依赖: T11
  - 角色: 主对话
  - Commit 建议: `docs(spec): tts-multi-provider 标记 Done`

---

## 当前进度

**完成**: T1, T2, T3, T4, T5, T6a, T6b, T7, T8, T9, T11(11/12,代码 + 文档闭环)
**进行中**: 无
**阻塞**: T10 + T12 — T10 等用户拿 SiliconFlow API key 后真实试听,T12 依赖 T10 完成才能 flip Status 到 Done

**当前可工作的命令**:
```bash
python cli.py -i tests/fixtures/demo_book.txt -o output/cosyvoice_smoke.mp3 --tts-provider cosyvoice --duration 15
```
需先在 `.env` 写 `SILICONFLOW_API_KEY=sk-xxx`(注册地址 https://siliconflow.cn,新人 14 元免费额度)。无 key 时默认 cosyvoice 会静默 fallback edge + stderr 警告。

## 关联 commit

- T1 完成: `506ae06` chore(tts): 创建 core/tts_providers/ 子包骨架
- T2 完成: `5693e87` feat(tts): 加 TTSProviderConfig 与 PROVIDERS 配置表
- T3 完成: `0dbc7b2` feat(tts): 加 TTSProvider Protocol 与异常体系
- spec/ADR commit: `83e5da2` docs(tts): tts-multi-provider spec + ADR 0007
- T4 完成: `733205c` feat(tts): 加 EdgeProvider(P1 edge-tts 逻辑迁移)
- T5 完成: `f09e517` feat(tts): 加 CosyVoiceProvider(SiliconFlow OpenAI 兼容)
- T6a 完成: `99ee9c4` refactor(tts): 顶层抽象 + provider 工厂 + retry + fallback
- T6b 完成: (验证 only,无独立 commit;合入 T6a)
- T7 完成: `5361551` feat(cli): 加 --tts-provider 选项 + --voice 默认改 None
- T8 完成: `790b1df` docs(tts): .env.example + config.yaml 加 cosyvoice provider 配置
- T9 完成: `96caf41` test(tts): 加 cosyvoice 集成测试占位(@pytest.mark.live)
- T10 完成: (等用户)
- T11 完成: (本提交;memory-bank 两文件 + tasks.md 勾选)
- T12 完成: (等 T10)

---

## 给 design 阶段的反馈

以下两点 design.md 未明确写,实施时需要选一种走法。**不严重**,可在 T6a / T7 实施时让 architect / 主对话拍板,或开发者按建议默认行为走:

### 反馈 1: `cli.py` 的 `--voice` 默认值与 provider 切换的兼容性

design 第 3.1 节「兼容性边界」段落已经指出这个问题:**用户传 `voice=zh-CN-YunyangNeural` 给 cosyvoice 会报错**。但 design 没明确 CLI 层应如何处理:

- 当前 `cli.py` 把 `--voice` 默认值写成 `DEFAULT_VOICE = "zh-CN-YunyangNeural"`(edge voice)。如果用户没改 `--voice` 但传了 `--tts-provider cosyvoice`,会失败。
- **建议**(已写进 T7):CLI 把 `--voice` 默认改 `None`,让 `synthesize` 内 `_resolve_voice` 按 provider 自动选默认 voice。
- 影响:`from core.tts_engine import DEFAULT_VOICE` 这个常量仍要保留(向后兼容),但 cli.py 不再用它当默认值。

需要 architect 确认这个 CLI 行为是 ok 的(用户体感:不传 `--voice` 时会按 provider 默认走 — 这是符合 EARS 8 的)。

### 反馈 2: console / stderr 输出 fallback warning 的边界

design 决策 8 说 warning 走 stderr。但 `cli.py` 现在用 `rich.console.Console()` 输出到 stdout,如果 fallback 发生:

- 用户在 console 看到 `[5/5] TTS ...` 后,**stderr 的 warning 可能与 rich 的进度条 / spinner 抢行**(虽然 P1 没用 spinner,但未来加了就尴尬)
- **建议**(已隐含在 T6a):synthesize 内直接 `sys.stderr.write("[警告] ...\n")`,不经 rich;CLI 不感知 fallback。
- 影响:CLI 输出风格略不一致,但 unix 习惯优先(design 决策 8 已论证)。

无需 design 修改,实施时按 design 决策 8 即可,本反馈仅作记录。

### 反馈 3(可选):T6a 的测试 mock 策略

T6a 测试要 mock cosyvoice 的 RateLimitError,但 P1 测试 mock 的是 `edge_tts.Communicate`(在 `monkeypatch.setattr(edge_tts, "Communicate", ...)` 层)。重构后建议:

- 在 `tests/test_tts_engine.py` 顶层提供两个 fixture:`fake_edge_provider` + `fake_cosyvoice_provider`,各自 mock 到 `core.tts_providers.edge.EdgeProvider.synthesize_section` / `core.tts_providers.cosyvoice.CosyVoiceProvider.synthesize_section` 层。
- 不在 P1 的 `edge_tts.Communicate` 层 mock,避免和 T4 的 mock 路径冲突。
- 这样测的是 `tts_engine` 的 retry / 错误包装 / 路由,**不再测 provider 内部 SDK 调用**(那是 T4 / T5 的测试范围)。

这是开发者实施时的选择,不需要 design 决策,仅记录。
