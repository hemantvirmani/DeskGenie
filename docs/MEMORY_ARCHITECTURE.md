# DeskGenie Memory Architecture

## Overview

DeskGenie implements a two-layer memory system (plus short-term context) so the agent
is never starting cold. Each invocation has access to the current session's history,
semantically similar past interactions, and a distilled profile of the user's preferences.

---

## Memory Types

| Type | What it stores | Analogy | Retrieval |
|---|---|---|---|
| **Short-term** | Last N messages from the current chat session | Working memory | Always-on — loaded from existing chat JSON |
| **Episodic** | Specific past interactions — what happened, when, in which chat | Your diary | Similarity search via ChromaDB |
| **Semantic** | Distilled facts about the user — preferences, patterns, corrections | Your mental model of a person | Always-on — entire file injected into every prompt |
| ~~**Procedural**~~ | ~~Successful tool chains~~ | ~~Muscle memory~~ | *Not needed — see note below* |

### Why procedural memory is out of scope

Storing and replaying tool chains adds complexity for marginal gain. Gemini 2.5 Flash
already rediscovers good sequences reliably, and tool chains vary too much by context
(different paths, file types, intent) to be usefully reusable. Dropped; if empirical
evidence shows repeated rediscovery failures, revisit.

### Why the two active types are distinct

Episodic memory stores raw events with temporal context — the exact question, answer,
and tools used in a specific past session. Over time, the specific episode becomes less
relevant but the fact it revealed persists. That distillation process — episode → durable
fact — is what creates semantic memory. You do not remember the moment you learned that
Paris is the capital of France; the episode got discarded, the fact remained.

---

## Storage

```
Short-term              ──► Existing chat JSON   (last N message pairs, no new infra)
Episodic                ──► ChromaDB             (similarity retrieval across past Q&As)
Semantic                ──► semantic_memory.md   (plain markdown, injected whole, like CLAUDE.md)
```

**Rule of thumb**: If you need "find me something *similar*", it is a ChromaDB job.
If you need "tell the agent everything it should always know", it is a markdown file.

### Embedding model

ChromaDB's built-in default embedding function — an ONNX version of `all-MiniLM-L6-v2`,
downloaded automatically to a local cache on first use (~22 MB). No API key required,
works offline, provider-agnostic. Switching the chat LLM to Ollama, Anthropic, or anything
else has no effect on embeddings.

**No `sentence-transformers` package.** ChromaDB handles the model download internally.

---

## Storage Layout

```
%LOCALAPPDATA%\DeskGenie\memory\
  chroma/              ← ChromaDB persistent store (episodic collection)
  semantic_memory.md   ← plain markdown facts, edited by distiller or by hand
```

`semantic_memory.md` format (human-readable, manually editable):

```markdown
# What I know about you

- Prefers output files saved to ~/Downloads
- Frequently works with PDFs and design assets
- Uses the alias 'designs' for ~/Projects/Client-X/assets/
- Corrected me when I used ~/Documents instead of ~/Downloads
```

---

## Data Flow

```
User sends message in chat topic "PDF experiments"
               │
               ▼
      ┌─────────────────┐
      │  genie_api.py   │  receives: message + chat_id + file_name
      └────────┬────────┘
               │
               ▼
      ┌─────────────────────────────────────────────────────┐
      │              memory_manager.py                       │
      │                                                       │
      │  1. Load current chat JSON → last N messages         │  ← short-term (no DB)
      │  2. Query episodic store  → top-3 similar past Q&As │  ← ChromaDB
      │  3. Read semantic_memory.md → inject all facts       │  ← plain markdown
      └────────────────────────┬────────────────────────────┘
                               │
                               ▼
      ┌─────────────────────────────────────────────────────┐
      │         langgraphagent.py  _init_questions()         │
      │                                                       │
      │  SystemMessage(                                       │
      │    base_system_prompt                                 │
      │    + ## What I know about you   (semantic_memory.md) │
      │    + ## Relevant past context   (episodic top-3)     │
      │  )                                                    │
      │  HumanMessage(prior turn 1)   ← current chat history │
      │  AIMessage(prior answer 1)                           │
      │  HumanMessage(prior turn 2)                          │
      │  AIMessage(prior answer 2)                           │
      │  HumanMessage(current question)                      │
      └─────────────────────────────────────────────────────┘
               │
               ▼
         Agent runs, produces answer
               │
               ▼
      ┌─────────────────────────────────────────────────────┐
      │              Post-run indexing                        │
      │                                                       │
      │  1. save_chat()       → persists JSON (existing)    │
      │  2. index_episode()   → write Q&A to ChromaDB       │
      │  3. distill_semantics() → every N queries, async    │
      │                           daemon thread, active LLM  │
      │                           provider rewrites the file │
      └─────────────────────────────────────────────────────┘
```

