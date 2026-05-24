"""Layer 5: TTS Engine - 音频合成(顶层抽象 + 多 provider)。

Script → MP3 文件

工作流(对应 design 第 4.1 节序列图):
  1. 解析 provider(CLI 参数 > BOOKVOICE_TTS_PROVIDER env > DEFAULT_PROVIDER)
  2. 解析 voice / api_key / base_url(显式参数 > env > provider 默认)
  3. cosyvoice 无 SILICONFLOW_API_KEY 时:
     - 隐式默认场景 → 静默 fallback edge,stderr 打 warning
     - 显式指定场景 → 抛 TTSConfigError
  4. 工厂构造 provider 实例(EdgeProvider / CosyVoiceProvider)
  5. 临时目录内逐段 retry 调用 `provider.synthesize_section`,落 tmp MP3
  6. pydub 加 pause_before/after 静音 → 串联 → 导出最终 MP3

业务侧只 import 本模块,不直接 import `edge_tts` / `openai`(给 TTS 用)— AGENTS.md 5.3。
新增 provider 只改 `core/tts_providers/`,本模块按 `cfg.protocol` 自动分派。

ADR 关联:0003(Edge-TTS for MVP)/ 0005(Edge-TTS GPL 不传染)/ 0007(多 provider)。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from core.schemas import Script
from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS, TTSProviderConfig
from core.tts_providers.base import (
    FFmpegNotFoundError,
    TTSConfigError,
    TTSError,
    TTSProvider,
    get_retryable_exceptions,
)
from core.tts_providers.cosyvoice import CosyVoiceProvider
from core.tts_providers.edge import EdgeProvider

# 向后兼容:cli.py / dryrun.py / 既有测试可能 `from core.tts_engine import DEFAULT_VOICE`
# 显式取 edge 的默认 voice(P1 行为不变)。注意 cli.py 在 T7 会改为不传默认 voice,
# 但本常量仍保留以满足 EARS 14 的「业务代码 0 改动」契约。
DEFAULT_VOICE = PROVIDERS["edge"].default_voice

# re-export 异常类型以保持 `from core.tts_engine import TTSError` 等向后兼容 import
__all__ = [
    "DEFAULT_VOICE",
    "FFmpegNotFoundError",
    "TTSConfigError",
    "TTSError",
    "synthesize",
]


# ---------------------------------------------------------------------------
# 配置解析(全部 module-level,便于测试)
# ---------------------------------------------------------------------------

def _resolve_provider(explicit: str | None) -> tuple[str, bool]:
    """返回 `(provider_name, was_explicit)`。

    was_explicit 决定无 key 时报错还是静默 fallback:
    - 显式(CLI 参数 / env BOOKVOICE_TTS_PROVIDER): True
    - 内置默认(DEFAULT_PROVIDER): False
    """
    if explicit:
        return explicit, True
    env_provider = os.getenv("BOOKVOICE_TTS_PROVIDER")
    if env_provider:
        return env_provider, True
    return DEFAULT_PROVIDER, False


def _resolve_voice(cfg: TTSProviderConfig, explicit: str | None) -> str:
    return explicit if explicit else cfg.default_voice


def _resolve_api_key(cfg: TTSProviderConfig, explicit: str | None) -> str | None:
    if explicit:
        return explicit
    if cfg.api_key_env:
        return os.getenv(cfg.api_key_env)
    return None  # edge 不需要 key


def _resolve_base_url(
    cfg: TTSProviderConfig, explicit: str | None
) -> str | None:
    if explicit is not None:
        return explicit
    if cfg.base_url_env:
        env_url = os.getenv(cfg.base_url_env)
        if env_url:
            return env_url
    return cfg.base_url


def _maybe_fallback_to_edge(
    name: str,
    was_explicit: bool,
    cfg: TTSProviderConfig,
    api_key: str | None,
) -> tuple[str, TTSProviderConfig]:
    """处理 cosyvoice 无 key 的两种走法:显式报错 / 默认 fallback edge。

    其他情况(edge / cosyvoice 有 key / 其他不需 key 的 provider)原样返回。
    """
    if not cfg.needs_api_key or api_key:
        return name, cfg

    if was_explicit:
        raise TTSConfigError(
            f"Provider {name!r} 需要 {cfg.api_key_env}。"
            "请在 .env 设置或访问 https://siliconflow.cn 注册获取。"
        )

    sys.stderr.write(
        f"[警告] 未设置 {cfg.api_key_env},默认 {name} 已 fallback 到 edge。"
        "如需升级 TTS 质量,请到 https://siliconflow.cn 注册获取 key 并写入 .env。\n"
    )
    return "edge", PROVIDERS["edge"]


def _build_provider(
    name: str,
    *,
    api_key: str | None,
    base_url: str | None,
    timeout_sec: float,
) -> TTSProvider:
    """按 `cfg.protocol` 分派构造具体 Provider 实例。"""
    cfg = PROVIDERS[name]
    if cfg.protocol == "edge":
        return EdgeProvider()
    # openai_compat
    assert api_key is not None, "openai_compat provider 到达此处时 api_key 必非 None"
    assert base_url is not None
    assert cfg.default_model is not None
    return CosyVoiceProvider(
        api_key=api_key,
        base_url=base_url,
        model=cfg.default_model,
        timeout_sec=timeout_sec,
    )


# ---------------------------------------------------------------------------
# 顶层入口
# ---------------------------------------------------------------------------

def synthesize(
    script: Script,
    output_path: Path,
    *,
    provider: str | None = None,
    voice: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    max_retries: int = 3,
    timeout_sec: float = 120.0,
) -> Path:
    """把 Script 合成为单个 MP3 文件。

    Provider 优先级:
        provider 参数 > BOOKVOICE_TTS_PROVIDER env > DEFAULT_PROVIDER ("cosyvoice")

    Voice 优先级:
        voice 参数 > PROVIDERS[provider].default_voice

    若 provider 解析为 cosyvoice 但 SILICONFLOW_API_KEY 缺失:
      - **隐式默认**(未传 provider 参数也未设 env): fallback 到 edge,stderr 打 warning
      - **显式指定**(provider 参数 = "cosyvoice" 或 env = "cosyvoice"): 抛 TTSConfigError

    Args:
        script: Script Generator 输出(含 sections + pause 信息)
        output_path: MP3 文件落盘位置(若父目录不存在会创建)
        provider: 可选,显式选 provider 名("edge" / "cosyvoice")
        voice: 可选,显式 voice ID,**不做跨 provider 翻译**
        api_key: 可选,显式 API key(测试 / 程序化场景使用)
        base_url: 可选,显式 base_url override
        max_retries: 单段失败的重试次数(默认 3,1s→4s→16s 退避)
        timeout_sec: 单次 SDK 调用 timeout

    Returns:
        实际写入的 output_path(同传入)

    Raises:
        TTSConfigError: 未知 provider / 显式指定 cosyvoice 但缺 key
        TTSError: 空 sections / 单段重试 3 次仍失败
        FFmpegNotFoundError: pydub 找不到 ffmpeg
    """
    name, was_explicit = _resolve_provider(provider)
    if name not in PROVIDERS:
        raise TTSConfigError(
            f"未知 provider {name!r},支持: {sorted(PROVIDERS.keys())}"
        )

    cfg = PROVIDERS[name]
    key = _resolve_api_key(cfg, api_key)
    url = _resolve_base_url(cfg, base_url)

    # 可能触发 fallback / 报错;之后 name / cfg 反映最终选用 provider
    name, cfg = _maybe_fallback_to_edge(name, was_explicit, cfg, key)
    # fallback 后 voice / key / url 都需要按新 cfg 重新解析
    voice_resolved = _resolve_voice(cfg, voice)
    if cfg is not PROVIDERS[name]:
        # 防御性,保持 cfg 与 name 一致
        cfg = PROVIDERS[name]
    key = _resolve_api_key(cfg, api_key)
    url = _resolve_base_url(cfg, base_url)

    if not script.sections:
        raise TTSError("Script.sections 为空,无可合成内容")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    provider_impl = _build_provider(
        name, api_key=key, base_url=url, timeout_sec=timeout_sec
    )
    retryable = get_retryable_exceptions(cfg.protocol)

    # 延迟 import:pydub import 时不强制 ffmpeg 在 PATH,但 from_mp3/export 会
    try:
        from pydub import AudioSegment
    except ImportError as e:
        raise TTSError(f"pydub 未安装或 import 失败: {e}") from e

    with tempfile.TemporaryDirectory(prefix="bookvoice_tts_") as tmp_dir:
        tmp = Path(tmp_dir)
        combined = AudioSegment.empty()

        for section in script.sections:
            tmp_file = tmp / f"section_{section.id:02d}.mp3"

            try:
                _synthesize_with_retry(
                    provider_impl,
                    section.text,
                    voice_resolved,
                    tmp_file,
                    max_retries=max_retries,
                    retryable_excs=retryable,
                )
            except FileNotFoundError as e:
                raise FFmpegNotFoundError(
                    "pydub 找不到 ffmpeg。请安装 ffmpeg 并加入 PATH:"
                    " https://www.gyan.dev/ffmpeg/builds/ (Windows)"
                    " / brew install ffmpeg (Mac) / apt install ffmpeg (Linux)"
                ) from e
            except (TTSError, TTSConfigError):
                # 已是业务异常(例如 fallback 后段内重新解析触发),不重复包装
                raise
            except Exception as e:
                raise TTSError(
                    f"第 {section.id} 段 ({section.title!r}) 合成失败 "
                    f"[provider={name}]: {e}"
                ) from e

            try:
                section_audio = AudioSegment.from_mp3(str(tmp_file))
            except FileNotFoundError as e:
                raise FFmpegNotFoundError(
                    "pydub 找不到 ffmpeg。请安装 ffmpeg 并加入 PATH。"
                ) from e

            if section.pause_before_ms > 0:
                combined += AudioSegment.silent(duration=section.pause_before_ms)
            combined += section_audio
            if section.pause_after_ms > 0:
                combined += AudioSegment.silent(duration=section.pause_after_ms)

        try:
            combined.export(str(output_path), format="mp3")
        except FileNotFoundError as e:
            raise FFmpegNotFoundError(
                "导出 MP3 需要 ffmpeg。请安装 ffmpeg 并加入 PATH。"
            ) from e

    return output_path


# ---------------------------------------------------------------------------
# 单段 retry 包装(与 core/llm.py::chat 同构)
# ---------------------------------------------------------------------------

def _synthesize_with_retry(
    provider: TTSProvider,
    text: str,
    voice: str,
    output_file: Path,
    *,
    max_retries: int,
    retryable_excs: tuple[type[BaseException], ...],
) -> None:
    """用 tenacity 包装 `provider.synthesize_section` 单段调用。

    与 `core/llm.py` 一致:仅对 protocol 对应的瞬时异常重试,
    其他异常立即冒泡(由 `synthesize` 顶层负责包装含段号 / provider 名的 TTSError)。
    """
    def _call() -> None:
        provider.synthesize_section(text, voice, output_file)

    if not retryable_excs:
        _call()
        return

    retried = retry(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1, min=1, max=16),
        retry=retry_if_exception_type(retryable_excs),
        reraise=True,
    )(_call)
    retried()
