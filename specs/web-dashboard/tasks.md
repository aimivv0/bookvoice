# web-dashboard — Tasks

**Status**: Done
**Based on**: design.md @ 2026-05-24 (Done) + requirements.md @ 2026-05-24 (Done)
**Created**: 2026-05-24
**Author**: Developer

> 给 BookVoice 加 Gradio Web UI(Phase 1 MVP)。**核心动作**:抽 `core/pipeline.py` generator → cli.py 改薄壳 → 新增 `web.py` 用 Gradio Blocks 消费同一份 generator。
>
> **硬不变量**:
> - P1 12 个 cli 测试保持 12/12 绿(patch 点可换,断言不变)
> - P2-TTS-1 完成的 48 个 TTS 相关测试 0 回归
> - `core/` 五层模块零业务改动(只动 `tts_providers/__init__.py` 加字段)

---

## 依赖图

```
T1 ──► T2 ──► T3 ──► T4 ──► T5 ──► T6 ──► T7 ──► T8 ──► T9 ──► T10
                            │                     │
                            ▼                     ▼
                          T11 ──────────────── T12 ──► T13 ──► T14 ──► T15
```

- **T1-T2**:基建(装包、扩 PROVIDERS)
- **T3-T4**:抽 pipeline + cli 重构(核心,T4 是 P1 回归关口)
- **T5-T10**:Web UI 分阶段实现
- **T11**:`tests/test_pipeline.py`(可与 T5+ 并行,但建议 T3 完成后立即写)
- **T12**:`tests/test_web.py`(覆盖 T5-T10 的 handler)
- **T13-T15**:收尾(README / memory / Status flip)

**核心难点**:T3(generator 设计 + fallback 路径处理) / T6-T8(Gradio Blocks + 联动 + Progress generator 消费) / T8(Progress 与 generator 的语义对齐)

---

## 任务清单

### A. 基础设施

- [x] **T1**: 装 gradio + requirements.txt + 跑通 hello world
  - **改哪些文件**:
    - `requirements.txt`:加一行 `gradio>=5,<6`
  - **做什么**:
    - 在 venv 内 `pip install -r requirements.txt`(实际拉 gradio 5.x + fastapi + uvicorn + starlette + pydantic v2 + python-multipart 等间接依赖)
    - 验证版本:`python -c "import gradio; print(gradio.__version__)"` 输出 `5.x.x`
    - 验证 import 无副作用:`python -c "import gradio as gr; demo = gr.Interface(lambda x: x, 'text', 'text'); print('ok')"`(**不**调 `launch`)
  - **验收**:
    - `pip show gradio` 显示 5.x 版本
    - 上述两条 import / 构造命令均退出码 0
    - `pytest` 全套(P1 150 + P2-TTS-1 新增 48 ≈ 198)仍通过(以最终为准)
  - **依赖**: 无
  - **角色**: developer
  - **Commit 建议**: `chore(web): 加 gradio>=5,<6 依赖`

- [x] **T2**: 扩 `TTSProviderConfig` 加 `available_voices` 字段
  - **改哪些文件**:
    - `core/tts_providers/__init__.py`:
      - `TTSProviderConfig` 加 `available_voices: tuple[str, ...] = ()` 字段(放最后,有默认值,P2-TTS-1 旧测零回归)
      - `PROVIDERS["edge"]` 加 5 个 voice(见 design 3.3 决策 4)
      - `PROVIDERS["cosyvoice"]` 加 8 个 voice(同上)
  - **做什么**:
    - 完全照 design 3.3 节填,**voice 字符串原样**(SiliconFlow 文档定义,大小写敏感)
    - Edge:`zh-CN-YunyangNeural` / `XiaoxiaoNeural` / `YunxiNeural` / `YunjianNeural` / `XiaoyiNeural`
    - CosyVoice:`alex / anna / bella / benjamin / charles / claire / david / diana`(全部 `FunAudioLLM/CosyVoice2-0.5B:` 前缀)
  - **验收**:
    - 新增 `tests/test_tts_providers_voices.py`(~5 测试):
      - `PROVIDERS["edge"].available_voices` 含 5 个,首项 = `default_voice`
      - `PROVIDERS["cosyvoice"].available_voices` 含 8 个,首项 = `default_voice`
      - `default_voice in available_voices`(两个 provider 都校验)
      - `available_voices` 是 `tuple` 类型(不是 list,确保不可变)
      - 旧字段值未动:`PROVIDERS["edge"].needs_api_key is False` 等关键 P2-TTS-1 断言抽样 3 个
    - `pytest tests/test_tts_providers_voices.py` 5/5 通过
    - `pytest` 全套 0 回归(注意 P2-TTS-1 的 `tests/test_tts_providers_config.py` 6 测试不能破)
  - **依赖**: T1(实际可并行,但建议串行以隔离 commit)
  - **角色**: developer
  - **Commit 建议**: `feat(tts): TTSProviderConfig 加 available_voices(Edge 5 + CosyVoice 8)`

