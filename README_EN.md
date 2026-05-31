# BookVoice · AI Book-to-Audio Deep Reading System

> Not just "reading" but "decoding" — Upload any book, auto-select interpretation style, generate deep reading script, synthesize Chinese audio.

**BookVoice** transforms a book into a 15-60 minute **deep reading audio** (similar to Blinkist/GetAbstract), rather than simply using TTS to read the text aloud. The system automatically identifies the book type (fiction/business/self-help/philosophy/history/science), selects the appropriate interpretation style (Storyteller/Analyst/Teacher/Philosopher/Narrator), generates structured scripts, and finally synthesizes Chinese audio using providers like CosyVoice or Edge-TTS.

---

[中文文档](./README.md)

---

## Project Status

- ✅ **Current Phase**: Phase 1 MVP completed; Phase 2 delivered `P2-TTS-1` (multi-provider TTS) and `P2-UI-1` (Gradio Web Dashboard)
- 📦 **Framework**: [aitk](../aitk/) v1
- 🎯 **Available**: `python cli.py -i book.txt -o output.mp3 --tts-provider edge` or `python web.py`
- ⏸️ **Blocked**: `cosyvoice` live demo requires user to provide `SILICONFLOW_API_KEY`

## Core Architecture (5-Layer Pipeline)

```
PDF/EPUB/TXT → [Parser] → [Analyzer] → [Style Router] → [Script Generator] → [TTS Engine] → MP3 + SRT
                  ↓            ↓              ↓                   ↓                ↓
              MinerU      DeepSeek/      5 SKILLs          DeepSeek          CosyVoice /
                          GLM/Claude    auto-routing      script gen        Edge-TTS
```

## Five Interpretation SKILLs

| SKILL | Best For | Logic | Voice Style |
|---|---|---|---|
| **Storyteller** | Fiction / Literature | Plot → Characters → Themes → Quotes | Emotional |
| **Analyst** | Business / Management / Science | Arguments → Frameworks → Cases → Advice | Clear & Strong |
| **Teacher** | Self-help / Technical / How-to | Concepts → Steps → Examples → Emphasis | Progressive |
| **Philosopher** | Philosophy / Psychology | Essence → Comparison → Reflection → Mapping | Deep & Calm |
| **Narrator** | History / Biography | Background → Figures → Turning Points → Significance | Narrative |

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Create .env from .env.example, fill in your LLM key
#    For CosyVoice demo, also add SILICONFLOW_API_KEY

# 3. CLI: Generate audio
python cli.py -i tests/fixtures/demo_book.txt -o output/demo.mp3 --tts-provider edge

# 4. Generate script only (JSON)
python cli.py -i tests/fixtures/demo_book.txt -o output/demo.json --no-tts
```

## Web UI

BookVoice also provides a FastAPI Web Dashboard:

```bash
python web.py
python web.py --port 8001
python web.py --no-browser
```

Opens `http://127.0.0.1:8000` by default.

Features:

- Upload `.pdf` / `.txt` / `.md` / `.markdown` / `.docx` (≤ 100 MB)
- Switch `TTS provider / voice / LLM provider / skill`
- Adjust `duration` (15-60 minutes)
- Fill LLM / TTS API key temporarily; falls back to `.env` if empty
- View 5-layer pipeline progress, preview or download MP3 / Script JSON

## Project Structure

```
bookvoice/
├── AGENTS.md                 Project conventions
├── CLAUDE.md                 Minimal reference layer
├── README.md                 Chinese documentation
├── README_EN.md              English documentation
├── cli.py                    CLI entry
├── web.py                    FastAPI Web UI entry
├── core/                     5-layer Pipeline + abstractions
├── skills/                   5 SKILL metadata
├── prompts/                  Prompt templates
├── tests/                    Unit / CLI / Web / Integration tests
├── specs/                    Feature specifications
├── decisions/                Architecture Decision Records
├── memory-bank/              Project persistent state
├── docs/
│   └── legacy/               Original requirements archive
└── .claude/                  Agent / command / template configs
```

## Key Decisions

| Dimension | Choice | Reason |
|---|---|---|
| **LLM** | DeepSeek (primary) + GLM-4-Flash (backup) + Claude (premium) | Free / Near-free, high Chinese quality |
| **PDF Parsing** | MinerU | Chinese layout + scanned doc support, Apache-2.0 |
| **TTS** | CosyVoice + Edge-TTS | Default CosyVoice, auto-fallback to Edge without key |
| **Web UI** | FastAPI + Static HTML | Lightweight, fast, Apache-2.0 compatible |
| **License** | MIT (project) + all Apache/MIT dependencies | Commercial-friendly, no AGPL |
| **Language** | Chinese (code identifiers in English) | User constraint |

See `decisions/` for details.

## License

MIT
