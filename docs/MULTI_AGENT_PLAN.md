# Multi-Agent Architecture Plan

## Goal

Add multiple specialized sub-agents to DeskGenie:
- **WebAgent** — web browsing, research, report generation (web search, fetch, Wikipedia, ArXiv, YouTube)
- **LocalAgent** — desktop operations (files, PDF, images, media, Python execution)
- **OrchestratorAgent** — decomposes the task, runs sub-agents, combines results

---

## Options considered

### Option A — LangGraph Supervisor (fully agentic)

Three LangGraph graphs. The orchestrator's LLM decides which sub-agent to call and when to combine.

```
OrchestratorAgent (LangGraph graph)
  ├── routes to → WebAgent graph   → result
  └── routes to → LocalAgent graph → result
       ↓
  synthesize node → final answer
```

**Pros:** Fully dynamic — orchestrator LLM decides what to delegate and when.
**Cons:** Sequential by default. Each delegation adds an LLM call and latency.

---

### Option B — LangGraph `Send` for true parallelism

Fan out to both sub-agents simultaneously using LangGraph's `Send` API, join when both finish.

```
decompose_node
  ├─Send→ web_agent_node   ─┐
  └─Send→ local_agent_node ─┤
                            ↓
                        combine_node → final answer
```

**Pros:** Both sub-agents run in parallel — total latency ≈ max(web, local), not web + local.
**Cons:** More complex state management, harder to debug, careful prompt design needed at decompose step.

---

### Option C — Async orchestrator (recommended starting point)

Don't change LangGraph internals. Write an `OrchestratorAgent` that decomposes the task, runs
two `DeskGenieAgent` instances concurrently via `asyncio.gather`, then synthesizes with one final LLM call.

```
OrchestratorAgent.__call__(question)
  ├── decompose(question) → web_subtask, local_subtask   [one LLM call]
  ├── asyncio.gather(
  │     WebAgent(web_subtask),      [runs in parallel]
  │     LocalAgent(local_subtask)   [runs in parallel]
  │   )
  └── synthesize(web_result, local_result) → final answer  [one LLM call]
```

**Pros:** Simplest to implement, easiest to debug, fits existing `DeskGenieAgent` interface exactly.
No changes to LangGraph internals. Real parallelism via `asyncio.gather`.
**Cons:** Task decomposition needs an explicit LLM call upfront (or rule-based routing).

---

### Option D — Sub-agent tools (minimal change, no parallelism)

Add `run_web_agent(task)` and `run_local_agent(task)` as tools on the existing single agent.
The current agent calls them when it decides to delegate.

**Pros:** Almost zero architectural change.
**Cons:** Sequential only — tools are called one at a time. No real parallelism.

---

## Tools considered

Checked on 2026-12-30 and 2027-01-01. All of these are mainly tools for **writing software** with many coding
agents. None is a library to put inside DeskGenie.