### B. core/pipeline.py 抽象层(核心)

- [x] **T3**: 写 `core/pipeline.py` — dataclass + generator
  - **改哪些文件**:
    - `core/pipeline.py`(新增,~150 行含 docstring)
  - **做什么**:
    - 完全照 design 2 节填三个 dataclass:`PipelineRequest` / `PipelineEvent` / `PipelineResult`,**全 frozen**(与 schemas.py 风格一致)
    - 写 `run(request: PipelineRequest) -> Iterator[PipelineEvent | PipelineResult]` generator:
      1. `t0 = time.time()` 记总耗时
      2. yield `PipelineEvent("parser", "start")` → `book = parse(request.input_path)` → yield `PipelineEvent("parser", "done", elapsed, detail)`
      3. yield `("analyzer", "start")` → 构造 `LLM(provider=request.llm_provider, api_key=request.llm_api_key, timeout_sec=180.0)` → `analysis = analyze(book, llm=llm)` → yield `("analyzer", "done", ...)`
      4. yield `("router", "start")` → `skill = request.skill if request.skill != "auto" else route(analysis)` → yield `("router", "done", elapsed, detail=f"skill={skill}")`
      5. yield `("script_gen", "start")` → `script = script_generate(analysis, book.metadata, skill, request.duration_min, llm=llm)` → yield `("script_gen", "done", ...)`
      6. **TTS 分支**:
         - `if request.no_tts`:`_write_script_json(script, output_path)` → yield `("tts", "skipped")`
         - 否则 yield `("tts", "start")` → try: `synthesize(script, output_path, provider=request.tts_provider, voice=request.tts_voice, api_key=request.tts_api_key)` except (TTSError, FFmpegNotFoundError) as e: **先写 fallback** `_write_script_json(script, output_path.with_suffix(".script.json"))`,然后 `raise`(让上层捕获后用 `with_suffix` 推导路径) → yield `("tts", "done", ...)`
      7. yield `PipelineResult(book=book, analysis=analysis, skill_used=skill, script=script, output_path=output_path, total_elapsed_sec=time.time() - t0, tts_skipped=request.no_tts, script_fallback_path=None)`
    - 把 `_write_script_json(script: Script, path: Path) -> None` 从 cli.py 抽到 pipeline.py(顶层私有函数);cli.py 在 T4 删除自己的版本,改 import
    - **不在 pipeline.py 内打任何 console / click.echo**(纯业务逻辑)
    - 异常不在 pipeline 层捕获(`LLMConfigError` / `ParserError` / `AnalyzerError` / `ScriptGenError` / `LLMError` 全部透传);TTS 异常按上面第 6 步处理(写 fallback 后透传)
    - module docstring 用中文写清:输入/输出/事件顺序/异常透传契约/TTS fallback 行为
  - **验收**:
    - `python -c "from core.pipeline import PipelineRequest, PipelineEvent, PipelineResult, run; print('ok')"` 退出码 0
    - `pipeline.run` 是 generator function(`inspect.isgeneratorfunction(run) is True`)
    - dataclass 全是 frozen:构造后改字段抛 `FrozenInstanceError`
    - `pytest` 全套不动(暂不加 pipeline 测试,T11 专门做)
    - **不破坏**:P1 cli 测试仍然 12/12(T3 不动 cli.py)
  - **依赖**: T2
  - **角色**: developer
  - **Commit 建议**: `feat(core): 加 pipeline.run generator(五层调用的唯一发起点)`

