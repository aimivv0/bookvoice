"""TTS Provider 子包 — 抽象层 + 各家具体实现。

职责:
- 注册可用 provider(`PROVIDERS` 表,T2 填充)
- 定义 `TTSProvider` Protocol 契约与异常体系(T3 在 `base.py`)
- 具体 provider 实现:`edge.py`(T4)、`cosyvoice.py`(T5)

业务侧只 import `core.tts_engine`,**不直接 import 本子包内符号**(AGENTS.md 5.3)。
"""
