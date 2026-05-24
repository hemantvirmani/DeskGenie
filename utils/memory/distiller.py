"""Semantic memory distiller — extracts durable user facts from recent episodes.

The distiller is intentionally decoupled from post-run indexing so it can be
triggered by any caller: post_run_index (every N queries), a scheduled task,
a timed job, or a manual /distill-memory command.
"""

from resources.log_strings import MemoryMessages as MM
from resources.system_prompt import get_distillation_prompt


def run_distillation(last_distilled_at: float = 0.0) -> bool:
    """Extract/rewrite semantic_memory.md from recent episodes via the active LLM.

    When last_distilled_at > 0, fetches only episodes newer than that timestamp
    so the LLM sees precisely the new data. On first run (last_distilled_at == 0),
    falls back to the 50 most recent episodes.

    Args:
        last_distilled_at: Unix timestamp of the previous successful distillation.
            Pass 0.0 to use the fallback recent-window behaviour.

    Returns:
        True if distillation ran and the file was updated, False otherwise
        (no new episodes, LLM error, etc.). Errors are logged but never raised.
    """
    try:
        from utils.memory.semantic import read_semantic_memory, write_semantic_memory

        if last_distilled_at > 0:
            from utils.memory.episodic import get_episodes_since
            episodes = get_episodes_since(last_distilled_at)
            if not episodes:
                print(MM.SEMANTIC_DISTILL_NO_NEW)
                return False
        else:
            from utils.memory.episodic import get_recent_episodes
            episodes = get_recent_episodes(limit=50)

        if not episodes:
            return False

        episode_text = "\n\n".join(
            f"[{ep['metadata'].get('chat_name', 'Chat')}]\n{ep['text']}"
            for ep in episodes
        )
        existing = read_semantic_memory()

        prompt = get_distillation_prompt(episodes=episode_text, existing=existing)

        new_content = _call_llm(prompt)
        if not new_content or not new_content.strip():
            print(MM.SEMANTIC_DISTILL_EMPTY)
            return False

        write_semantic_memory(new_content)
        print(MM.SEMANTIC_DISTILLED.format(facts=new_content.count("\n-")))
        return True

    except Exception as e:
        print(MM.SEMANTIC_DISTILL_ERROR.format(error=e))
        return False


def _call_llm(prompt: str) -> str:
    """Invoke the active LLM provider with a plain text prompt (no tools).

    Args:
        prompt: Full prompt string to send.

    Returns:
        LLM response text, or empty string on failure.
    """
    from utils.user_config import get_active_provider, get_provider_config, get_llm_config
    from resources.state_strings import ModelProviders as MP
    from langchain_core.messages import HumanMessage

    provider = get_active_provider()
    llm_cfg = get_llm_config()
    timeout = llm_cfg.get("callTimeout", 300)

    try:
        if provider == MP.GOOGLE:
            from langchain_google_genai import ChatGoogleGenerativeAI
            cfg = get_provider_config(MP.GOOGLE)
            llm = ChatGoogleGenerativeAI(
                model=cfg.get("agentModel", "gemini-2.5-flash"),
                temperature=0.3,
                api_key=cfg.get("apiKey", ""),
                timeout=timeout,
            )
        elif provider == MP.ANTHROPIC:
            from langchain_anthropic import ChatAnthropic
            cfg = get_provider_config(MP.ANTHROPIC)
            llm = ChatAnthropic(  # type: ignore[call-arg]
                model=cfg.get("model", "claude-sonnet-4-5-20250929"),
                api_key=cfg.get("apiKey", ""),  # type: ignore[call-arg]
                temperature=0.3,
            )
        elif provider == MP.OLLAMA:
            from langchain_ollama import ChatOllama
            cfg = get_provider_config(MP.OLLAMA)
            llm = ChatOllama(  # type: ignore[call-arg]
                model=cfg.get("model", "qwen3.5:2b"),
                base_url=cfg.get("baseUrl", "http://127.0.0.1:11434"),
                temperature=0.3,
            )
        elif provider == MP.HUGGINGFACE:
            from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint
            cfg = get_provider_config(MP.HUGGINGFACE)
            endpoint = HuggingFaceEndpoint(  # type: ignore[call-arg]
                repo_id=cfg.get("model", "meta-llama/Llama-3.1-8B-Instruct"),
                task="text-generation",
                max_new_tokens=1024,
                temperature=0.3,
                huggingfacehub_api_token=cfg.get("apiKey", ""),
            )
            llm = ChatHuggingFace(llm=endpoint)
        else:
            print(MM.SEMANTIC_DISTILL_ERROR.format(error=f"Unknown provider: {provider}"))
            return ""

        response = llm.invoke([HumanMessage(content=prompt)])
        return response.content if hasattr(response, "content") else str(response)

    except Exception as e:
        print(MM.SEMANTIC_DISTILL_ERROR.format(error=e))
        return ""
