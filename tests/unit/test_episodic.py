"""Unit tests for utils/memory/episodic.py — all functions except prune_episodes (covered in test_episodic_pruning.py)."""

import pytest
from unittest.mock import MagicMock, patch


def _patch_col(col):
    return patch("utils.memory.chroma_client.get_episodic_collection", return_value=col)


def _empty_col():
    col = MagicMock()
    col.count.return_value = 0
    return col


def _col_with_docs(docs, metas, distances=None):
    col = MagicMock()
    col.count.return_value = len(docs)
    col.query.return_value = {
        "documents": [docs],
        "metadatas": [metas],
        "distances": [distances or [0.1] * len(docs)],
    }
    col.get.return_value = {
        "ids": [f"id_{i}" for i in range(len(docs))],
        "documents": docs,
        "metadatas": metas,
    }
    return col


# ---------------------------------------------------------------------------
# index_episode
# ---------------------------------------------------------------------------

class TestIndexEpisode:
    def test_upserts_correct_doc_id(self):
        from utils.memory.episodic import index_episode
        col = MagicMock()
        with _patch_col(col):
            index_episode("chat1", "My Chat", 3, "Q?", "A.")
        assert col.upsert.call_args.kwargs["ids"] == ["chat1_msg_3"]

    def test_text_contains_question_and_answer(self):
        from utils.memory.episodic import index_episode
        col = MagicMock()
        with _patch_col(col):
            index_episode("c1", "Chat", 0, "Q text", "A text")
        doc = col.upsert.call_args.kwargs["documents"][0]
        assert "Q text" in doc
        assert "A text" in doc

    def test_metadata_fields(self):
        from utils.memory.episodic import index_episode
        col = MagicMock()
        with _patch_col(col):
            index_episode("c1", "Chat", 0, "Q", "A", tools_used=["tool1"], has_file=True)
        meta = col.upsert.call_args.kwargs["metadatas"][0]
        assert meta["chat_id"] == "c1"
        assert meta["has_file"] is True
        assert "tool1" in meta["tools_used"]

    def test_no_tools_produces_empty_string(self):
        from utils.memory.episodic import index_episode
        col = MagicMock()
        with _patch_col(col):
            index_episode("c1", "Chat", 0, "Q", "A")
        meta = col.upsert.call_args.kwargs["metadatas"][0]
        assert meta["tools_used"] == ""

    def test_keeps_the_given_timestamp(self):
        from utils.memory.episodic import index_episode
        col = MagicMock()
        with _patch_col(col):
            index_episode("c1", "Chat", 0, "Q", "A", timestamp=123)
        assert col.upsert.call_args.kwargs["metadatas"][0]["timestamp"] == 123

    def test_exception_does_not_propagate(self):
        from utils.memory.episodic import index_episode
        col = MagicMock()
        col.upsert.side_effect = Exception("db error")
        with _patch_col(col):
            index_episode("c1", "Chat", 0, "Q", "A")  # must not raise


# ---------------------------------------------------------------------------
# retrieve_similar_episodes
# ---------------------------------------------------------------------------

class TestRetrieveSimilarEpisodes:
    def test_empty_collection_returns_empty(self):
        from utils.memory.episodic import retrieve_similar_episodes
        with _patch_col(_empty_col()):
            assert retrieve_similar_episodes("question") == []

    def test_above_threshold_returned(self):
        from utils.memory.episodic import retrieve_similar_episodes
        col = _col_with_docs(["Q: hi\nA: hello"], [{"chat_id": "c1"}], distances=[0.1])
        with _patch_col(col):
            results = retrieve_similar_episodes("hi", threshold=0.5)
        assert len(results) == 1
        assert results[0]["similarity"] == pytest.approx(0.9)

    def test_below_threshold_filtered_out(self):
        from utils.memory.episodic import retrieve_similar_episodes
        col = _col_with_docs(["Q: hi\nA: hello"], [{"chat_id": "c1"}], distances=[0.9])
        with _patch_col(col):
            results = retrieve_similar_episodes("hi", threshold=0.5)
        assert results == []

    def test_excluded_chat_id_filtered(self):
        from utils.memory.episodic import retrieve_similar_episodes
        col = _col_with_docs(["Q: hi\nA: hello"], [{"chat_id": "exclude_me"}], distances=[0.1])
        with _patch_col(col):
            results = retrieve_similar_episodes("hi", exclude_chat_id="exclude_me", threshold=0.0)
        assert results == []

    def test_top_k_respected(self):
        from utils.memory.episodic import retrieve_similar_episodes
        docs = ["Q: a\nA: 1", "Q: b\nA: 2", "Q: c\nA: 3"]
        metas = [{"chat_id": "c1"}, {"chat_id": "c2"}, {"chat_id": "c3"}]
        col = _col_with_docs(docs, metas, distances=[0.1, 0.2, 0.3])
        with _patch_col(col):
            results = retrieve_similar_episodes("q", top_k=2, threshold=0.0)
        assert len(results) <= 2

    def test_exception_returns_empty(self):
        from utils.memory.episodic import retrieve_similar_episodes
        col = MagicMock()
        col.count.side_effect = Exception("fail")
        with _patch_col(col):
            assert retrieve_similar_episodes("q") == []


