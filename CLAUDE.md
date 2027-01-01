# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

### Backend

```bash
# Activate virtual environment (Windows)
.venv\Scripts\activate

# Run a single query (CLI)
python deskgenie.py --query "your query here"

# Check all Python files compile
python -m compileall . -q
```

### Frontend

```bash
cd frontend
npm install       # install deps
npm run dev       # dev server (port 5173), shown in the app window with DESKGENIE_PAGE, see below
npm run build     # production build → frontend/dist
```

### Desktop App (dev)

```bash
# GUI mode — native window with system tray
python deskgenie.py

# CLI mode — query via desktop entry point
python deskgenie.py --query "your query here"

# Enable DevTools (Edge inspector alongside the window)
DESKGENIE_DEBUG=1 python deskgenie.py

# Show the page of `npm run dev` in the window, to see frontend changes at once
DESKGENIE_PAGE=http://localhost:5173 python deskgenie.py
```

### Production Build (exe)

```bash
# Builds frontend + packages everything into dist/windows/DeskGenie/DeskGenie.exe
python windows/build.py
```

## Architecture

DeskGenie is a desktop AI assistant. The user sends natural language commands via a React UI or CLI. A LangGraph agent, using DeepSeek through OpenRouter by default, processes the request using 25+ tools (file ops, PDF, images, media, web search, HTTP requests, Python execution), streaming logs back to the UI in real time.

```
React UI / CLI
    ↓
GenieApi (app/genie_api.py)  ←  called directly by the page through pywebview, no web server
    ↓
DeskGenieAgent (agents/agents.py)
    ↓
LangGraphAgent (agents/langgraphagent.py)  ←  OpenRouter (DeepSeek, Gemini, ...)
    ↓
Tools (tools/desktop_tools.py, tools/custom_tools.py)
```

### Key flows

- **Chat**: the page calls `api.send_message()` (`frontend/src/api.js`), which returns the answer and the files it names. pywebview runs each call in its own thread. Meanwhile, Python sends logs and yes/no questions to `window.onDeskGenieEvent`. The page sends one message at a time and queues the rest (`frontend/src/useRequests.js`).
- **Stop**: `api.stop_message()` sets the request's `StopSwitch` (`utils/stopping.py`). The agent and every tool call `check_stopped()` before they do anything, and `on_stop()` ends a running Python process.
- **Agent loop**: LangGraphAgent builds a LangGraph state machine. State tracks `question`, `messages`, `answer`, `step_count`, `file_name`. Max 25 steps per iteration, recursion limit 100.

### Important files

| File | Purpose |
|------|---------|
| `app/genie_api.py` | `GenieApi`: every function the page can call, and the background work |
| `app/config.py` | Internal engine constants (timeouts, retry, limits, ports) |
| `agents/langgraphagent.py` | Core LangGraph agent |
| `agents/llm_factory.py` | Builds every LLM client from `config.json` (`build_chat_model`) |
| `agents/agents.py` | `DeskGenieAgent` wrapper — the single public interface |
| `tools/desktop_tools.py` | PDF, image, file, document, media tools |
| `tools/custom_tools.py` | Web search, Wikipedia, ArXiv, YouTube, HTTP requests, Python execution, advisor |
| `utils/stopping.py` | Lets the user stop a running request |
| `utils/log_streamer.py` | `LogStreamer` (UI) and `ConsoleLogger` (CLI) |
| `utils/chat_storage.py` | JSON chat persistence (platform-specific dirs) |
| `resources/ui_strings.py` | All backend-facing strings (no hardcoding) |
| `frontend/src/uiStrings.js` | All frontend-facing strings (no hardcoding) |
| `resources/system_prompt.py` | Agent system prompt |
| `deskgenie.py` | Desktop app entry point (GUI + CLI modes) |
| `windows/single_instance.py` | Sentinel socket for single-instance enforcement |
| `windows/tray.py` | System tray icon (pystray) |
| `windows/icon.py` | Runtime icon generation (Pillow, no external file) |
| `windows/desktop.spec` | PyInstaller build spec |
| `windows/build.py` | One-command production build (frontend + exe) |

## Coding Conventions (from `.clinerules`)

- **No hardcoded strings** — all user-facing strings go in `resources/ui_strings.py` (backend) or `frontend/src/uiStrings.js` / `frontend/src/consoleStrings.js` (frontend).
- All function signatures must have **type hints** (`Optional[]`, `List[]`, `Dict[]`, `Tuple[]`).
- Private methods prefixed with `_underscore`. Constants in `UPPER_SNAKE_CASE`. Classes in `PascalCase`.
- Public functions get Google-style docstrings (Args, Returns, Raises). Private functions get a one-liner.
- All agents implement the `__call__(question, file_name)` interface.
- Internal engine constants (timeouts, retry limits, ports) live in `app/config.py`. User-facing settings (LLM provider/keys, MCP servers, agent tuning, observability) live in `config.json`.

## Configuration

All user-facing settings live in `config.json` (platform config dir — Windows: `%LOCALAPPDATA%\DeskGenie\config.json`). See `config.json.example` at the repo root for the full schema. Key sections:

- `inference` — `roles` (which LLM each job uses, with temperature and fallbacks) and `llms` (type, API key, model)
- `mcpServers` — MCP server definitions (same schema as Claude Code `settings.json`)
- `agent` — maxSteps, maxRetries, search result limits
- `observability.langfuse` — Langfuse tracing keys
- `logging.level` — Python log level (DEBUG/INFO/WARNING/ERROR)
- `folder_aliases` — short names resolved in natural language commands
- `preferences` — default output dir, image quality, PDF DPI

## Multi-Model Architecture

Each kind of work has a role in `config.json` → `inference.roles`, and each role names an entry in `inference.llms`:

- **`agent`** — reasoning and tool use. Memory distillation uses its primary model too.
- **`vision`** — image analysis and questions about YouTube videos. Must accept images; YouTube needs a Gemini model.
- **`advisor`** — escalation for hard problems.

Roles are independent, so changing one does not affect the others. Build every LLM client with `build_chat_model()` in `agents/llm_factory.py`; never create a provider client elsewhere.

## LLM Configuration

An `llms` entry has a `type`, `apiKey` and `model`. Types: `openrouter` (default) and `ollama` (local models). For `openrouter`, the `OPENROUTER_API_KEY` environment variable is used when `apiKey` is empty. `maxOutputTokens` applies to the vision and advisor roles and includes the model's hidden reasoning.

Temperature defaults to `0` (deterministic). LLM call timeout: 300s. The agent loop retries transient errors (timeouts, rate limits, provider outages) 3 times with a 2s initial delay and 2× backoff, then tries the role's `fallbacks`. Other errors, such as a bad key or no credits, fail immediately.

## CLI Tool Usage — Always Verify Before Suggesting

**Never suggest CLI commands for third-party tools (fastmcp, uvx, npx, etc.) from memory.** CLI APIs change between versions and remembered syntax is frequently wrong or outdated.

Before suggesting any CLI command for an installed tool:

1. Run `<tool> --help` or `<tool> <subcommand> --help` first
2. Read the actual output to confirm flags and syntax
3. Only then suggest the command

This applies to: `fastmcp`, `uvx`, `npx`, `pyinstaller`, `langchain-cli`, and any other tool where the installed version may differ from training data.

## Git

**Never commit without an explicit request.** Finishing a code task does not mean committing it. Wait for the user to say "commit this" or similar before staging or committing anything.

## Behavioral Guidelines

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:

```text
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.
