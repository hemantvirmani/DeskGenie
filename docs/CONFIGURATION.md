# DeskGenie Configuration

All settings live in `config.json`. The full schema with explanations is in `config.json.example` at the repo root.

## Config file location

| Platform | Path |
| -------- | ---- |
| Windows  | `%LOCALAPPDATA%\DeskGenie\config.json` |
| macOS    | `~/Library/Application Support/DeskGenie/config.json` |
| Linux    | `~/.local/share/DeskGenie/config.json` |

---

## Key settings

| Setting | What it does |
| ------- | ------------ |
| `inference.roles` | Which LLM the agent, vision tools and advisor each use |
| `inference.llms` | Provider (`openrouter` or `ollama`), API key and model for each LLM |
| `agent.maxSteps` | Max tool calls per query (default: 25) |
| `logging.level` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `observability.langfuse` | Langfuse keys for [tracing](#tracing); empty = off |
| `folder_aliases` | Short names you can use in chat |
| `preferences` | Default output dir, image quality, PDF DPI |
| `memory.enabled` | Master switch for all memory features |
| `memory.currentChatMaxMessages` | Prior turns injected from current session (default: 6) |
| `memory.episodic.similarityThreshold` | Cosine similarity cutoff for cross-session recall (default: 0.40) |
| `memory.episodic.maxEpisodes` | Maximum episodes to keep in ChromaDB — oldest distilled ones pruned daily at 3am (default: 120) |

---

## Memory

DeskGenie maintains two layers of memory across conversations:

- **Short-term** — the last N messages from the current chat are injected as conversation history so follow-up references ("sort them", "do the same") work naturally.
- **Episodic** — past Q&A from other chat groups is stored in a local ChromaDB vector store and retrieved by semantic similarity. The embedding model (`all-MiniLM-L6-v2`, ~79 MB) is downloaded once on first use — no API key required.

Memory is off by default on the first run and requires no configuration to work. To disable it entirely, set `memory.enabled: false` in `config.json`.

See [MEMORY_ARCHITECTURE.md](MEMORY_ARCHITECTURE.md) for the full design and guardrails.

---

## Tracing

Tracing records each step of the agent so you can see why it gave an answer. It is off by default.

Set `publicKey` and `secretKey` under `observability.langfuse`. Chats are then sent to the Langfuse server in `host`. Each trace shows every tool call, including MCP tools, and every model call with its messages, tokens and the cost OpenRouter charged. Chats, single queries, memory distillation and benchmark runs are all traced.

Traces include text from your files and the images you ask about, so leave the keys empty if those must not be stored in the cloud.

---

## Folder aliases

Define shortcuts for long paths:

```json
"folder_aliases": {
  "work": "C:/Users/YourName/Work",
  "photos": "D:/Photos/2024"
}
```

Then use them in chat: `"Convert all images in photos to JPG"`

---

## Adding MCP servers

DeskGenie can load tools from any MCP-compatible server. Add entries under `mcpServers` in `config.json` — same format as Claude Code's `settings.json`:

```json
"mcpServers": {
  "home_assistant": {
    "transport": "stdio",
    "command": "uvx",
    "args": ["ha-mcp@latest"],
    "env": { "HOMEASSISTANT_URL": "...", "HOMEASSISTANT_TOKEN": "..." }
  }
}
```

---

## Scheduled tasks

DeskGenie runs background jobs on a schedule driven by the `scheduler.jobs` array in `config.json`. Jobs are powered by APScheduler and start automatically when the app launches.

Each job requires:

| Field | Required | Description |
| ----- | -------- | ----------- |
| `id` | yes | Unique name for the job |
| `enabled` | yes | Set `false` to disable without deleting the entry |
| `trigger` | yes | `"interval"` or `"cron"` |
| `action` | yes | Built-in action to run (see below) |

**Interval trigger** — repeat on a fixed cadence. Add any of: `weeks`, `days`, `hours`, `minutes`, `seconds`.

```json
{
  "id": "my_hourly_job",
  "enabled": true,
  "trigger": "interval",
  "hours": 1,
  "action": "distill_memory"
}
```

**Cron trigger** — run on a cron schedule. Supports: `year`, `month`, `day`, `week`, `day_of_week`, `hour`, `minute`, `second`.

```json
{
  "id": "my_daily_job",
  "enabled": true,
  "trigger": "cron",
  "hour": 3,
  "minute": 0,
  "action": "distill_memory"
}
```

**Built-in actions:**

| Action | What it does |
| ------ | ------------ |
| `distill_memory` | Run semantic memory distillation — extract durable user facts from recent episodes into `semantic_memory.md` |
| `prune_memory` | Evict oldest distilled episodes from ChromaDB when over `memory.episodic.maxEpisodes` |
| `run_task_file` | Send each line of a text file to DeskGenie as a request, in order. Needs a `taskFile` path. Blank lines and lines starting with `#` are skipped. |

**Results of `run_task_file`:** each run appears as a new chat with a blue dot, where you can also ask follow-up questions. The 10 newest unopened results of each task are kept. Once you open one, it stays until you delete it.

The default config ships with two jobs:

```json
"scheduler": {
  "jobs": [
    {
      "id": "semantic_distillation",
      "enabled": true,
      "trigger": "interval",
      "minutes": 60,
      "action": "distill_memory"
    },
    {
      "id": "episodic_pruning",
      "enabled": true,
      "trigger": "cron",
      "hour": 3,
      "minute": 0,
      "action": "prune_memory"
    }
  ]
}
```

To disable distillation entirely, set `"enabled": false` on the job (or set `memory.semantic.enabled: false` to skip it even if the job fires).

---

## Distillation

Distillation runs automatically — no command needed. It fires when the episode counter hits `memory.semantic.distillationEveryN` (default: 20) and again on the hourly scheduler job. To force it immediately (e.g. after a batch of test queries):

```bash
python -c "from utils.memory import MemoryManager; print(MemoryManager().run_distillation())"
```

Returns `True` if `semantic_memory.md` was updated, `False` if there were no new episodes since the last run.
