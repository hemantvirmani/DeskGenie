"""Semantic memory distiller — extracts durable user facts from recent episodes.

The distiller is intentionally decoupled from post-run indexing so it can be
triggered by any caller: post_run_index (every N queries), a scheduled task,
a timed job, or a manual /distill-memory command.
"""

from resources.log_strings import MemoryMessages as MM
from resources.system_prompt import get_distillation_prompt
from utils.log_streamer import get_global_logger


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

        # Oldest first, so the LLM can tell which of two contradicting facts is newer
        episode_text = "\n\n".join(
            f"[{ep['metadata'].get('chat_name', 'Chat')}]\n{ep['text']}"
            for ep in reversed(episodes)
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
        get_global_logger().warning(MM.SEMANTIC_DISTILL_ERROR.format(error=e))
        return False


def _call_llm(prompt: str) -> str:
    """Invoke the agent role's primary LLM with a plain text prompt (no tools).

    Args:
        prompt: Full prompt string to send.

    Returns:
        LLM response text, or empty string on failure.
    """
    from agents.llm_factory import build_chat_model
    from langchain_core.messages import HumanMessage
    from utils.user_config import get_role_config
    from utils.utils import extract_text_from_content

    try:
        llm = build_chat_model(get_role_config("agent")["primary"], temperature=0.3)
        return extract_text_from_content(llm.invoke([HumanMessage(content=prompt)]).content)
    except Exception as e:
        get_global_logger().warning(MM.SEMANTIC_DISTILL_ERROR.format(error=e))
        return ""