- [x] **T4**: 重构 `cli.py` 为 thin shell + 修复 P1 12 测试 patch 点
  - **改哪些文件**:
    - `cli.py`:重写 main() 主体(净减 ~30 行,保留 click 选项 + console 输出格式)
    - `tests/test_cli.py`:patch 路径从 `core.parser.parse` / `core.analyzer.analyze` / `core.style_router.route` / `core.script_gen.generate` / `core.tts_engine.synthesize` 改为统一 `core.pipeline.run`,但**断言不动**
  - **做什么**:
    - cli.py main() 结构:
      ```
      1. console.print 头部信息(input/output/skill/duration/provider/tts-provider/voice)— 与 P1 完全一致
      2. 构造 PipelineRequest(把 click 参数装进去)
      3. try:
            for evt in pipeline.run(req):
                if isinstance(evt, PipelineResult):
                    final = evt
                    break
                根据 evt.layer + evt.status 渲染 `[N/5] Layer...` + 计时
         except (LLMConfigError, ParserError, AnalyzerError, ScriptGenError,
                 TTSError, FFmpegNotFoundError, LLMError) as e: 按类型包 click.ClickException
      4. console.print 完成行
      5. TTS 失败时(except 块内捕获 TTSError/FFmpegNotFoundError),console.print 提示 fallback 已保存到 output_path.with_suffix(".script.json")(由 pipeline 写,cli 只提示)
      ```
    - 删除 cli.py 内的 `_run_step` / `_do_parse` / `_do_route` / `_write_script_json`(都搬到 pipeline.py 或不需要了)
    - **rich console 渲染 progress 的细节**:
      - layer.start 时 `console.print(f"{label}...", end=" ")`
      - layer.done 时 `console.print(f"[green]{elapsed:.1f}s[/green]")` + 下一行 console.print(evt.detail)
      - layer == "tts" + status == "skipped" 时打印 `[5/5] TTS [yellow]跳过(--no-tts)[/yellow]`
    - **保证 stdout 输出格式与 P1 字符串级一致**:跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/regression.json --no-tts --duration 15` 对比 stdout 前 20 行与 P1 一致
  - **测试改动**:
    - `tests/test_cli.py` 现有 12 个测试中,把:
      - `mock.patch("core.parser.parse", ...)` 等 5 个 patch 改为 `mock.patch("core.pipeline.run", side_effect=fake_pipeline_gen)`
      - `fake_pipeline_gen` 是 fixture/helper:接 `request` 返回一个 generator,逐个 yield 五个 PipelineEvent(done) + 一个 PipelineResult(stub)
    - **断言一行不改**:`assert result.exit_code == 0` / `assert "title=" in result.output` / `assert (tmp_path / "out.mp3").exists()` 等全部保留
    - 失败路径测试(LLMConfigError / TTS 失败 / Parser 错误):`fake_pipeline_gen` 在对应 yield 之前 `raise LLMConfigError(...)` 即可
  - **验收**:
    - `pytest tests/test_cli.py -v` **12/12 全绿**(P1 回归关口,这条必须过)
    - `pytest` 全套通过
    - 手动跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/regression.json --no-tts --duration 15` 退出码 0 + stdout 关键行(头部 + 5 层 progress + 完成行)与 P1 字符串一致
    - `git diff cli.py` 显示净减 ~30 行,新 main() 主体清晰
  - **依赖**: T3
  - **角色**: developer
  - **Commit 建议**: `refactor(cli): 改为 pipeline.run generator 薄壳(P1 12 测试 0 回归)`

### C. Web UI(分阶段)

- [x] **T5**: `web.py` 骨架 — Blocks 布局 + click 启动参数(尚不接 pipeline)
  - **改哪些文件**:
    - `web.py`(新增,~120 行的骨架,T6/T7 内填充)
  - **做什么**:
    - 顶部:`from dotenv import load_dotenv; load_dotenv()`(决策 6)
    - import:`gradio as gr` / `click` / `os` / `from pathlib import Path` / `from core.llm import PROVIDERS as LLM_PROVIDERS` / `from core.tts_providers import PROVIDERS as TTS_PROVIDERS`
    - 实现 `build_ui() -> gr.Blocks`(完全照 design 3.2 节的 build_ui 结构):
      - `gr.Blocks(title="BookVoice", theme=gr.themes.Soft())`
      - 左栏 column scale=1:`gr.File` / TTS provider dropdown / TTS voice dropdown / LLM provider dropdown / Skill dropdown / Duration slider / Accordion(LLM api key + TTS api key)/ no_tts checkbox / submit_btn
      - 右栏 column scale=2:`gr.Markdown(error_md)` / `gr.Audio` / `gr.File`(下载) / Accordion(`gr.JSON` script)
    - 控件初始值全部按 design 填:
      - TTS provider 默认 `cosyvoice`
      - TTS voice choices 取 `PROVIDERS["cosyvoice"].available_voices`,value 取 `default_voice`
      - LLM provider 默认 `os.getenv("BOOKVOICE_LLM_PROVIDER", "deepseek")`
      - Skill 默认 `auto`
      - Duration 15-60 step 5 默认 30
    - **暂不接 submit_btn.click 的 handler**(留 T6)
    - **暂不写 voice 联动**(留 T7)
    - 实现 `main()`:click 选项 `--host 127.0.0.1` / `--port 7860` / `--no-browser`,内部 `demo = build_ui(); demo.queue(); demo.launch(server_name=host, server_port=port, inbrowser=not no_browser)`
    - `if __name__ == "__main__": main()`
  - **验收**:
    - `python web.py --help` 显示三个选项(`--host` / `--port` / `--no-browser`)+ 退出码 0
    - `python -c "from web import build_ui; ui = build_ui(); print(type(ui).__name__)"` 输出 `Blocks`(不真正 launch)
    - **不**实际 `python web.py` 启动(那是 T6 完成后的事)
    - `pytest` 全套 0 回归
  - **依赖**: T2(用 `available_voices` 字段) + T4(确保 P1 没被破)
  - **角色**: developer
  - **Commit 建议**: `feat(web): web.py 骨架 — Blocks 布局 + click 启动`

