"""MemoryManager — orchestrates episodic + semantic context retrieval and post-run indexing."""

import json
import time
import threading
from typing import Optional, Tuple

from utils.user_config import get_memory_config
from utils.data_dir import get_memory_dir
from resources.log_strings import MemoryMessages as MM


# Responses that carry no useful information and should never be indexed
_SKIP_PATTERNS = (
    "Error:",
    "I reached my maximum",
    "No answer",
    "I don't have access to that information",
    "I don't know your",
    "I don't have any information",
)

_DISTILLATION_STATE_FILE = "distillation_state.json"
_distilling = threading.RLock()  # an answer and the hourly job can both start a distillation


def _load_distillation_state() -> dict:
    """Return persisted distillation state, defaulting to zero/never."""
    path = get_memory_dir() / _DISTILLATION_STATE_FILE
    defaults = {"episodes_since_last_distillation": 0, "last_distilled_at": 0.0}
    if not path.exists():
        return defaults
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        return {**defaults, **state}
    except Exception:
        return defaults


def _save_distillation_state(state: dict) -> None:
    path = get_memory_dir() / _DISTILLATION_STATE_FILE
    try:
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception:
        pass


class MemoryManager:
    """Manages episodic and semantic memory: retrieves context before a run, indexes after."""

    def build_context(self, question: str, chat_id: Optional[str]) -> Tuple[str, str]:
        """Retrieve episodic and semantic context for injection into the system prompt.

        Args:
            question: The current user question.
            chat_id: Current chat group ID (episodes from this chat are excluded).

        Returns:
            Tuple of (episodic_context, semantic_context). Either may be empty string
            if memory is disabled, no results meet the threshold, or retrieval fails.
        """
        cfg = get_memory_config()
        if not cfg.get("enabled", True):
            return "", ""

        episodic = self._build_episodic_context(question, chat_id, cfg)
        semantic = self._build_semantic_context(cfg)
        return episodic, semantic

    def _build_episodic_context(self, question: str, chat_id: Optional[str], cfg: dict) -> str:
        """Retrieve formatted episodic context."""
        episodic_cfg = cfg.get("episodic", {})
        if not episodic_cfg.get("enabled", True):
            return ""

        top_k = episodic_cfg.get("topK", 3)
        threshold = episodic_cfg.get("similarityThreshold", 0.40)

        from utils.memory.episodic import retrieve_similar_episodes

        episodes = retrieve_similar_episodes(
            question=question,
            exclude_chat_id=chat_id,
            top_k=top_k,
            threshold=threshold,
        )

        if not episodes:
            return ""

        lines = []
        for ep in episodes:
            meta = ep["metadata"]
            chat_name = meta.get("chat_name", "Past chat")
            lines.append(f"[{chat_name}]")
            lines.append(ep["text"])
            lines.append("")

        return "\n".join(lines).rstrip()

    def _build_semantic_context(self, cfg: dict) -> str:
        """Read semantic_memory.md if semantic memory is enabled."""
        semantic_cfg = cfg.get("semantic", {})
        if not semantic_cfg.get("enabled", True):
            return ""

        from utils.memory.semantic import read_semantic_memory
        return read_semantic_memory()

    def post_run_index(
        self,
        chat_id: str,
        chat_name: str,
        msg_index: int,
        question: str,
        answer: str,
        has_file: bool = False,
    ) -> None:
        """Index a completed Q&A episode and trigger distillation if due.

        Skips indexing if memory is disabled, the answer signals an error,
        or the episode is from CLI mode (no chat_id).

        Args:
            chat_id: Chat group ID.
            chat_name: Human-readable chat name.
            msg_index: Message position in the chat (used for unique doc ID).
            question: The user's question.
            answer: The agent's answer.
            has_file: Whether the question referenced a file.
        """
        if not chat_id:
            return

        cfg = get_memory_config()
        if not cfg.get("enabled", True):
            return
        if not cfg.get("episodic", {}).get("enabled", True):
            print(MM.EPISODIC_SKIPPED_DISABLED)
            return

        if not answer.strip() or any(answer.startswith(p) for p in _SKIP_PATTERNS):
            print(MM.EPISODIC_SKIPPED_ERROR)
            return

        from utils.memory.episodic import index_episode

        index_episode(
            chat_id=chat_id,
            chat_name=chat_name,
            msg_index=msg_index,
            question=question,
            answer=answer,
            has_file=has_file,
        )

        threading.Thread(target=self._maybe_distill, args=(cfg,), daemon=True).start()

    def _maybe_distill(self, cfg: dict) -> None:
        """Increment episode counter and run distillation when the N-count threshold is reached."""
        semantic_cfg = cfg.get("semantic", {})
        if not semantic_cfg.get("enabled", True):
            return

        every_n = semantic_cfg.get("distillationEveryN", 20)
        with _distilling:
            state = _load_distillation_state()
            count = state.get("episodes_since_last_distillation", 0) + 1

            if count >= every_n:
                ran = self.run_distillation()
                if not ran:
                    # Keep counter so we retry on the next episode
                    _save_distillation_state({
                        "episodes_since_last_distillation": count,
                        "last_distilled_at": state.get("last_distilled_at", 0.0),
                    })
            else:
                _save_distillation_state({
                    "episodes_since_last_distillation": count,
                    "last_distilled_at": state.get("last_distilled_at", 0.0),
                })

    def run_distillation(self) -> bool:
        """Run semantic distillation immediately, regardless of the episode counter.

        Can be called from any context: post-run trigger, a scheduled task,
        a timed job, or a manual /distill-memory command.

        Reads last_distilled_at from state so the distiller receives only genuinely
        new episodes. Updates state on success (resets counter, advances timestamp).

        Returns:
            True if distillation ran and semantic_memory.md was updated.
        """
        cfg = get_memory_config()
        if not cfg.get("enabled", True):
            return False
        if not cfg.get("semantic", {}).get("enabled", True):
            print(MM.SEMANTIC_SKIPPED_DISABLED)
            return False

        from utils.memory.distiller import run_distillation as _distill
        with _distilling:
            state = _load_distillation_state()
            last_distilled_at = state.get("last_distilled_at", 0.0)
            started_at = time.time()  # episodes saved from now on are for the next distillation
            ran = _distill(last_distilled_at=last_distilled_at)
            if ran:
                _save_distillation_state({
                    "episodes_since_last_distillation": 0,
                    "last_distilled_at": started_at,
                })
        return ran

    def run_pruning(self) -> int:
        """Prune old episodes from the episodic collection if over the configured limit.

        Protects episodes that haven't been distilled yet. Safe to call at any time.

        Returns:
            Number of episodes deleted, or 0 if pruning was not needed.
        """
        cfg = get_memory_config()
        max_eps = cfg.get("episodic", {}).get("maxEpisodes", 120)
        state = _load_distillation_state()
        from utils.memory.episodic import prune_episodes
        count = prune_episodes(max_eps, protect_after_timestamp=state["last_distilled_at"])
        if count:
            print(MM.EPISODIC_PRUNED.format(count=count))
        return count

    def clear_episodic(self) -> str:
        """Wipe all episodes from the ChromaDB episodic collection.

        Returns:
            Human-readable confirmation string.
        """
        from utils.memory.episodic import clear_episodic_collection
        count = clear_episodic_collection()
        print(MM.EPISODIC_CLEARED.format(count=count))
        return MM.EPISODIC_CLEARED.format(count=count)

    def clear_semantic(self) -> str:
        """Delete semantic_memory.md.

        Returns:
            Human-readable confirmation string.
        """
        from utils.memory.semantic import clear_semantic_memory
        cleared = clear_semantic_memory()
        msg = MM.SEMANTIC_CLEARED if cleared else MM.SEMANTIC_CLEAR_ALREADY_EMPTY
        print(msg)
        return msg

    def clear_all(self) -> str:
        """Wipe both episodic and semantic memory.

        Returns:
            Human-readable confirmation string.
        """
        from utils.memory.episodic import clear_episodic_collection
        from utils.memory.semantic import clear_semantic_memory
        count = clear_episodic_collection()
        clear_semantic_memory()
        msg = MM.MEMORY_CLEARED.format(count=count)
        print(msg)
        return msg
