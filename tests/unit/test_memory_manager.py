"""Unit tests for utils/memory/memory_manager.py — no ChromaDB, no LLM."""

import json
import threading
import time
import pytest
from unittest.mock import patch, MagicMock
from utils.memory.memory_manager import (
    MemoryManager,
    _load_distillation_state,
    _save_distillation_state,
    _SKIP_PATTERNS,
)


# ---------------------------------------------------------------------------
# Distillation state persistence
# ---------------------------------------------------------------------------

class TestDistillationState:
    def test_defaults_when_file_missing(self, tmp_memory_dir):
        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 0
        assert state["last_distilled_at"] == 0.0

    def test_roundtrip(self, tmp_memory_dir):
        _save_distillation_state({"episodes_since_last_distillation": 5, "last_distilled_at": 12345.0})
        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 5
        assert state["last_distilled_at"] == 12345.0

    def test_corrupt_file_returns_defaults(self, tmp_memory_dir):
        (tmp_memory_dir / "distillation_state.json").write_text("not json", encoding="utf-8")
        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 0


# ---------------------------------------------------------------------------
# build_context — disabled memory
# ---------------------------------------------------------------------------

class TestBuildContextDisabled:
    def test_returns_empty_tuple_when_disabled(self):
        with patch("utils.memory.memory_manager.get_memory_config", return_value={"enabled": False}):
            result = MemoryManager().build_context("hello", "chat-1")
        assert result == ("", "")

    def test_returns_tuple(self):
        with patch("utils.memory.memory_manager.get_memory_config", return_value={"enabled": False}):
            result = MemoryManager().build_context("hello", None)
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_episodic_disabled_returns_empty_episodic(self):
        cfg = {
            "enabled": True,
            "episodic": {"enabled": False},
            "semantic": {"enabled": False},
        }
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg):
            episodic, semantic = MemoryManager().build_context("question", "chat-1")
        assert episodic == ""
        assert semantic == ""


# ---------------------------------------------------------------------------
# build_context â€” enabled memory
# ---------------------------------------------------------------------------

