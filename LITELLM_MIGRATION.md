# LiteLLM Migration — Parked Analysis

Evaluated: May 2026  
Status: **Parked — not pursuing at this time**

---

## Why we looked at this

DeskGenie currently adds per-provider code for every LLM it supports (Google, Anthropic, Ollama, HuggingFace). Each provider gets its own `langchain-*` package and an `if/elif` branch in `_create_llm_client()`. The hypothesis was: LiteLLM SDK mode could collapse this to a single call, letting users configure any supported provider from `config.json` without code changes.

A secondary prompt was evaluating whether Kimi (Moonshot AI) could be added as a cheaper alternative to Gemini 2.5 Flash.

---

## What LiteLLM SDK mode is

LiteLLM in SDK mode means calling `litellm.completion()` directly — no proxy server, no self-hosted infrastructure. The integration path for DeskGenie would be via `ChatLiteLLM`, a LangChain-compatible wrapper, so LangGraph and `bind_tools()` remain untouched.

**Not evaluated:** LiteLLM proxy mode (out of scope by design).

---

## Advantages

**Provider unification** — the one you already know. One API, any provider, no new `if/elif` branch per model.

**Unified tool-call normalization** — Anthropic, Gemini, and Ollama all have different wire formats for function/tool calling. LiteLLM translates everything to OpenAI format before your code sees it. When a new model has quirky tool-call schema behavior, that's LiteLLM's problem to fix, not yours.

**Fallback routing** — `litellm.Router` lets you declare: if primary model fails, try this backup. Currently DeskGenie retries the same model on the same provider. LiteLLM could route Gemini 2.5 Flash → Gemini 2.0 Flash → Claude Haiku on failure.

**Streaming normalization** — every provider emits streaming chunks differently. If token-by-token streaming is ever added to the UI, there's no per-provider parsing needed.

**Normalized `response.usage`** — token counts come back in the same shape regardless of provider. Simplifies Langfuse tracking.

**Dependency reduction** — `langchain-google-genai`, `langchain-anthropic`, `langchain-ollama`, `langchain-huggingface` all go away. One `litellm` + `langchain-litellm` replaces them.

---

## Challenges and risks

### 1. New model support may lag for users

When Google or Anthropic ships a new model, users want to drop the new model name into `config.json` and have it work. With provider-maintained packages (`langchain-google-genai`, `langchain-anthropic`), the provider themselves ships the update — often same day. With LiteLLM, two parties have to update first: LiteLLM, then `langchain-litellm`. Users may wait days or weeks before a newly announced model is usable.

### 2. Tool-call failures are harder to debug

