# DeskGenie 🧞‍♂️

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![React](https://img.shields.io/badge/React-18+-61DAFB.svg)](https://reactjs.org/)

**DeskGenie** lets you control your desktop through plain English — rename files, manipulate PDFs, convert images, extract audio, search the web, and run Python code, all from a single chat interface.

Under the hood: a LangGraph agent with multi-model support (DeepSeek, Gemini and others through OpenRouter, plus Ollama), 25+ tools, and MCP server integration.

> Started as a hobbyist project to learn agentic AI in practice. Now a tool I actually use daily and where I prototype ideas before writing about them.

---

## Features

Ask in plain English, and DeskGenie does the work on your computer.

| | Try asking |
| --- | --- |
| 📄 **PDFs** | "Extract the last 3 pages of report.pdf and save them as summary.pdf" |
| 🖼️ **Images** | "Convert all HEIC photos in iPhone_Backup to JPG" |
| 📁 **Files** | "Find duplicate files in my Documents folder" |
| 📊 **Data** | "What is the total for the West region in sales.csv?" |
| 🎬 **Audio and video** | "Extract the audio from interview.mp4 as MP3" |
| 🔎 **Research** | "Summarize this YouTube video: (link)" |
| 🏠 **Connected apps** | "Turn off the living room lights" (needs the Home Assistant MCP server) |

DeskGenie also remembers your preferences across chats, runs tasks on a schedule, and works with cloud or local models.

See the [User Guide](docs/USER_GUIDE.md) for everything it can do.

---

## Quick Start

```bash
git clone https://github.com/hemantvirmani/DeskGenie.git
cd DeskGenie

# Linux / macOS
chmod +x setup.sh && ./setup.sh

# Windows (Git Bash)
bash setup.sh
```

The setup script creates a virtual environment, installs all dependencies, and places a `config.json` template at the platform config path.

Add your API key to `config.json`, then run:

```bash
source .venv/bin/activate   # Windows: .venv\Scripts\activate
python deskgenie.py
```

See [docs/USER_GUIDE.md](docs/USER_GUIDE.md) for Windows exe download, running modes, and what you can ask it.

---

## For Developers

### Manual setup (without setup.sh)

```bash
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

Copy `config.json.example` to the platform config path and fill in your values.

### Daily use on the same machine as development

The exe (GUI mode) and the dev server use different ports and don't interfere with each other.

**Daily driver** — keep `DeskGenie.exe` running in the system tray as normal.

**Dev server** — run alongside the exe in a separate terminal:

```bash
# Terminal 1 — backend (port 8000)
python deskgenie.py --server

# Terminal 2 — frontend with hot reload (port 5173, proxies to 8000)
cd frontend && npm run dev
# Open http://localhost:5173
```

Both read from the same `%LOCALAPPDATA%\DeskGenie\config.json` — API keys, aliases, memory, and chat history are shared.

### Build the Windows exe

```bash
python windows/build.py
# Output: dist/windows/DeskGenie/DeskGenie.exe
```

### CI / CD

Two GitHub Actions workflows run automatically:

- **`ci.yml`** — on every push/PR to `main`: compile check, unit + integration tests, coverage upload to Codecov, frontend build
- **`release.yml`** — on `v*` tags: full Windows build, smoke test, draft GitHub Release

To release:

```bash
git tag v1.2.0
git push origin v1.2.0
# Then review and publish the draft release on GitHub
```

### Multi-model architecture

| Role | Default model | Config key |
| ---- | ------------- | ---------- |
| Agent (reasoning + tools) | DeepSeek V4.1 Flash (backup: Gemini 3.8 Flash) | `inference.roles.agent` |
| Advisor (escalation for hard problems) | Gemini 4 Neon | `inference.roles.advisor` |
| Vision (images, video, YouTube) | Gemini 3.8 Flash | `inference.roles.vision` |

Models run through [OpenRouter](https://openrouter.ai) by default, so one API key covers all three roles. Each role can use a different model; YouTube questions need a Gemini model.

### Project structure

```
DeskGenie/
├── app/                    # FastAPI backend
├── agents/                 # LangGraph agent
├── tools/
│   ├── core/files.py       # File-ops logic (shared)
│   ├── desktop_tools.py    # Agent tool definitions
│   ├── custom_tools.py     # Web, search, Python execution
│   └── mcp_tools.py        # MCP server loader
├── mcp_servers/
│   └── file_ops_server.py  # Standalone MCP server (optional)
├── windows/                # Windows native app (PyInstaller)
├── frontend/               # React + Tailwind UI
├── utils/
│   ├── memory/             # Episodic memory (ChromaDB) + MemoryManager
│   └── ...                 # Logging, config, storage helpers
├── resources/              # Strings, system prompt
├── docs/                   # Extended documentation
└── config.json.example     # Full config reference
```

---

## Documentation

| Doc | Contents |
| --- | -------- |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Windows exe download, running modes, what you can ask, system dependencies, FAQ |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | All `config.json` settings, memory config, tracing, folder aliases, MCP servers, scheduled tasks |
| [docs/TESTING.md](docs/TESTING.md) | Test commands, coverage omit list, when tests run automatically |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | High-level architecture diagram and component descriptions |
| [docs/MEMORY_ARCHITECTURE.md](docs/MEMORY_ARCHITECTURE.md) | Memory system design, data flow, guardrails |
| [docs/LANGSMITH_MIGRATION.md](docs/LANGSMITH_MIGRATION.md) | Planned migration from Langfuse to LangSmith + eval learning path |
| [docs/LITELLM_MIGRATION.md](docs/LITELLM_MIGRATION.md) | LiteLLM evaluation — parked (May 2026) |
| [docs/MULTI_AGENT_PLAN.md](docs/MULTI_AGENT_PLAN.md) | Future multi-agent architecture plan |

---

## Roadmap

**Safety and reliability**

- [ ] Ask for confirmation before deleting or overwriting files
- [ ] Scheduler — guard against accidental removal of built-in system jobs (e.g. `semantic_distillation`) from `config.json`

**Everyday tools**

- [ ] Move, copy and delete files (to the Recycle Bin), and search for files by name or content
- [ ] Read Word files and long PDFs; create Word and Excel files
- [ ] Open files, apps and links; read and write the clipboard
- [ ] Reminders and desktop notifications
- [ ] Email and calendar through MCP servers
- [ ] Trim the tool list by merging overlapping tools and removing unused ones

**Assistant**

- [ ] Show the results of scheduled tasks in the app
- [ ] Scheduler — event-based triggers (`"trigger": "event", "event": "chat.completed"`) so jobs can fire after agent events, not just on a clock
- [ ] Skills — reusable named workflows the agent can invoke by name (e.g. "morning briefing", "weekly cleanup")
- [ ] Multiple subagents (see the [plan](docs/MULTI_AGENT_PLAN.md))
- [ ] Better evals — more benchmark tasks, with results tracked over time

**Parked**

- [ ] Memory — incremental distillation output: instead of rewriting the full `semantic_memory.md` on every run, patch only the facts that changed so the file accumulates without bloat

---

## Contributing

Issues and PRs are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

Provided as-is for educational and hobbyist use. Always back up important files before running file manipulation tools.