- [x] **T6**: 接 `pipeline.run` — submit_btn handler 跑五层 + 渲染结果(尚不接 progress)
  - **改哪些文件**:
    - `web.py`:加 `generate(...)` handler 函数 + `submit_btn.click(generate, inputs=..., outputs=...)` 绑定
  - **做什么**:
    - 完全照 design 3.2 节实现 `generate(file, tts_provider, tts_voice, llm_provider, skill, duration_min, llm_api_key, tts_api_key, no_tts)` 函数(**暂不加 `progress` 参数**,T8 加):
      1. 输入校验(EARS 5-6):file 是 None → 错误 / 后缀不在 `.pdf/.txt/.md/.markdown/.docx` → 错误 / 文件 > 100MB → 错误
      2. 构造 tmp 输出路径:`tempfile.mkdtemp(prefix="bookvoice_web_")` + `<stem>.mp3` 或 `<stem>.json`
      3. 构造 `PipelineRequest`(api_key 用 `.strip() or None`)
      4. for 循环消费 `pipeline.run(request)`(暂时 ignore 中间 event,只取 PipelineResult)
      5. 返回 4-tuple:
         - 成功 TTS:`(str(output_path), str(output_path), script_dict, "")`
         - `no_tts=True`:`(None, str(output_path), script_dict, "")`
         - 异常:暂时 raise(T9 加错误处理)
    - 实现 `_script_to_dict(script: Script) -> dict` 辅助函数(等同 cli.py 老版本 `_write_script_json` 的内部 data 字典),用于 gr.JSON 展示
    - `submit_btn.click` 绑定 inputs/outputs(顺序见 design 3.2)
  - **验收**:
    - 新加 `tests/test_web.py` 占位文件 + 2 个测试(T12 会扩到 13 个):
      - `test_generate_rejects_missing_file`:`generate(file=None, ...)` 返回 `(None, None, None, "❌ 请先上传文件")`
      - `test_generate_happy_path_with_tts`:mock `pipeline.run` yield 5 个 event + result → 返回 4-tuple,audio_path 非 None
    - `pytest tests/test_web.py -v` 2/2 通过
    - `pytest` 全套 0 回归
    - **手动**:`python web.py` 启动 → 浏览器打开 → 上传 `tests/fixtures/demo_book.txt` → 勾选 no-tts → 生成 → 看到 JSON 折叠面板有数据(进度条没动,但任务正常完成)
  - **依赖**: T5
  - **角色**: developer
  - **Commit 建议**: `feat(web): 接 pipeline.run + 上传 / 配置 / 结果渲染`

- [x] **T7**: TTS provider/voice 联动 + 留空 fallback 校验
  - **改哪些文件**:
    - `web.py`:加 `_refresh_voices(provider_name) -> gr.Dropdown` 函数 + `tts_provider.change(_refresh_voices, inputs=tts_provider, outputs=tts_voice)` 绑定 + EARS 10 的 SiliconFlow key 缺失校验
  - **做什么**:
    - 实现 `_refresh_voices(provider_name: str) -> gr.Dropdown`:返回 `gr.Dropdown(choices=list(TTS_PROVIDERS[provider_name].available_voices), value=TTS_PROVIDERS[provider_name].default_voice)`
    - 绑定 `tts_provider.change` 事件
    - 在 `generate(...)` 内,**TTS 校验**(EARS 10):若 `tts_provider == "cosyvoice"` 且 `tts_api_key.strip() == ""` 且 `os.getenv("SILICONFLOW_API_KEY") is None` → 返回错误 `(None, None, None, "❌ CosyVoice 需要 SiliconFlow API key,请在下方输入或在 .env 中配置")`
    - voice 下拉 helper 文本(EARS 8 风险 6 缓解):info 文字 "切换 TTS provider 时,voice 会自动刷新"
  - **验收**:
    - `tests/test_web.py` 加 3 测试:
      - `test_refresh_voices_for_edge`:`_refresh_voices("edge")` 返回 dropdown 含 5 个 voice + value 是 `zh-CN-YunyangNeural`
      - `test_refresh_voices_for_cosyvoice`:返回 dropdown 含 8 个 voice + value 是 `FunAudioLLM/CosyVoice2-0.5B:alex`
      - `test_generate_rejects_cosyvoice_without_key`:`tts_provider="cosyvoice"`, `tts_api_key=""`, env 无 `SILICONFLOW_API_KEY`(用 `monkeypatch.delenv`)→ 返回错误含 "CosyVoice 需要"
    - `pytest tests/test_web.py -v` 通过
    - `pytest` 全套 0 回归
    - **手动**:`python web.py` → 浏览器切 TTS provider 下拉从 cosyvoice → edge → voice 下拉刷新成 5 个 Edge voice 默认 YunyangNeural
  - **依赖**: T6
  - **角色**: developer
  - **Commit 建议**: `feat(web): TTS provider/voice 联动 + cosyvoice 无 key 校验`