DeskGenie already hits Gemini-specific quirks with tool schemas (there's a log silencer for `additionalProperties` warnings). With LiteLLM, there's an extra translation layer: LangChain → OpenAI format → provider wire format. When a tool call fails or behaves unexpectedly, a developer now has to trace through two translations to find where it broke, instead of one.

### 3. Retry logic may silently degrade

The current retry in `_assistant()` detects Gemini's `504 DEADLINE_EXCEEDED` by matching strings in the exception message. LiteLLM re-wraps exceptions in its own types. If the string changes, retries stop working silently — the user just sees hard failures instead of automatic recovery.

### 4. Upgrades carry higher breakage risk

LiteLLM releases multiple times per week. A `pip install --upgrade` in a fresh environment (e.g., new machine, new contributor) could pull in a breaking change. The current per-provider packages have slower, more predictable release cadences. Developers would need to pin the LiteLLM version and actively manage upgrades.

### 5. Local model support changes for users

Users who want to run local models must use **Ollama** — serve the model with `ollama serve` and configure `provider: ollama` in `config.json`. The current `HuggingFaceEndpoint` path (which technically supports local weight loading) will not be carried forward. This is the right pattern anyway, but it is a documented behavior change for any user relying on the HuggingFace local path.

**Implementation note:** use the standalone `langchain-litellm` package (maintained by the LiteLLM team), not `langchain_community.chat_models.ChatLiteLLM` (lower-quality tier, lags behind LiteLLM releases).

### 6. Prompt caching becomes inaccessible

Anthropic lets you mark the system prompt and tool definitions with `cache_control: {type: "ephemeral"}`. Subsequent calls with the same prefix pay ~10% of the normal input token price. With 25+ tools in DeskGenie, the tool definition payload alone is 4,000–8,000 tokens — caching it has meaningful cost impact at scale. LiteLLM's normalized interface strips these headers; there is no way to pass `cache_control` through. A user on Anthropic who wants prompt caching would have to bypass LiteLLM entirely for the main agent call.

**Why this is not a current problem:** the primary provider is Google (different caching model), and DeskGenie is a personal assistant, not a high-volume service. This becomes a real ceiling only if Anthropic becomes the primary provider and per-query cost matters.

---

## Two-way door vs one-way door

### Phase 1 (internal library swap) — two-way door

The entire change is:
- `_create_llm_client()` in `agents/langgraphagent.py`: ~40 lines → ~8 lines
- `requirements.txt`: 4 packages out, 2 packages in

Reverting is 30 minutes and a `git revert`. Config shape unchanged. LangGraph unchanged. Nothing user-facing changes. This is genuinely reversible.

### Phase 2 (config format change) — one-way door

Changing `config.json` from `activeProvider: "google"` + nested provider sections to LiteLLM model strings (e.g., `"agentModel": "gemini/gemini-2.5-flash"`) is a breaking change for any existing user's config file. Once users have the new format in `%LOCALAPPDATA%\DeskGenie\config.json`, reverting requires a migration. This is the actual one-way door.

**Conclusion:** Phase 1 is worth re-evaluating if/when adding a fifth provider becomes painful. Phase 2 should only follow Phase 1 after Phase 1 has been stable.

---

## Alternative provider evaluated: Kimi (Moonshot AI)

Evaluated as a potential cheaper alternative to Gemini 2.5 Flash. Pricing as of May 2026:

| Model | Input ($/MTok) | Output ($/MTok) | Notes |
|-------|---------------|----------------|-------|
| Gemini 2.5 Flash | $0.30 | $2.50 | Current primary |
| Gemini 2.0 Flash | $0.10 | $0.40 | Older, no thinking mode |
| Kimi K2 | $0.60 | $2.50 | **EOL May 25, 2026** |
| Kimi K2.6 | $0.95 | $4.00 | Current flagship |

Kimi K2.6 is 3× more expensive on input and 1.6× more expensive on output than Gemini 2.5 Flash. Kimi K2 (the only tier price-competitive on output) is being deprecated. There is no cost-based case for switching to Kimi. The only reason to switch would be measurably better quality for DeskGenie's specific workload, which was not tested.

**Kimi is not a reason to adopt LiteLLM.**

---

## Root cause of Gemini 2.5 Flash blank outputs

Blank outputs from Gemini 2.5 Flash are a known agentic issue caused by **thinking mode being enabled by default**. The model generates internal chain-of-thought tokens ("thinking tokens"), which are filtered from the API response. In some cases — particularly with complex tool schemas or long contexts — the model exhausts its thinking budget without generating any response content, returning an empty string.

The current retry logic in `_assistant()` handles this correctly (nudge + LLM client recreation), but it wastes time and tokens on retries that are predictable and preventable.

**Status (May 2026):** fix applied, monitoring over the next few days to confirm blank outputs are eliminated in practice.

**Fix:** set `thinking_budget=0` in the Google provider client:

```python
ChatGoogleGenerativeAI(
    model=get_default_model_name(model_provider),
    temperature=temperature,
    api_key=google_cfg.get("apiKey", ""),
    timeout=timeout,
    thinking_budget=0,    # eliminates blank-output retries
).bind_tools(self.tools)
```

If `thinking_budget` is not a direct kwarg in the installed version of `langchain-google-genai`, use:

```python
model_kwargs={"thinking_config": {"thinking_budget": 0}}
```

**Alternative:** Gemini 2.0 Flash has no thinking mode, costs $0.10/$0.40 per MTok (vs $0.30/$2.50), and has no blank-output issue. Quality is lower but may be sufficient for DeskGenie's everyday workload (file ops, web search, document processing). Worth benchmarking as a primary provider before investing in LiteLLM.

---

## Decision and recommendation

**LiteLLM: park, do not pursue now.**

The trigger for Phase 1 should be: a fifth provider needs to be added and the `if/elif` pattern has become genuinely painful. That trigger has not occurred. The current four-provider code is ~40 lines, stable, and maintained by the providers themselves.

**Applied (May 2026):** `thinking_budget=0` set in the Google provider client. Monitoring over the next few days to confirm blank outputs are eliminated in practice.

**Medium-term:** benchmark Gemini 2.0 Flash as the primary agent model. It's 3× cheaper on input, 6× cheaper on output, and has no blank-output issue. The quality gap relative to 2.5 Flash for DeskGenie's workload is an open empirical question.
