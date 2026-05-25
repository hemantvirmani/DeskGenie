# Langfuse → LangSmith Migration Plan

## Why migrate

LangSmith is built by the same team as LangChain and LangGraph. For a LangGraph-based project
like DeskGenie, it provides things Langfuse cannot:

| Capability | Langfuse | LangSmith |
|---|---|---|
| LangGraph auto-tracing (zero config) | No — manual decorators | Yes — two env vars |
| Prompt size / token tracking | Manual | Automatic |
| Multi-agent nested graph tracing | Manual | Automatic |
| Native eval runner (`evaluate()`) | No | Yes |
| LLM-as-judge evaluators (built-in) | No | Yes |
| Production trace → dataset (one click) | No | Yes |
| Annotation queues (human labeling) | No | Yes |
| Prompt Playground from a real trace | Limited | Yes |
| Self-hostable free | Yes | Enterprise only |
| Open source | Yes | No |
| Free tier | Generous | ~5K traces/month |

The primary motivation is the **eval ecosystem**: LangSmith provides a complete loop from
production failure → dataset curation → evaluator → CI regression check. Langfuse requires
stitching those pieces together manually.

---

## Migration steps

### Step 1 — Get a LangSmith API key

1. Sign up at [smith.langchain.com](https://smith.langchain.com)
2. Go to Settings → API Keys → Create API Key
3. Note your key — you'll add it to `config.json`

### Step 2 — Install LangSmith

```bash
pip install langsmith
```

Add to `requirements.txt`:
```
langsmith
```

Remove (or keep as fallback — no harm):
```
langfuse  # can remove once migration is verified
```

### Step 3 — Add config keys

In `config.json` (and `config.json.example`), add under `observability`:

```json
"observability": {
  "langsmith": {
    "apiKey": "ls__your_key_here",
    "projectName": "DeskGenie",
    "tracingEnabled": true
  },
  "langfuse": {
    ...existing keys...
  }
}
```

### Step 4 — Set environment variables at startup

In `app/genie_api.py` or `deskgenie.py`, read the config and set the env vars LangSmith
needs before the agent is initialized:

```python
import os
from utils.user_config import get_observability_config

def _configure_langsmith() -> None:
    cfg = get_observability_config().get("langsmith", {})
    if cfg.get("tracingEnabled") and cfg.get("apiKey"):
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = cfg["apiKey"]
        os.environ["LANGCHAIN_PROJECT"] = cfg.get("projectName", "DeskGenie")
```

Call `_configure_langsmith()` once at startup, before `DeskGenieAgent` is instantiated.
That's it — LangGraph picks it up automatically.

### Step 5 — Remove manual Langfuse instrumentation

Once LangSmith auto-tracing is confirmed working:

- Delete `utils/langfuse_tracking.py`
- Remove `@track_agent_execution`, `@track_llm_call`, `@track_tool_call` decorators from:
  - `agents/langgraphagent.py`
  - `tools/desktop_tools.py`
  - `tools/custom_tools.py`
- Remove `track_question_processing` usage from `app/genie_api.py`
- Remove `langfuse` from `requirements.txt`
- Delete `tests/unit/test_langfuse_tracking.py`
- Remove Langfuse keys from `config.json.example`
- Update `.coveragerc` omit list if needed

### Step 6 — Add prompt breakdown tracking (optional but valuable)

LangSmith captures token counts automatically, but not the DeskGenie-specific breakdown
(system prompt vs. semantic memory vs. episodic context vs. chat history). Add this in
`_init_questions` in `agents/langgraphagent.py` using LangSmith's metadata:

```python
from langsmith import traceable

# In _init_questions, after building system_content and messages:
from langsmith.run_helpers import get_current_run_tree
run = get_current_run_tree()
if run:
    run.add_metadata({
        "prompt_breakdown": {
            "system_prompt_chars": len(get_system_prompt()),
            "semantic_memory_chars": len(semantic),
            "episodic_context_chars": len(episodic),
            "chat_history_turns": len(state.get(SK.CHAT_HISTORY, [])),
            "total_system_chars": len(system_content),
        }
    })
```

---

## Learning path — eval ecosystem

Once tracing is live, work through these in order:

1. **Explore traces** — run DeskGenie on 10-20 real queries, find one bad response
2. **Build a dataset** — click "Add to dataset" on bad traces; aim for 20-30 examples
3. **Write a deterministic evaluator** — e.g., "does the answer mention the file name?"
4. **Write an LLM-as-judge evaluator** — use the built-in correctness/helpfulness evaluators
5. **Run `evaluate()`** — point it at your dataset + evaluators, see the dashboard
6. **Wire evals into CI** — add a `pytest` test that calls `evaluate()` and fails if score drops
7. **Annotation queue** — route low-confidence traces to a human review queue

This is the full production eval loop used in serious LLM engineering teams.

---

## What stays the same

- All agent logic (`langgraphagent.py`, `agents.py`) — no changes
- All tools — no changes
- `config.json` structure — just add a `langsmith` block
- Langfuse config keys — can stay in `config.json` during the transition period

---

## Estimated effort

| Step | Time |
|---|---|
| Account + install + env vars | 30 min |
| Remove Langfuse decorators | 1-2 hours |
| Prompt breakdown metadata | 30 min |
| First eval dataset + evaluator | 2-3 hours |
| CI eval integration | 1-2 hours |

Total: ~1 day of focused work.