- [x] **T8**: `gr.Progress` 集成 — generator yield → progress.update
  - **改哪些文件**:
    - `web.py`:`generate(...)` 加 `progress: gr.Progress = gr.Progress()` 参数 + 在 for 循环内调 `progress(frac, desc=...)`
  - **做什么**:
    - 完全照 design 3.2 节实现:
      ```
      LAYERS = ["parser", "analyzer", "router", "script_gen", "tts"]
      for evt in pipeline_run(request):
          if isinstance(evt, PipelineResult):
              final = evt; break
          i = LAYERS.index(evt.layer)
          frac = (i + (0.3 if evt.status == "start" else 1.0)) / len(LAYERS)
          desc = f"[{i+1}/5] {evt.layer.replace('_', ' ').title()}"
          if evt.detail:
              desc += f" — {evt.detail}"
          progress(frac, desc=desc)
      ```
    - 把 `submit_btn.click(...)` 的 `show_progress="full"` 加上(决策 1)
    - 确认 `main()` 内 `demo.queue()` 已调用(EARS 11 + 决策 8 — T5 应已加,这里 double check)
    - 边界处理:status == "skipped" 时 frac 用 1.0,desc 加 "(跳过)" 后缀
  - **验收**:
    - `tests/test_web.py` 加 1 测试:
      - `test_generate_progress_called_per_event`:用 Mock 替代 default progress 参数(`generate(..., progress=Mock())`),mock `pipeline.run` yield 5 个 done event,断言 progress 被 mock 调用 >= 5 次,且参数 frac 单调递增、最终 desc 含 "TTS"
    - `pytest tests/test_web.py` 通过
    - **手动验收**(关键):
      - `python web.py` 启动
      - 上传 `tests/fixtures/demo_book.txt`,duration=15,no_tts 勾选(避免等 TTS)
      - 点击生成 → **观察右上角进度条**:应能看到 "[1/5] Parser" → "[2/5] Analyzer" → "[3/5] Router" → "[4/5] Script Gen" → "[5/5] Tts" 依次推进,无卡死
      - 总时长 ~130s(与 P1 真实跑通数据匹配),进度条全程不掉线
  - **依赖**: T7
  - **角色**: developer
  - **Commit 建议**: `feat(web): gr.Progress 串接 pipeline.run generator`

- [x] **T9**: 错误处理 — except 链 + 友好提示(无 stacktrace)
  - **改哪些文件**:
    - `web.py`:`generate(...)` 加 try/except 包装 for 循环
  - **做什么**:
    - 完全照 design 4.2 节实现 except 链(EARS 17-20):
      ```
      try:
          for evt in pipeline_run(request): ...
      except LLMConfigError as e:
          return None, None, None, f"❌ LLM 配置错误: {e}"
      except ParserError as e:
          # 区分子类
          if isinstance(e, MinerUNotInstalledError):
              return None, None, None, "❌ PDF 解析需要 mineru,请运行:`pip install mineru`(首次会下载 ~1-2GB 模型)"
          return None, None, None, f"❌ 解析失败: {e}"
      except (AnalyzerError, ScriptGenError) as e:
          return None, None, None, f"❌ {type(e).__name__}: {e}"
      except (TTSError, FFmpegNotFoundError) as e:
          # T10 完整覆盖,这里先 stub
          return None, None, None, f"❌ TTS 失败: {e}"
      except LLMError as e:
          return None, None, None, f"❌ LLM 调用失败: {e}"
      ```
    - **关键**:`e` 用 `str(e)` 或 `{e}`,**不**带 traceback / 不暴露 `repr(e)` 让 stacktrace 出现
    - import 修正:`from core.parser import ParserError, MinerUNotInstalledError`(或按 parser.py 实际导出)
  - **验收**:
    - `tests/test_web.py` 加 3 测试:
      - `test_generate_llm_config_error_friendly`:mock `pipeline.run` raise `LLMConfigError("missing key")` → error_md 含 "LLM 配置错误" + 不含 "Traceback"
      - `test_generate_parser_error_friendly`:mock raise `ParserError("bad file")` → error_md 含 "解析失败"
      - `test_generate_mineru_not_installed_hint`:mock raise `MinerUNotInstalledError("...")` → error_md 含 "pip install mineru"
    - `pytest tests/test_web.py` 通过
    - **手动**:`python web.py` → 故意把 .env 的 LLM API key 清空 → 上传文件生成 → 看到红色友好错误,无 Python traceback
  - **依赖**: T8
  - **角色**: developer
  - **Commit 建议**: `feat(web): 错误处理友好提示(无 stacktrace)`