### Distillation trigger

Distillation runs **asynchronously in a daemon thread** after the Nth query — it
does not block the response. N is configurable (`memory.semantic.distillationEveryN`,
default 5). The active LLM provider (whatever is set in `config.json → inference.roles.agent`)
runs the distillation call — no second API key required, no Google lock-in.

---

## What Each Memory Contains

### Episodic — ChromaDB collection: `episodic`

One document per Q&A exchange.

```python
{
  "id":       "chat_abc_msg_4",
  "text":     "Q: How do I convert my PDF to images?\nA: Used pdf_to_images tool, saved to ~/Downloads",
  "metadata": {
    "chat_id":    "abc",
    "chat_name":  "PDF experiments",
    "timestamp":  1746123456,
    "msg_index":  4,
    "has_file":   True,
    "tools_used": ["pdf_to_images"]
  }
}
```

Retrieved by similarity to the current question. Top-3 results above a threshold are
injected into the prompt as a `## Relevant past context` block.

---

### Semantic — `semantic_memory.md`

Plain markdown bullet list. Written by the distiller, readable and editable by hand.
The entire file is injected into every prompt — no search, no threshold, no retrieval
logic. The distiller is responsible for deduplication and pruning on each rewrite.

---

### Procedural — *not implemented*

Storing and replaying tool chains was evaluated and dropped (see note above). The
section is kept here so the decision is visible and revisitable.

---

## Prompt Structure at Runtime

```
[Base system prompt — existing, unchanged]

## What I know about you
- You prefer output files saved to ~/Downloads
- You frequently work with PDFs and design files
- You use the alias 'designs' for ~/Projects/Client-X/assets/
- You corrected me when I used ~/Documents instead of ~/Downloads (2 weeks ago)

## Relevant past context
[April 3 — "PDF experiments" chat]
Q: How do I extract the last 3 pages of a report?
A: Used pdf_edit_pages with range "last3", saved to ~/Downloads/report_extract.pdf

[March 28 — "Client work" chat]
Q: Convert all PDFs in the designs folder to images
A: Used pdf_to_images on each file, saved as PNG to ~/Downloads
```

Followed by the current chat history as alternating `HumanMessage` / `AIMessage` turns,
then the current question as the final `HumanMessage`.

---

## Configuration (`config.json`)

```json
"memory": {
  "enabled": true,
  "currentChatMaxMessages": 6,
  "episodic": {
    "enabled": true,
    "topK": 3,
    "similarityThreshold": 0.40
  },
  "semantic": {
    "enabled": true,
    "distillationEveryN": 5
  }
}
```

`currentChatMaxMessages: 6` means 3 prior Q&A pairs. `distillationEveryN: 5` means
the semantic facts file is rewritten after every 5 queries.

---

## Dependencies

```
chromadb    # embedded vector store + built-in ONNX embeddings (~22 MB cached on first use)
```

One dependency. No `sentence-transformers`. No API key for embeddings.

---

## Design Decisions

### Short-term context

The current session's last N message pairs are loaded from the existing chat JSON and
prepended as alternating `HumanMessage` / `AIMessage` turns before the current question.
No new infrastructure — pure JSON reads from files that already existed.

**`chat_id` ownership**: `chat_id` is a session identifier, not frontend intelligence.
The frontend passes it because it knows which conversation the user is looking at; all
reasoning about what to do with it (load history, inject into prompts) lives entirely
in the backend.

Programmatic callers (CLI, scheduled tasks) have no frontend to supply `chat_id`. The
fix is not to remove it from the API, but to have the backend create the chat group and
return its ID at task-creation time so the caller can pass it explicitly.

---

### Episodic memory

Past Q&A exchanges are stored in ChromaDB via `utils/memory/`. After each agent run,
`post_run_index()` is called explicitly in `genie_api.py` — not as a side-effect of
`save_chat()`. Explicit orchestration keeps memory concerns out of the persistence layer.

`backfill.py` indexes all existing chat JSON files into ChromaDB, with the dates of the chats.
Running it again updates the episodes instead of duplicating them.

---

### Semantic memory

After every N episodes, a distillation LLM call reads the most recent episodes and the
existing `semantic_memory.md`, extracts durable facts, and overwrites the file.
Distillation runs in a **daemon thread** so it never blocks the Nth response.

The active LLM provider is used — no hardcoded model, no second API key required.

