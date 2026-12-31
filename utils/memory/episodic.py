"""Episodic memory — index and retrieve past Q&A episodes via ChromaDB."""

import time
from typing import Optional
from resources.log_strings import MemoryMessages as MM
from utils.log_streamer import get_global_logger


def index_episode(
    chat_id: str,
    chat_name: str,
    msg_index: int,
    question: str,
    answer: str,
    tools_used: Optional[list] = None,
    has_file: bool = False,
    timestamp: Optional[int] = None,
) -> None:
    """Store a Q&A episode in the ChromaDB episodic collection.

    Args:
        chat_id: Chat group ID (used as part of the document ID).
        chat_name: Human-readable chat name (displayed in retrieved context).
        msg_index: Message index within the chat (makes the ID unique per turn).
        question: The user's question.
        answer: The agent's answer.
        tools_used: List of tool names used during the run.
        has_file: Whether the question referenced a file.
        timestamp: Unix time (seconds) of the episode, or None for now.
    """
    from utils.memory.chroma_client import get_episodic_collection

    try:
        collection = get_episodic_collection()
        doc_id = f"{chat_id}_msg_{msg_index}"
        text = f"Q: {question}\nA: {answer}"
        metadata = {
            "chat_id": chat_id,
            "chat_name": chat_name,
            "msg_index": msg_index,
            "has_file": has_file,
            "tools_used": ",".join(tools_used or []),
            "timestamp": int(time.time()) if timestamp is None else timestamp,
        }
        collection.upsert(ids=[doc_id], documents=[text], metadatas=[metadata])
        print(MM.EPISODIC_INDEXED.format(doc_id=doc_id))
    except Exception as e:
        get_global_logger().warning(MM.EPISODIC_INDEX_ERROR.format(error=e))


def retrieve_similar_episodes(
    question: str,
    exclude_chat_id: Optional[str] = None,
    top_k: int = 3,
    threshold: float = 0.72,
) -> list:
    """Retrieve episodes from the past that are semantically similar to the question.

    Excludes episodes from the current chat session (already covered by short-term history).
    Only returns results above the similarity threshold.

    Args:
        question: The current question to match against.
        exclude_chat_id: Chat ID whose episodes are excluded.
        top_k: Maximum number of episodes to return.
        threshold: Minimum cosine similarity (0–1) for an episode to be included.

    Returns:
        List of dicts: [{text, metadata, similarity}], ordered by similarity descending.
        Empty list on any failure (graceful degradation).
    """
    from utils.memory.chroma_client import get_episodic_collection

    try:
        collection = get_episodic_collection()
        count = collection.count()
        if count == 0:
            return []

        # Query more than top_k so we have room to filter by threshold and chat_id
        n_results = min(top_k * 3, count)
        results = collection.query(
            query_texts=[question],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        episodes = []
        for doc, meta, dist in zip(docs, metas, dists):
            # ChromaDB cosine space: distance = 1 - cosine_similarity (for normalized embeddings)
            similarity = 1.0 - dist
            if similarity < threshold:
                continue
            if exclude_chat_id and meta.get("chat_id") == exclude_chat_id:
                continue
            episodes.append({"text": doc, "metadata": meta, "similarity": similarity})

        return episodes[:top_k]

    except Exception as e:
        get_global_logger().warning(MM.EPISODIC_QUERY_ERROR.format(error=e))
        return []


def prune_episodes(max_count: int, protect_after_timestamp: float) -> int:
    """Evict oldest episodes when the collection exceeds max_count.

    Episodes with timestamp > protect_after_timestamp are never evicted — they
    haven't been distilled yet and their information isn't in semantic_memory.md.
    Prunes down to 90% of max_count to avoid pruning on every subsequent insert.

    Args:
        max_count: Maximum episodes to retain in the collection.
        protect_after_timestamp: Unix timestamp; episodes newer than this are safe.

    Returns:
        Number of episodes deleted, or 0 if no pruning was needed.
    """
    from utils.memory.chroma_client import get_episodic_collection

    try:
        collection = get_episodic_collection()
        total = collection.count()
        if total <= max_count:
            return 0

        result = collection.get(include=["metadatas"])
        ids = result.get("ids") or []
        metas = result.get("metadatas") or []

        safe = [
            (doc_id, meta.get("timestamp", 0))
            for doc_id, meta in zip(ids, metas)
            if meta.get("timestamp", 0) <= protect_after_timestamp
        ]
        if not safe:
            return 0

        safe.sort(key=lambda x: x[1])  # oldest first
        target = total - int(max_count * 0.9)
        to_delete = [doc_id for doc_id, _ in safe[:target]]
        if not to_delete:
            return 0

        collection.delete(ids=to_delete)
        return len(to_delete)
    except Exception as e:
        get_global_logger().warning(MM.EPISODIC_QUERY_ERROR.format(error=e))
        return 0


def clear_episodic_collection() -> int:
    """Delete all episodes from the ChromaDB episodic collection.

    Returns:
        Number of episodes deleted, or 0 on failure.
    """
    from utils.memory.chroma_client import get_episodic_collection

    try:
        collection = get_episodic_collection()
        result = collection.get()
        ids = result.get("ids", [])
        if ids:
            collection.delete(ids=ids)
        return len(ids)
    except Exception as e:
        get_global_logger().warning(MM.EPISODIC_QUERY_ERROR.format(error=e))
        return 0


def get_episodes_since(since_timestamp: float, limit: int = 200) -> list:
    """Return episodes indexed after since_timestamp, sorted newest-first.

    Uses ChromaDB metadata filtering so only genuinely new episodes are fetched
    rather than a fixed-size recency window.

    Args:
        since_timestamp: Unix timestamp (seconds). Episodes with timestamp >
            this value are returned.
        limit: Safety cap on returned episodes.

    Returns:
        List of dicts: [{text, metadata}], newest first. Empty list on failure.
    """
    from utils.memory.chroma_client import get_episodic_collection

    try:
        collection = get_episodic_collection()
        if collection.count() == 0:
            return []

        result = collection.get(
            where={"timestamp": {"$gt": int(since_timestamp)}},
            include=["documents", "metadatas"],
        )
        docs = result.get("documents") or []
        metas = result.get("metadatas") or []

        episodes = [
            {"text": doc, "metadata": meta}
            for doc, meta in zip(docs, metas)
        ]
        episodes.sort(key=lambda e: e["metadata"].get("timestamp", 0), reverse=True)
        return episodes[:limit]

    except Exception as e:
        get_global_logger().warning(MM.EPISODIC_QUERY_ERROR.format(error=e))
        return []


def get_recent_episodes(limit: int = 20) -> list:
    """Return the *limit* most recent indexed episodes, sorted newest-first.

    Used by the distiller to extract semantic facts from recent interactions.
    Episodes without a timestamp (indexed before Phase 3) sort to the oldest end.

    Args:
        limit: Maximum number of episodes to return.

    Returns:
        List of dicts: [{text, metadata}], newest first. Empty list on failure.
    """
    from utils.memory.chroma_client import get_episodic_collection

    try:
        collection = get_episodic_collection()
        if collection.count() == 0:
            return []

        result = collection.get(include=["documents", "metadatas"])
        docs = result.get("documents") or []
        metas = result.get("metadatas") or []

        episodes = [
            {"text": doc, "metadata": meta}
            for doc, meta in zip(docs, metas)
        ]
        episodes.sort(key=lambda e: e["metadata"].get("timestamp", 0), reverse=True)
        return episodes[:limit]

    except Exception as e:
        get_global_logger().warning(MM.EPISODIC_QUERY_ERROR.format(error=e))
        return []
