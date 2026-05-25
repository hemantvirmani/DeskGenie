"""Unit tests for utils/memory/memory_manager.py — no ChromaDB, no LLM."""

import json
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
