"""Unit tests for utils/memory/episodic.py — prune_episodes() only.

All ChromaDB calls are mocked; no real collection is used.
"""

import pytest
from unittest.mock import patch, MagicMock

from utils.memory.episodic import prune_episodes


def _make_collection(ids: list, timestamps: list) -> MagicMock:
    """Return a mock ChromaDB collection with the given IDs and timestamps."""
    col = MagicMock()
    col.count.return_value = len(ids)
    col.get.return_value = {
        "ids": ids,
        "metadatas": [{"timestamp": t} for t in timestamps],
    }
    return col


def _patch_collection(col: MagicMock):
    return patch("utils.memory.chroma_client.get_episodic_collection", return_value=col)


# ---------------------------------------------------------------------------
# No-op cases
# ---------------------------------------------------------------------------

class TestPruneNoOp:
    def test_under_limit_does_nothing(self):
        col = _make_collection(["a", "b", "c"], [100, 200, 300])
        with _patch_collection(col):
            result = prune_episodes(max_count=10, protect_after_timestamp=0.0)
        assert result == 0
        col.delete.assert_not_called()

    def test_exactly_at_limit_does_nothing(self):
        ids = [str(i) for i in range(10)]
        timestamps = list(range(10))
        col = _make_collection(ids, timestamps)
        with _patch_collection(col):
            result = prune_episodes(max_count=10, protect_after_timestamp=0.0)
        assert result == 0
        col.delete.assert_not_called()

    def test_all_episodes_undistilled_does_nothing(self):
        # All timestamps are after protect_after_timestamp — none are safe to evict
        col = _make_collection(["a", "b", "c", "d"], [500, 600, 700, 800])
        with _patch_collection(col):
            # protect_after=400 means only timestamp <= 400 are safe; none qualify
            result = prune_episodes(max_count=2, protect_after_timestamp=400.0)
        assert result == 0
        col.delete.assert_not_called()

    def test_never_distilled_protects_all_episodes(self):
        # protect_after=0.0 means last_distilled_at=0 (never run) — all positive
        # timestamps are > 0, so all episodes are protected
        col = _make_collection(["a", "b", "c", "d"], [100, 200, 300, 400])
        with _patch_collection(col):
            result = prune_episodes(max_count=2, protect_after_timestamp=0.0)
        assert result == 0
        col.delete.assert_not_called()

    def test_chromadb_exception_returns_zero(self):
        col = MagicMock()
        col.count.side_effect = Exception("db error")
        with _patch_collection(col):
            result = prune_episodes(max_count=5, protect_after_timestamp=0.0)
        assert result == 0


# ---------------------------------------------------------------------------
# Pruning behaviour
# ---------------------------------------------------------------------------

class TestPruneEviction:
    def test_evicts_oldest_first(self):
        # 5 episodes, limit 3 → target = 5 - int(3 * 0.9) = 5 - 2 = 3 deleted
        ids = ["old1", "old2", "old3", "new1", "new2"]
        timestamps = [100, 200, 300, 400, 500]
        col = _make_collection(ids, timestamps)
        with _patch_collection(col):
            # protect_after=9999 simulates "all episodes distilled" → all safe to evict
            result = prune_episodes(max_count=3, protect_after_timestamp=9999.0)
        assert result == 3
        deleted = col.delete.call_args[1]["ids"]
        assert set(deleted) == {"old1", "old2", "old3"}

    def test_prunes_to_90_percent_of_limit(self):
        # 15 episodes, limit 10 → prune to int(10 * 0.9) = 9 → delete 6
        ids = [str(i) for i in range(15)]
        timestamps = list(range(15))
        col = _make_collection(ids, timestamps)
        with _patch_collection(col):
            result = prune_episodes(max_count=10, protect_after_timestamp=9999.0)
        assert result == 6

    def test_protects_undistilled_episodes(self):
        # Episodes 0-2 are old/distilled (timestamp <= 300), 3-5 are new (timestamp > 300)
        ids = ["e0", "e1", "e2", "e3", "e4", "e5"]
        timestamps = [100, 200, 300, 400, 500, 600]
        col = _make_collection(ids, timestamps)
        with _patch_collection(col):
            # protect_after=300: only e0, e1, e2 are safe to evict (timestamp <= 300)
            # total=6, limit=3 → target = 6 - int(3*0.9) = 6 - 2 = 4 to delete
            # but only 3 safe ones (e0, e1, e2) → deletes all 3
            result = prune_episodes(max_count=3, protect_after_timestamp=300.0)
        assert result == 3
        deleted = col.delete.call_args[1]["ids"]
        assert "e3" not in deleted
        assert "e4" not in deleted
        assert "e5" not in deleted

    def test_only_deletes_up_to_safe_count_when_insufficient(self):
        # 10 episodes over limit, but only 2 are safe to evict
        ids = [str(i) for i in range(10)]
        # Only first 2 have timestamp <= protect cutoff
        timestamps = [100, 200, 500, 600, 700, 800, 900, 1000, 1100, 1200]
        col = _make_collection(ids, timestamps)
        with _patch_collection(col):
            # protect_after=300 → only ids 0,1 are safe
            result = prune_episodes(max_count=5, protect_after_timestamp=300.0)
        # target = 10 - int(5 * 0.9) = 10 - 4 = 6, but only 2 safe → deletes 2
        assert result == 2

    def test_deletes_oldest_not_newest(self):
        ids = ["newest", "middle", "oldest"]
        timestamps = [1000, 500, 100]
        col = _make_collection(ids, timestamps)
        with _patch_collection(col):
            # total=3, limit=2 → target = 3 - int(2*0.9) = 3 - 1 = 2 to delete
            result = prune_episodes(max_count=2, protect_after_timestamp=9999.0)
        assert result == 2
        deleted = col.delete.call_args[1]["ids"]
        assert "oldest" in deleted
        assert "middle" in deleted
        assert "newest" not in deleted

    def test_episodes_missing_timestamp_treated_as_oldest(self):
        # Episodes without a timestamp field get timestamp=0, so they sort first
        col = MagicMock()
        col.count.return_value = 3
        col.get.return_value = {
            "ids": ["no_ts", "has_ts"],
            "metadatas": [{"chat_id": "x"}, {"timestamp": 999}],
        }
        # Patch count to trigger pruning
        col.count.return_value = 3
        with _patch_collection(col):
            result = prune_episodes(max_count=2, protect_after_timestamp=0.0)
        # no_ts has timestamp=0 which is NOT > 0, so it's safe to evict
        deleted = col.delete.call_args[1]["ids"]
        assert "no_ts" in deleted