| Tool | Pros | Cons |
|---|---|---|
| [metaswarm](https://github.com/dsifry/metaswarm) | Free; works inside Claude Code; strong review and test steps | Heavy process (31 agents) for a one-person project; Windows support unclear |
| [Gas Town](https://github.com/gastownhall/gastown) | Free; runs 20–30 agents; keeps work after restarts | Its own page now recommends its successor, Gas City; needs WSL for its full features on Windows; [one report](https://rywalker.com/research/gastown) puts it at about $100 an hour |
| [Gas City](https://github.com/gastownhall/gascity) | Successor of Gas Town | Not evaluated yet |
| [Conductor](https://www.conductor.build/) (conductor.build) | Easy way to run coding agents side by side | Mac only |
| [Conductor](https://github.com/microsoft/conductor) (Microsoft) | Free; runs on Windows; fixed steps in a file | Separate command-line tool for Copilot and Claude, not OpenRouter |

**Result:** use none of them in DeskGenie. LangGraph, which DeskGenie already has, can run a web agent and a
local agent at the same time, as in the options above. Each extra agent adds cost and new ways to fail, so wait
until real requests are too slow for a single agent.

---

## Recommendation

**Start with Option C, then evolve to Option A.**

Option C is the lowest-risk starting point — it reuses `DeskGenieAgent` as-is and adds
an orchestration layer on top. Once it works end-to-end, the orchestrator's decompose +
synthesize LLM calls can be replaced with a proper LangGraph supervisor graph (Option A)
to make the orchestration fully agentic.

Option B (LangGraph `Send`) is the right endgame for maximum performance, but is a
significant rewrite and should only be considered after Option C is proven out.

---

## Implementation plan (Option C)

### Step 1 — Split the tool lists

Currently all tools are loaded together in `LangGraphAgent._get_all_tools()`. Split them:

```python
# tools/tool_registry.py  (new file)
def get_web_tools() -> list:
    """web search, fetch, Wikipedia, ArXiv, YouTube, HTTP"""
    ...

def get_local_tools() -> list:
    """files, PDF, images, media, Python execution, ciphers"""
    ...
```

### Step 2 — Create specialized agent classes

```python
# agents/web_agent.py
class WebAgent:
    """LangGraph agent restricted to web tools."""
    def __init__(self, logger=None):
        self.agent = LangGraphAgent(logger=logger, tools=get_web_tools())

    def __call__(self, question: str, ...) -> str:
        return self.agent(question, ...)


# agents/local_agent.py
class LocalAgent:
    """LangGraph agent restricted to local/desktop tools."""
    def __init__(self, logger=None):
        self.agent = LangGraphAgent(logger=logger, tools=get_local_tools())

    def __call__(self, question: str, ...) -> str:
        return self.agent(question, ...)
```

`LangGraphAgent.__init__` needs a `tools` parameter added so callers can inject a tool
subset instead of always loading everything.

### Step 3 — Write the OrchestratorAgent

```python
# agents/orchestrator.py
import asyncio
from agents.web_agent import WebAgent
from agents.local_agent import LocalAgent

class OrchestratorAgent:
    def __init__(self, logger=None):
        self.web_agent = WebAgent(logger=logger)
        self.local_agent = LocalAgent(logger=logger)
        self._decomposer = ...   # LLM client (no tools, just reasoning)
        self._synthesizer = ...  # LLM client (no tools, just synthesis)

    def __call__(self, question: str, ...) -> str:
        # 1. Decompose
        web_task, local_task = self._decompose(question)

        # 2. Run in parallel
        web_result, local_result = asyncio.run(asyncio.gather(
            asyncio.to_thread(self.web_agent, web_task),
            asyncio.to_thread(self.local_agent, local_task),
        ))

        # 3. Synthesize
        return self._synthesize(question, web_result, local_result)
```

### Step 4 — Route from DeskGenieAgent

Add a config flag `agent.mode` with values `"single"` (current behaviour) and `"multi"`:

```json
"agent": {
  "mode": "single",
  "maxSteps": 25
}
```

In `agents/agents.py`:
```python
if mode == "multi":
    self.agent = OrchestratorAgent(logger=self.logger)
else:
    self.agent = LangGraphAgent(logger=self.logger)
```

`DeskGenieAgent.__call__` signature stays identical — nothing else in the stack changes.

### Step 5 — Handle cases where only one sub-agent is needed

Not every query needs both agents. The decompose step should return `None` for a sub-task
if it doesn't apply, and the orchestrator skips that agent:

```python
web_task, local_task = self._decompose(question)
tasks = {}
if web_task:
    tasks["web"] = asyncio.to_thread(self.web_agent, web_task)
if local_task:
    tasks["local"] = asyncio.to_thread(self.local_agent, local_task)

results = asyncio.run(asyncio.gather(*tasks.values()))
```

If only one sub-agent ran, pass its result directly to synthesize (or skip synthesis entirely).

---

## Files to create / modify

| File | Change |
|---|---|
| `tools/tool_registry.py` | New — split tool lists into web vs. local |
| `agents/web_agent.py` | New — WebAgent wrapper |
| `agents/local_agent.py` | New — LocalAgent wrapper |
| `agents/orchestrator.py` | New — OrchestratorAgent with decompose + gather + synthesize |
| `agents/langgraphagent.py` | Add optional `tools` parameter to `__init__` |
| `agents/agents.py` | Route to OrchestratorAgent when `agent.mode == "multi"` |
| `app/config.py` | Add `AGENT_MODE` constant |
| `config.json.example` | Add `agent.mode` field |
| `resources/system_prompt.py` | Separate system prompts for web vs. local agents |

---

## Key risks

- **Decompose quality** — if the LLM misroutes a task (sends a file operation to WebAgent),
  the sub-agent will either fail or hallucinate. Mitigate with tight system prompts and
  a fallback to single-agent mode.
- **Streaming logs** — two agents running in parallel will interleave their log output.
  The `LogStreamer` needs to handle concurrent writers (prefix logs with agent name).
- **Memory context** — both sub-agents currently receive the full episodic/semantic context.
  Consider whether each sub-agent needs the full context or a filtered view.
- **Cost** — three LLM calls (decompose, web agent loop, local agent loop, synthesize)
  vs. one today. Budget accordingly.

---

## Evolving to Option A (LangGraph Supervisor)

Once Option C is working, the `_decompose` and `_synthesize` LLM calls can be replaced
with a LangGraph supervisor graph that dynamically routes between `WebAgent` and `LocalAgent`
as subgraphs. The external interface (`OrchestratorAgent.__call__`) stays the same.

Reference: [LangGraph multi-agent supervisor docs](https://langchain-ai.github.io/langgraph/tutorials/multi_agent/agent_supervisor/)
