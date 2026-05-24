"""BookVoice 核心五层 Pipeline。

Layer 1: parser        - 文件解析  (P1-3)
Layer 2: analyzer      - 书籍分析  (P1-5)
Layer 3: style_router  - 风格路由  (P1-6)
Layer 4: script_gen    - 脚本生成  (P1-6)
Layer 5: tts_engine    - 音频合成  (P1-7)

辅助模块:
  llm.py      - LLM 抽象层 (P1-4)
  schemas.py  - 跨层数据契约 (本批次实现骨架)
"""