# ---------------------------------------------------------------------------
# clear_episodic_collection
# ---------------------------------------------------------------------------

class TestClearEpisodicCollection:
    def test_deletes_all_ids_and_returns_count(self):
        from utils.memory.episodic import clear_episodic_collection
        col = MagicMock()
        col.get.return_value = {"ids": ["a", "b", "c"]}
        with _patch_col(col):
            result = clear_episodic_collection()
        assert result == 3
        col.delete.assert_called_once_with(ids=["a", "b", "c"])

    def test_empty_collection_returns_zero(self):
        from utils.memory.episodic import clear_episodic_collection
        col = MagicMock()
        col.get.return_value = {"ids": []}
        with _patch_col(col):
            result = clear_episodic_collection()
        assert result == 0
        col.delete.assert_not_called()

    def test_exception_returns_zero(self):
        from utils.memory.episodic import clear_episodic_collection
        col = MagicMock()
        col.get.side_effect = Exception("fail")
        with _patch_col(col):
            assert clear_episodic_collection() == 0


# ---------------------------------------------------------------------------
# get_episodes_since
# ---------------------------------------------------------------------------

class TestGetEpisodesSince:
    def test_empty_collection_returns_empty(self):
        from utils.memory.episodic import get_episodes_since
        with _patch_col(_empty_col()):
            assert get_episodes_since(1000.0) == []

    def test_returns_sorted_newest_first(self):
        from utils.memory.episodic import get_episodes_since
        col = MagicMock()
        col.count.return_value = 2
        col.get.return_value = {
            "documents": ["old doc", "new doc"],
            "metadatas": [{"timestamp": 100}, {"timestamp": 200}],
        }
        with _patch_col(col):
            results = get_episodes_since(50.0)
        assert results[0]["metadata"]["timestamp"] == 200

    def test_exception_returns_empty(self):
        from utils.memory.episodic import get_episodes_since
        col = MagicMock()
        col.count.side_effect = Exception("fail")
        with _patch_col(col):
            assert get_episodes_since(0.0) == []


# ---------------------------------------------------------------------------
# get_recent_episodes
# ---------------------------------------------------------------------------

class TestGetRecentEpisodes:
    def test_empty_collection_returns_empty(self):
        from utils.memory.episodic import get_recent_episodes
        with _patch_col(_empty_col()):
            assert get_recent_episodes() == []

    def test_returns_sorted_newest_first(self):
        from utils.memory.episodic import get_recent_episodes
        col = MagicMock()
        col.count.return_value = 3
        col.get.return_value = {
            "documents": ["a", "b", "c"],
            "metadatas": [{"timestamp": 300}, {"timestamp": 100}, {"timestamp": 200}],
        }
        with _patch_col(col):
            results = get_recent_episodes()
        timestamps = [r["metadata"]["timestamp"] for r in results]
        assert timestamps == sorted(timestamps, reverse=True)

    def test_respects_limit(self):
        from utils.memory.episodic import get_recent_episodes
        col = MagicMock()
        col.count.return_value = 5
        col.get.return_value = {
            "documents": ["a", "b", "c", "d", "e"],
            "metadatas": [{"timestamp": i * 100} for i in range(5)],
        }
        with _patch_col(col):
            results = get_recent_episodes(limit=2)
        assert len(results) == 2

    def test_exception_returns_empty(self):
        from utils.memory.episodic import get_recent_episodes
        col = MagicMock()
        col.count.side_effect = Exception("fail")
        with _patch_col(col):
            assert get_recent_episodes() == []