- [x] **T10**: `--no-tts` 复选框 + TTS 失败旁路 `.script.json` 下载
  - **改哪些文件**:
    - `web.py`:补 `no_tts` 分支返回值 + TTS 失败 except 内推导 fallback path
  - **做什么**:
    - `generate(...)` 返回值:
      - `no_tts=True` 成功 → `(None, str(output_path), script_dict, "")`(audio=None, file=json 下载)
      - TTS 失败 → 在 except `(TTSError, FFmpegNotFoundError)` 块内:
        ```
        fallback = output_path.with_suffix(".script.json")
        if fallback.exists():
            return None, str(fallback), None, f"❌ TTS 失败: {e}<br/>📄 脚本已保存,可下载后单独合成"
        return None, None, None, f"❌ TTS 失败: {e}"
        ```
      - 注意 `fallback.exists()` 这一步依赖 T3 在 `pipeline.run` 内**先写 fallback 再 raise**;若发现 T3 没写,回 T3 修
    - no_tts 复选框 label 文案:"只生成脚本(不合成音频)"(EARS 16 + 决策 5)
  - **验收**:
    - `tests/test_web.py` 加 2 测试:
      - `test_generate_no_tts_returns_json_no_audio`:`no_tts=True`,mock pipeline yield events 含 ("tts", "skipped") + PipelineResult(tts_skipped=True) → 返回 (None, json_path, dict, "")
      - `test_generate_tts_error_with_fallback`:mock pipeline raise TTSError,提前 write fallback 文件到 tmp → 返回 (None, fallback_path, None, "❌ TTS 失败 ...")
    - `pytest tests/test_web.py` 通过
    - **手动**:
      - `python web.py` → 上传 demo_book.txt → 勾选 "只生成脚本" → 生成 → 无 Audio 播放器,有 JSON 折叠面板 + .json 下载 ✅
      - 故意让 TTS 失败(配置一个无效的 SILICONFLOW_API_KEY)→ 看到红字 + .script.json 下载链接
  - **依赖**: T9
  - **角色**: developer
  - **Commit 建议**: `feat(web): --no-tts 复选框 + TTS 失败 fallback 下载`

### D. 测试

- [x] **T11**: `tests/test_pipeline.py` — mock 五层验 generator
  - **改哪些文件**:
    - `tests/test_pipeline.py`(新增,~150 行)
  - **做什么**:
    - 8 个测试(对应 design 7.1 节列表),mock 五层模块入口:
      1. `test_run_yields_five_done_events_then_result`:mock 五层都返回 stub,断言 yield 顺序 parser→analyzer→router→script_gen→tts 各 1 done + 最后 PipelineResult
      2. `test_run_no_tts_skips_layer5_and_writes_json`:`request.no_tts=True` → tts.synthesize 0 次调用,output_path JSON 落盘有 sections 字段
      3. `test_run_explicit_skill_skips_router_decision`:`request.skill="philosopher"` → `style_router.route` 0 次调用,result.skill_used=="philosopher"
      4. `test_run_skill_auto_calls_router`:`request.skill="auto"` → `style_router.route` 被调用 1 次
      5. `test_run_propagates_parser_error`:mock parser.parse raise ParserError → 透传
      6. `test_run_propagates_llm_config_error`:mock LLM.__init__ raise LLMConfigError → 透传
      7. `test_run_tts_failure_writes_fallback_then_raises`:mock synthesize raise TTSError → `output_path.with_suffix(".script.json")` 文件存在 + TTSError 透传
      8. `test_run_passes_api_keys_to_llm_and_tts`:`request.llm_api_key="abc"` → `LLM(api_key="abc")` 被调用;`request.tts_api_key="def"` → `synthesize(api_key="def")` 被调用
    - mock 策略:用 `monkeypatch.setattr("core.pipeline.parse", ...)` 在 pipeline 模块 namespace 替换,而不在五层原始模块替换(避免和其他测试冲突)
  - **验收**:
    - `pytest tests/test_pipeline.py -v` 8/8 通过
    - `pytest` 全套通过
  - **依赖**: T3(测试目标)
  - **角色**: developer (+ tester 复审)
  - **Commit 建议**: `test(pipeline): 加 8 个 generator + 错误透传测试`