Hard preferences (default output dir, image quality, PDF DPI) remain in
`config.json → preferences` and are not distilled into `semantic_memory.md`.

---

### Procedural memory — not implemented

Storing and replaying tool chains was evaluated and dropped. Gemini 2.5 Flash already
rediscovers good sequences reliably, and chains vary too much by context to be usefully
reusable. Revisit only if there is empirical evidence of repeated rediscovery failures.

---

## Guardrails

Memory has direct access to the system prompt. Bad data corrupts every subsequent
response. Three vectors, three sets of guardrails.

---

### Vector 1 — Bad episodes indexed (Episodic)

A failed run stored in ChromaDB gets retrieved as "relevant past context" and poisons
future answers.

| Guardrail | Implementation |
| --- | --- |
| Only index successful runs | Skip indexing if answer matches any `_SKIP_PATTERNS` (error strings, empty response) |
| Similarity threshold | Default 0.40 (tuned for `all-MiniLM-L6-v2`); configurable via `memory.episodic.similarityThreshold` |
| Hard injection cap | Top-3 episodes maximum, never more |

---

### Vector 2 — Semantic facts drift or contradict

The distiller is an LLM call. It can hallucinate facts, promote one-off events to
permanent preferences, or produce contradictions in the same file.

| Guardrail | Implementation |
| --- | --- |
| Rewrite, never append | Distiller rewrites the entire `semantic_memory.md` each pass — deduplication and contradiction resolution are built in |
| Minimum episode support | Distiller prompt: keep what the user says about themselves, even once; conclude habits only from **2+ episodes** |
| Hedged language | Distiller prompt enforces: "tends to", "often", "prefers" — never "always" or "never" |
| Hard fact cap | Maximum 25 facts in the file; over the limit, the distiller first combines related facts, then prunes |
| No absolute paths | Paths go stale; store folder alias names (`designs`, `work`) not full paths |
| Human override | Plain markdown — user can open and manually delete wrong facts at any time |

---

### Vector 3 — Correct memory injected in the wrong frame

Even accurate memories confuse the agent if presented as ground truth rather than hints.

| Guardrail | Implementation |
| --- | --- |
| Hedged section headers | `## Past context that may be relevant` not `## What happened` |
| Hedged semantic header | `## What I generally know about you` not `## Facts about you` |
| Short-term cap | 6 messages (3 Q&A pairs) maximum — stale turns from the same session add noise |
| Only successful turns in short-term | Skip error turns when loading chat history |

---

### System-level guardrails

| Guardrail | Implementation |
| --- | --- |
| Kill switch | `memory.enabled: false` in `config.json` — turns off all memory instantly |
| Graceful degradation | ChromaDB errors are caught and logged; agent continues without episodic context rather than crashing |
| `/clear-episodic` command | Wipes the ChromaDB episodic collection only — semantic facts are preserved |
| `/clear-semantic` command | Deletes `semantic_memory.md` only — episodic history is preserved |
| `/clear-memory` command | Does both — full reset, agent starts completely fresh |

---

### The single most important guardrail

**The distiller rewrites, never appends.** An append-only semantic file accumulates
contradictions and bloat across every distillation pass. A full rewrite forces the LLM
to reconcile everything, stay under the fact cap, and drop stale or conflicting entries.
The plain markdown format makes every rewrite inspectable and manually correctable.

---

## Future: Scheduled Tasks

Scheduled tasks (agent runs triggered on a schedule, without the UI open) have
two requirements the current CLI `--query` path does not satisfy:

1. **Persistence** — results must be written to a chat group so the user can
   review what ran when they next open the UI.
2. **Context** — each run should see what the previous run of the same task did,
   using the short-term context injection.

### Design

Each scheduled task type gets a **dedicated chat group** (e.g. "Weekly folder
cleanup", "Daily email summary"). Each run appends its Q&A to that group. The
user opens the UI and sees the full history of past runs in the sidebar.

### What needs to change

`run_agent_task` in `app/genie_api.py` has no concept of saving results — saving
is done by the frontend after polling. Headless runs have no frontend, so
`run_agent_task` needs a `save_result: bool = False` flag path that calls
`save_chat()` directly after the agent returns.

`_extract_chat_history` already accepts a `chat_id` — a scheduled task passes
its dedicated group's ID, and automatically gets the last N prior runs as context.
No new memory infrastructure needed.

### What to avoid

Do **not** reuse the CLI `--query` path for scheduled tasks. It is intentionally
ephemeral (no persistence, no chat group) and suits one-shot scripting and CI
smoke tests. Scheduled tasks are a different contract: persistent, reviewable,
and context-aware.