class TestBuildContextEnabled:
    def test_formats_episodic_and_semantic_context(self):
        cfg = {
            "enabled": True,
            "episodic": {"enabled": True, "topK": 2, "similarityThreshold": 0.7},
            "semantic": {"enabled": True},
        }
        episodes = [
            {"metadata": {"chat_name": "Trip Planning"}, "text": "Booked flights."},
            {"metadata": {}, "text": "Prefers aisle seats."},
        ]
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.retrieve_similar_episodes", return_value=episodes) as mock_retrieve, \
             patch("utils.memory.semantic.read_semantic_memory", return_value="User likes short answers."):
            episodic, semantic = MemoryManager().build_context("travel?", "chat-current")

        mock_retrieve.assert_called_once_with(
            question="travel?",
            exclude_chat_id="chat-current",
            top_k=2,
            threshold=0.7,
        )
        assert "[Trip Planning]" in episodic
        assert "[Past chat]" in episodic
        assert "Booked flights." in episodic
        assert semantic == "User likes short answers."

    def test_empty_retrieval_returns_empty_episodic_context(self):
        cfg = {"enabled": True, "episodic": {"enabled": True}, "semantic": {"enabled": False}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.retrieve_similar_episodes", return_value=[]):
            episodic, semantic = MemoryManager().build_context("q", None)
        assert episodic == ""
        assert semantic == ""


# ---------------------------------------------------------------------------
# post_run_index — skip patterns
# ---------------------------------------------------------------------------

class TestPostRunIndexSkipPatterns:
    # index_episode is imported locally inside post_run_index, so patch at the source.

    def _run_with_answer(self, answer: str) -> MagicMock:
        """Call post_run_index with a given answer, mocking out all side effects."""
        cfg = {"enabled": True, "episodic": {"enabled": True}, "semantic": {"enabled": True}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.index_episode") as mock_idx:
            MemoryManager().post_run_index(
                chat_id="chat-1",
                chat_name="Chat",
                msg_index=0,
                question="Q",
                answer=answer,
            )
            return mock_idx

    def test_no_chat_id_skips_indexing(self):
        cfg = {"enabled": True, "episodic": {"enabled": True}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.index_episode") as mock_idx:
            MemoryManager().post_run_index(
                chat_id="",  # empty = CLI mode
                chat_name="Chat",
                msg_index=0,
                question="Q",
                answer="A good answer",
            )
        mock_idx.assert_not_called()

    def test_error_answer_skips_indexing(self):
        mock_idx = self._run_with_answer("Error: something went wrong")
        mock_idx.assert_not_called()

    def test_reached_max_answer_skips(self):
        mock_idx = self._run_with_answer("I reached my maximum step limit")
        mock_idx.assert_not_called()

    def test_no_answer_answer_skips(self):
        mock_idx = self._run_with_answer("No answer found")
        mock_idx.assert_not_called()

    def test_empty_answer_skips(self):
        mock_idx = self._run_with_answer("   ")
        mock_idx.assert_not_called()

    @pytest.mark.parametrize("pattern", _SKIP_PATTERNS)
    def test_all_skip_patterns_skipped(self, pattern):
        mock_idx = self._run_with_answer(pattern + " more text")
        mock_idx.assert_not_called()

    def test_good_answer_calls_index(self, tmp_memory_dir):
        cfg = {"enabled": True, "episodic": {"enabled": True}, "semantic": {"enabled": True, "distillationEveryN": 999}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.index_episode") as mock_idx, \
             patch("threading.Thread") as mock_thread:
            mock_thread.return_value.start = MagicMock()
            MemoryManager().post_run_index(
                chat_id="chat-1",
                chat_name="Chat",
                msg_index=0,
                question="Q",
                answer="Paris",
            )
        mock_idx.assert_called_once()

    def test_memory_disabled_skips_indexing(self):
        with patch("utils.memory.memory_manager.get_memory_config", return_value={"enabled": False}), \
             patch("utils.memory.episodic.index_episode") as mock_idx:
            MemoryManager().post_run_index("chat-1", "Chat", 0, "Q", "A")
        mock_idx.assert_not_called()

    def test_episodic_disabled_skips_indexing(self):
        cfg = {"enabled": True, "episodic": {"enabled": False}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.index_episode") as mock_idx:
            MemoryManager().post_run_index("chat-1", "Chat", 0, "Q", "A")
        mock_idx.assert_not_called()

    def test_has_file_is_passed_to_index_episode(self):
        cfg = {"enabled": True, "episodic": {"enabled": True}, "semantic": {"enabled": False}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.index_episode") as mock_idx, \
             patch("threading.Thread") as mock_thread:
            MemoryManager().post_run_index("chat-1", "Chat", 2, "Q", "A", has_file=True)

        mock_idx.assert_called_once_with(
            chat_id="chat-1",
            chat_name="Chat",
            msg_index=2,
            question="Q",
            answer="A",
            has_file=True,
        )
        mock_thread.assert_called_once()


# ---------------------------------------------------------------------------
# run_distillation — disabled branches
# ---------------------------------------------------------------------------

class TestRunDistillation:
    def test_returns_false_when_memory_disabled(self):
        with patch("utils.memory.memory_manager.get_memory_config", return_value={"enabled": False}):
            assert MemoryManager().run_distillation() is False

    def test_returns_false_when_semantic_disabled(self):
        cfg = {"enabled": True, "semantic": {"enabled": False}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg):
            assert MemoryManager().run_distillation() is False

    def test_success_updates_distillation_state(self, tmp_memory_dir):
        cfg = {"enabled": True, "semantic": {"enabled": True}}
        _save_distillation_state({"episodes_since_last_distillation": 4, "last_distilled_at": 12.0})
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.distiller.run_distillation", return_value=True) as mock_distill, \
             patch("utils.memory.memory_manager.time.time", return_value=99.0):
            assert MemoryManager().run_distillation() is True

        mock_distill.assert_called_once_with(last_distilled_at=12.0)
        state = _load_distillation_state()
        assert state == {"episodes_since_last_distillation": 0, "last_distilled_at": 99.0}

    def test_unsuccessful_distillation_keeps_existing_state(self, tmp_memory_dir):
        cfg = {"enabled": True, "semantic": {"enabled": True}}
        _save_distillation_state({"episodes_since_last_distillation": 4, "last_distilled_at": 12.0})
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.distiller.run_distillation", return_value=False):
            assert MemoryManager().run_distillation() is False

        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 4
        assert state["last_distilled_at"] == 12.0

    def test_an_answer_saved_meanwhile_is_left_for_the_next_distillation(self, tmp_memory_dir):
        cfg = {"enabled": True, "semantic": {"enabled": True}}
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.memory_manager.time.time", return_value=100.0) as clock:

            def distill(last_distilled_at):
                clock.return_value = 130.0  # the LLM needs 30 seconds
                return True

            with patch("utils.memory.distiller.run_distillation", side_effect=distill):
                MemoryManager().run_distillation()
        assert _load_distillation_state()["last_distilled_at"] == 100.0

    def test_the_hourly_job_and_an_answer_take_turns(self, tmp_memory_dir):
        """The second one starts where the first one ended, and does not undo what it saved."""
        cfg = {"enabled": True, "semantic": {"enabled": True, "distillationEveryN": 1}}
        running, most_at_once, seen = [], [], []

        def distill(last_distilled_at):
            running.append(1)
            most_at_once.append(len(running))
            seen.append(last_distilled_at)
            time.sleep(0.2)
            running.pop()
            return len(seen) == 1  # nothing new is left for the second one

        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.distiller.run_distillation", side_effect=distill):
            threads = [threading.Thread(target=MemoryManager().run_distillation),
                       threading.Thread(target=MemoryManager()._maybe_distill, args=(cfg,))]
            for thread in threads:
                thread.start()
                time.sleep(0.05)
            for thread in threads:
                thread.join()
        assert most_at_once == [1, 1]
        assert seen[0] == 0.0 and seen[1] > 0
        assert _load_distillation_state()["last_distilled_at"] == seen[1]


# ---------------------------------------------------------------------------
# clear_episodic / clear_semantic / clear_all
# ---------------------------------------------------------------------------

class TestClearMethods:
    def test_clear_episodic_calls_collection_clear(self):
        with patch("utils.memory.episodic.clear_episodic_collection", return_value=5) as mock_clear:
            result = MemoryManager().clear_episodic()
        mock_clear.assert_called_once()
        assert "5" in result  # count appears in message

    def test_clear_semantic_when_file_exists(self):
        with patch("utils.memory.semantic.clear_semantic_memory", return_value=True):
            result = MemoryManager().clear_semantic()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_clear_semantic_when_already_empty(self):
        with patch("utils.memory.semantic.clear_semantic_memory", return_value=False):
            result = MemoryManager().clear_semantic()
        assert isinstance(result, str)

    def test_clear_all_calls_both(self):
        with patch("utils.memory.episodic.clear_episodic_collection", return_value=3) as mock_ep, \
             patch("utils.memory.semantic.clear_semantic_memory", return_value=True) as mock_sem:
            result = MemoryManager().clear_all()
        mock_ep.assert_called_once()
        mock_sem.assert_called_once()
        assert isinstance(result, str)


# ---------------------------------------------------------------------------
# _maybe_distill — counter increment and threshold logic
# ---------------------------------------------------------------------------

class TestMaybeDistill:
    def _cfg(self, every_n: int = 20) -> dict:
        return {
            "enabled": True,
            "semantic": {"enabled": True, "distillationEveryN": every_n},
        }

    def test_increments_counter_below_threshold(self, tmp_memory_dir):
        mm = MemoryManager()
        mm._maybe_distill(self._cfg(every_n=10))
        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 1

    def test_counter_accumulates_across_calls(self, tmp_memory_dir):
        mm = MemoryManager()
        mm._maybe_distill(self._cfg(every_n=10))
        mm._maybe_distill(self._cfg(every_n=10))
        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 2

    def test_runs_distillation_at_threshold(self, tmp_memory_dir):
        _save_distillation_state({"episodes_since_last_distillation": 9, "last_distilled_at": 0.0})
        with patch("utils.memory.distiller.run_distillation", return_value=True) as mock_distill:
            MemoryManager()._maybe_distill(self._cfg(every_n=10))
        mock_distill.assert_called_once()

    def test_resets_counter_after_successful_distillation(self, tmp_memory_dir):
        _save_distillation_state({"episodes_since_last_distillation": 9, "last_distilled_at": 0.0})
        with patch("utils.memory.distiller.run_distillation", return_value=True):
            MemoryManager()._maybe_distill(self._cfg(every_n=10))
        state = _load_distillation_state()
        assert state["episodes_since_last_distillation"] == 0

    def test_keeps_counter_when_distillation_fails(self, tmp_memory_dir):
        _save_distillation_state({"episodes_since_last_distillation": 9, "last_distilled_at": 0.0})
        with patch("utils.memory.distiller.run_distillation", return_value=False):
            MemoryManager()._maybe_distill(self._cfg(every_n=10))
        state = _load_distillation_state()
        # count advances to 10 and is kept (not reset) when distillation fails
        assert state["episodes_since_last_distillation"] == 10

    def test_skips_when_semantic_disabled(self, tmp_memory_dir):
        cfg = {"semantic": {"enabled": False}}
        with patch("utils.memory.distiller.run_distillation") as mock_distill:
            MemoryManager()._maybe_distill(cfg)
        mock_distill.assert_not_called()


# ---------------------------------------------------------------------------
# run_pruning
# ---------------------------------------------------------------------------

class TestRunPruning:
    def test_calls_prune_episodes_with_config_values(self, tmp_memory_dir):
        cfg = {
            "enabled": True,
            "episodic": {"enabled": True, "maxEpisodes": 50},
            "semantic": {"enabled": True},
        }
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.prune_episodes", return_value=5) as mock_prune:
            result = MemoryManager().run_pruning()
        mock_prune.assert_called_once()
        assert mock_prune.call_args[0][0] == 50  # max_count
        assert result == 5

    def test_passes_last_distilled_at_as_protect_timestamp(self, tmp_memory_dir):
        _save_distillation_state({"episodes_since_last_distillation": 0, "last_distilled_at": 12345.0})
        cfg = {
            "enabled": True,
            "episodic": {"enabled": True, "maxEpisodes": 100},
            "semantic": {"enabled": True},
        }
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.prune_episodes", return_value=0) as mock_prune:
            MemoryManager().run_pruning()
        assert mock_prune.call_args[1]["protect_after_timestamp"] == 12345.0

    def test_returns_zero_when_nothing_pruned(self, tmp_memory_dir):
        cfg = {
            "enabled": True,
            "episodic": {"enabled": True, "maxEpisodes": 120},
            "semantic": {"enabled": True},
        }
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.prune_episodes", return_value=0):
            assert MemoryManager().run_pruning() == 0

    def test_uses_default_max_episodes_when_not_configured(self, tmp_memory_dir):
        cfg = {
            "enabled": True,
            "episodic": {},  # no maxEpisodes key
            "semantic": {"enabled": True},
        }
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.prune_episodes", return_value=0) as mock_prune:
            MemoryManager().run_pruning()
        assert mock_prune.call_args[0][0] == 120  # default

    def test_prints_when_pruning_deletes_episodes(self, tmp_memory_dir, capsys):
        cfg = {
            "enabled": True,
            "episodic": {"enabled": True, "maxEpisodes": 10},
            "semantic": {"enabled": True},
        }
        with patch("utils.memory.memory_manager.get_memory_config", return_value=cfg), \
             patch("utils.memory.episodic.prune_episodes", return_value=2):
            assert MemoryManager().run_pruning() == 2
        assert "2" in capsys.readouterr().out