- [x] **T12**: `tests/test_web.py` 完整化 — 补全到 13 个测试
  - **改哪些文件**:
    - `tests/test_web.py`(扩展 T6/T7/T8/T9/T10 已加的 ~11 测试,补到 13)
  - **做什么**:
    - 补齐 design 7.1 节的覆盖面(T6-T10 已加的不再重复,补缺失的):
      - 已有(T6-T10 累计):missing_file / happy_path_with_tts / refresh_voices_edge / refresh_voices_cosyvoice / cosyvoice_without_key / progress_called / llm_config_error / parser_error / mineru_hint / no_tts_no_audio / tts_error_fallback ≈ 11 个
      - 还缺(本任务补):
        - `test_generate_rejects_unsupported_format`:上传 .epub → 错误含 "暂不支持"
        - `test_generate_rejects_oversized_file`:mock `Path.stat().st_size = 101*1024*1024` → 错误含 "100"
        - `test_generate_api_keys_strip_empty_to_none`:`llm_api_key="   "` / `tts_api_key=""` → 检查 PipelineRequest 收到的是 None(spy on pipeline.run)
    - 共 ~14 个,略多于 design 的 10,无需删多余的
  - **验收**:
    - `pytest tests/test_web.py -v` 全绿
    - `pytest` 全套 0 回归
    - 关键覆盖率检查(可选):`pytest tests/test_web.py --cov=web --cov-report=term-missing` 显示 `generate` / `build_ui` / `_refresh_voices` 都覆盖到
  - **依赖**: T10(T6-T10 的测试要先在那里加)
  - **角色**: developer + tester
  - **Commit 建议**: `test(web): 补全 generate handler 测试到 14 个`

### E. 收尾

- [x] **T13**: README.md 加 "Web UI 用法" 段
  - **改哪些文件**:
    - `README.md`:在 CLI 用法之后,新增 "## Web UI" 小节
  - **做什么**:
    - 内容大致(< 30 行):
      ```
      ## Web UI

      除命令行外,BookVoice 提供 Gradio Web UI 供非技术用户使用:

      python web.py                  # 启动后自动打开 http://127.0.0.1:7860
      python web.py --port 7861      # 改端口
      python web.py --no-browser     # 不自动打开浏览器

      浏览器内:
      - 拖拽上传 .pdf / .txt / .md / .docx(<= 100 MB)
      - 下拉切换 TTS provider / voice / LLM provider / skill
      - 滑块调 duration(15-60 分钟)
      - API key 填空回退 .env
      - 长任务进度条逐层推进,~2-3 分钟出 MP3
      ```
    - 段落紧跟 CLI 段之后,语气与现有 README 一致
  - **验收**:
    - `git diff README.md` 显示新增 Web UI 段
    - markdown 渲染无破损(在编辑器里预览一下)
    - `pytest` 不动
  - **依赖**: T12(确保 Web UI 真跑通)
  - **角色**: developer
  - **Commit 建议**: `docs(readme): 加 Web UI 用法段`

- [x] **T14**: 更新 `memory-bank/activeContext.md` + `progress.md`
  - **改哪些文件**:
    - `memory-bank/activeContext.md`
    - `memory-bank/progress.md`
  - **做什么**:
    - `activeContext.md`:
      - 顶部「当前阶段」改成 "Phase 2 第二个 feature(web-dashboard)完成" 或对应表述
      - 「现在在做什么」section 标 web-dashboard Done,列实测体验(进度条工作 / 浏览器 UI 流畅 / TTS provider 切换 voice 联动 OK)
      - 「下一步」候选刷新:web-dashboard 移除
      - 「重要的最近变更」加 2026-05-24 条目记录本 feature
    - `progress.md`:
      - 「路线图」表 Phase 2 状态行更新
      - 「已完成」加 `### web-dashboard 完成(2026-05-24)` 子段:列出 web.py / pipeline.py 文件清单 / 测试数(应该是 +21 即 8 pipeline + 13 web)/ 真实跑通体验描述
      - 「度量」表更新:文件数 +2(web.py + pipeline.py)+ test_pipeline.py + test_web.py + test_tts_providers_voices.py / 行数估算 / 测试总数(目标 ~220+)
    - **真实状态**:若 T6-T10 中有手动验收失败的点,如实记录到 known issues,不掩盖
  - **验收**:
    - `git diff memory-bank/` 两文件都更新
    - 数字与 `pytest --collect-only | grep -c "test_"` 对得上
  - **依赖**: T13
  - **角色**: 主对话
  - **Commit 建议**: `docs(memory): 更新 web-dashboard 完成状态`

