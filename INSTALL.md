# DeskGenie — Installation (Windows)

## Quick start

1. Extract this zip anywhere on your PC
2. Rename `config.json.example` to `config.json` and open it
3. Set `llm.activeProvider` and add your API key for that provider (see table below)
4. Run `DeskGenie.exe`

| Provider | Where to get a key |
| -------- | ------------------ |
| `google` (default) | [Google AI Studio](https://aistudio.google.com) — free tier available |
| `anthropic` | [Anthropic Console](https://console.anthropic.com) |
| `ollama` | No key needed — run [Ollama](https://ollama.com) locally |
| `huggingface` | [HuggingFace Settings](https://huggingface.co/settings/tokens) |

> **Tip:** You can also place `config.json` at `%LOCALAPPDATA%\DeskGenie\config.json` to keep it separate from the app folder. If both exist, the `%LOCALAPPDATA%` one takes priority.

## Optional system dependencies

Only needed for specific features:

| Dependency | Feature | Install |
| ---------- | ------- | ------- |
| [FFmpeg](https://ffmpeg.org/) | Audio/video extraction and compression | `choco install ffmpeg` or download from ffmpeg.org |
| [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) | OCR (extract text from images/scans) | Windows installer linked above; also set `TESSDATA_PREFIX` in env |

## Full documentation

See the [User Guide](https://github.com/hemantvirmani/DeskGenie/blob/main/docs/USER_GUIDE.md) for all features, running modes, and troubleshooting.
