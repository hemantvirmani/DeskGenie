# DeskGenie 🧞‍♂️

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![React](https://img.shields.io/badge/React-18+-61DAFB.svg)](https://reactjs.org/)

**DeskGenie** lets you control your desktop through plain English — rename files, manipulate PDFs, convert images, extract audio, search the web, and run Python code, all from a single chat interface.

Under the hood: a LangGraph agent with multi-model support (DeepSeek, Gemini and others through OpenRouter, plus Ollama), 25+ tools, and MCP server integration.

> Started as a hobbyist project to learn agentic AI in practice. Now a tool I actually use daily and where I prototype ideas before writing about them.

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

### See what the agent did (Phoenix)

[Phoenix](https://arize.com/phoenix/) is a free viewer that runs on your own PC and shows every model and tool call, with timings and tokens.

```powershell
# Install once (needs uv)
uv tool install --python 3.12 arize-phoenix

# Start before DeskGenie and keep the terminal open
$env:PHOENIX_TELEMETRY_ENABLED="false"; phoenix serve
```

Set `observability.phoenix.endpoint` to `http://127.0.0.1:6006` in `config.json`, start DeskGenie, then open that address in a browser. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md#tracing) for details.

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

- [ ] Scheduler — event-based triggers (`"trigger": "event", "event": "chat.completed"`) so jobs can fire after agent events, not just on a clock
- [ ] Add support for Multiple Subagents
- [ ] Better eval via LangFuse or whatever else
- [ ] Scheduler — guard against accidental removal of built-in system jobs (e.g. `semantic_distillation`) from `config.json`
- [ ] Skills — reusable named workflows the agent can invoke by name (e.g. "morning briefing", "weekly cleanup")
- [P] LiteLLM for enhanced routing to different providers
- [P] Memory — incremental distillation output: instead of rewriting the full `semantic_memory.md` on every run, patch only the facts that changed so the file accumulates without bloat
- [P] Increase the test coverage to 90% (As of 5/25/2026, it is 86% excluding any unviable files. see later for more details).
- [x] Better icon for DeskGenie
- [x] Rework LLMs structure in the factory model so that fallback and switch becomes very easy. This will push away the need for LiteLLM.
- [x] Memory — episodic pruning strategy (oldest distilled episodes evicted daily at 3am; max 120 episodes, configurable via `memory.episodic.maxEpisodes`)
- [X] Add integration tests for the desktop exe and a unit test suite covering key/important cases
- [x] Remove old CLI path and run everything via new desktop app path
- [x] Scheduled tasks — APScheduler-backed job runner driven by `config.json` (interval + cron triggers, fixed action registry)
- [x] Memory — semantic distillation at regular intervals instead of every N steps only. If its happening at regular intervals, we can increase N.
- [x] Memory — precise distillation input: store `last_distilled_at` timestamp in `distillation_state.json` and query ChromaDB with `timestamp > last_distilled_at` so only genuinely new episodes are fed to the LLM, replacing the current imprecise N×2 window
- [x] Memory — short-term (current session)
- [x] Memory — episodic cross-session recall (ChromaDB)
- [x] Memory — semantic layer: distilled user facts injected into every prompt (Phase 3)
- [x] Smoke tests for the desktop exe (CI) — basic import/startup check
- [x] MCP server support (Home Assistant integrated)
- [x] Multi-model LLM support (Gemini, Claude and others through OpenRouter, local models through Ollama)
- [x] Windows desktop app (exe)
- [x] CI/CD with automatic GitHub Releases

---

## Contributing

Issues and PRs are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

Provided as-is for educational and hobbyist use. Always back up important files before running file manipulation tools.