- [x] **T15**: spec 三文件 Status 改为 Done
  - **改哪些文件**:
    - `specs/web-dashboard/requirements.md` 顶部 `Status: Approved` → `Status: Done`
    - `specs/web-dashboard/design.md` 顶部 `Status: Approved` → `Status: Done`
    - `specs/web-dashboard/tasks.md`(本文件)顶部 `Status: Draft` → `Status: Done`,把 15 个 task 全部勾上 [x],「当前进度」section 填实际状态
  - **做什么**:
    - 顶部 Status 字段三处替换
    - 本文件下方 task 清单 `- [ ]` 全部替换为 `- [x]`
    - 「当前进度」section 填:完成 T1-T15 / 阻塞无
    - 不删历史内容
  - **验收**:
    - `git diff specs/web-dashboard/` 三文件 Status 字段更新
    - 本文件 15 个 task 全 `[x]`
  - **依赖**: T14
  - **角色**: 主对话
  - **Commit 建议**: `docs(spec): web-dashboard 标记 Done`

---

## 当前进度

**完成**: T1-T15
**进行中**: 无
**阻塞**: 无

**关键里程碑**:
- ✅ T4 完成 → CLI 改为消费 `pipeline.run`,对外调用方式不变
- ✅ T10 完成 → Web UI 端到端可用,`--no-tts` 与 TTS fallback 路径都已落地
- ✅ T12 完成 → 测试套总数提升到 238(+1 live deselected),无回归
- ✅ T15 完成 → `web-dashboard` feature 与文档状态全部闭环

---

## 关联 commit

(完成时回填,与 tts-multi-provider/tasks.md 同格式)

---

## 给 design 阶段的反馈

实施 tasks 拆分时,以下几点 design.md 已写但开发时需特别留意,**不需要 design 改动**,记录供 developer 实施时参考:

### 反馈 1: `pipeline.run` 内 TTS 失败的 fallback 写盘时机

design 3.1 节注释段提到「TTS 失败的旁路保存怎么把路径传给上层」,最终选「上层根据 `output_path.with_suffix` 推导」。**实施时关键细节**:fallback 必须在 `pipeline.run` 内**先写文件再 raise**,否则 `web.py` 的 except 块里 `fallback.exists()` 判定为 False 会少给用户下载链接。T3 任务里已明确写出这一步,T10 任务的测试也覆盖了。**不需要 design 修改**。

### 反馈 2: cli.py 重构后 stdout 字符串级一致性

design 4.3 节强调"对外行为完全相同"。**实施时**:T4 验收必须**字符串级**对比 P1 跑过的 stdout 头部 20 行(头部信息 + 5 个 layer 的 label 字符串 + 完成行)。任何细微差异(如 `[5/5] TTS ...` vs `[5/5] TTS...`)都可能让用户感知到"被偷偷改了"。**不需要 design 修改,执行时仔细对照即可**。

### 反馈 3: gr.Progress 与 generator 在 Gradio 5.x 的实际行为

design 决策 1 引用 Gradio 5.x 官方文档说 sync generator + gr.Progress 是推荐路径,但 T8 是本 feature 中最 tricky 的任务(Progress 注入参数 + 在 for 循环内 update + show_progress="full" 三者协作)。**实施时**:T8 完成后必须**手动**在浏览器观察进度条逐层推进,若进度条不动或被 SSE 中断,可能需要回 design 决策 1 重新评估(异步 / 线程方案)。但这是低概率风险,文档证据充分。**不需要 design 预先修改,留作 T8 实施反馈点**。

### 反馈 4: `_write_script_json` 抽到 pipeline.py 后 cli.py 是否需保留

design 没明说。T3 把 cli.py 的 `_write_script_json` 搬到 `core/pipeline.py`(作为顶层私有函数)。**T4 实施时**:cli.py 内 `--no-tts` 分支由 pipeline 自己写 JSON(request.no_tts=True 走 pipeline.run 第 6 步),cli.py 不需要再自己写。如果想保留向后兼容(外部脚本 `from cli import _write_script_json`),可在 cli.py 内 `from core.pipeline import _write_script_json` 再 re-export。**开发者自行权衡,不需要 design 决策**。

### 反馈 5: T8 的 Progress mock 测试有点弯绕

`gr.Progress` 的实例化与注入在 Gradio 内部由框架完成。T12 / T8 的 progress mock 测试需要直接给 `generate(progress=Mock())` 传一个普通 Mock 对象替代 default。**实施时**:确认 `generate(...)` 函数签名里 `progress: gr.Progress = gr.Progress()` 这种 default 写法在测试中可被 `generate(progress=Mock())` 覆盖。若 Gradio 在调用时强制重新构造,可能需要把 Progress 参数提取为模块级 default(`_default_progress = lambda: gr.Progress()`)。**留作 T8 实施反馈点**。
