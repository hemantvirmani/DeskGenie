# DeskGenie Configuration

Click the gear in DeskGenie to change your OpenRouter key, the model of each role, your Google sign-in, folder names, the default save folder and memory. For everything else, edit `config.json`, where all settings live. The full schema with explanations is in `config.json.example` at the repo root.

## Config file location

| Platform | Path |
| -------- | ---- |
| Windows | `%LOCALAPPDATA%\DeskGenie\config.json` |
| macOS | `~/Library/Application Support/DeskGenie/config.json` |
| Linux | `~/.local/share/DeskGenie/config.json` |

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

Memory is on by default and requires no configuration to work. To disable it entirely, turn off **Memory** in Settings, or set `memory.enabled: false` in `config.json`.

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

| Setting | Used for |
| ------- | -------- |
| `command`, `args`, `env` | A server that DeskGenie starts on this computer (`"transport": "stdio"`) |
| `url`, `headers` | A server that is already running (`"transport": "streamable_http"` or `"sse"`) |
| `oauth` | A server at a `url` that you sign in to with your browser |
| `tools` | Only these tools. Leave it out to get all of them |
| `runWithoutAsking` | Risky tools that DeskGenie may run without asking you. See [Risky actions](#risky-actions) |

The agent sees each tool under its server's name, such as `gmail_reply`. Keep the `tools` lists short: every tool is described to the model on every step, which costs tokens and makes the right tool harder to pick.

DeskGenie loads the tool lists when it starts and checks for new tools at most every 10 minutes, in the background. A change to a server's settings applies to your next message.

### Risky actions

MCP servers mark tools that can delete or overwrite something as *destructive*. DeskGenie asks you before it runs one, and shows what it is about to do. Scheduled tasks cannot run them, because nobody is there to say yes.

Some servers mark a tool that you use all the time, such as Home Assistant's `ha_call_service`, which controls lights but also locks. Use `runWithoutAsking` to say what is fine:

```json
"runWithoutAsking": {
  "ha_call_service": { "domain": ["light", "switch"], "ws_command": null }
}
```

- `"tool_name": true` never asks for that tool.
- With conditions, DeskGenie skips the question only if **all** of them match. Here, `domain` must be `light` or `switch`, and `ws_command` must be left out. Anything else asks first, such as unlocking a door.

This relies on the server's own marking. If a server does not mark its tools, DeskGenie does not ask, so leave tools that you do not trust out of its `tools` list.

### Gmail, Calendar and other Google services

Google runs its own MCP servers, one per product. You create one sign-in client in Google Cloud, which takes a few minutes, and use it for all of them. **Accounts** in Settings shows these steps too, with a button to copy the address.

1. Open Google's [personal mode setup](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=web&isAgent=true) and sign in with the account you want to use.
2. Create a new project, or pick an existing personal one.
3. Check that the application type is **Web application** and that **Use this client for an AI-powered agent** is selected.
4. Under **Authorized redirect URIs**, add exactly this address:

   ```text
   http://localhost:41956/89a8000a68d759c68bfaeab5056d6734/callback
   ```

5. Accept the policy, click **Continue**, and copy the **Client ID** and **Client Secret**.
6. In DeskGenie, click the gear, paste both under **Accounts** and click **Connect**. This adds Gmail and Google Calendar to your `config.json`.
7. Click **Sign in** next to each one. If you skip this, DeskGenie asks to open your browser when it first needs the account.

Other products work the same way. Give each its own entry in `config.json`, like `gmail` in [`config.json.example`](../config.json.example). It then appears under **Accounts** as well:

| Product | `url` | `scopes` (each starts with `https://www.googleapis.com/auth/`) |
| ------- | ----- | -------- |
| Drive | `https://drivemcp.googleapis.com/mcp/v1` | `drive.readonly` to read, `drive` to change files |
| Docs | `https://docsmcp.googleapis.com/mcp/v1` | `documents` |
| Sheets | `https://sheetsmcp.googleapis.com/mcp/v1` | `spreadsheets` |
| Slides | `https://slidesmcp.googleapis.com/mcp/v1` | `presentations` |
| Tasks | `https://tasksmcp.googleapis.com/mcp/v1` | `tasks` |
| Contacts | `https://people.googleapis.com/mcp/v1` | `contacts.readonly` |

**What asks first:** Google's servers ask for approval themselves. Sending email to someone else, inviting people, sharing and moving things to the trash need your yes in DeskGenie every time. Reading, drafts, adding labels and changes to your own private events do not. DeskGenie also asks before deleting an event, as for any [risky action](#risky-actions). Scheduled tasks can read, but cannot do anything that needs your approval.

**Signing out:** Click **Sign out** under **Accounts** in Settings. DeskGenie forgets that sign-in. Google can only end the access of all products together, so that happens when you sign out of the last one, or when you remove DeskGenie in your [Google Account](https://myaccount.google.com/connections). Your sign-ins are saved on this computer in the `mcp` folder next to `config.json`, unencrypted like the keys in `config.json`.

If Google answers `invalid token` right after you sign in, the AI-powered agent setting from step 3 is missing. If it says `redirect_uri_mismatch`, the address from step 4 is different.

---

## Scheduled tasks

**To run something regularly, you don't need this section:** save it as a [skill](USER_GUIDE.md#skills) and ask in the chat, such as "Run my morning briefing every weekday at 8". Those schedules are saved in `schedules.json` next to `config.json`.

DeskGenie also runs background jobs on a schedule driven by the `scheduler.jobs` array in `config.json`. Jobs are powered by APScheduler and start automatically when the app launches.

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
