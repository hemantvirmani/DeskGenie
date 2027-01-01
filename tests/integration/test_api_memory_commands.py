"""Integration tests for memory slash-command routing in genie_api.py."""

import pytest
from unittest.mock import patch, MagicMock
from app.genie_api import _handle_memory_command
from resources.ui_strings import APIStrings as S


class TestHandleMemoryCommand:
    """_handle_memory_command is called before the agent for /clear-* messages."""

    def _mock_memory(self):
        m = MagicMock()
        m.clear_episodic.return_value = "Episodic cleared"
        m.clear_semantic.return_value = "Semantic cleared"
        m.clear_all.return_value = "All cleared"
        return m

    def test_clear_episodic(self):
        mock_mem = self._mock_memory()
        with patch("app.genie_api.MemoryManager", return_value=mock_mem):
            result = _handle_memory_command("/clear-episodic")
        mock_mem.clear_episodic.assert_called_once()
        assert result == "Episodic cleared"

    def test_clear_semantic(self):
        mock_mem = self._mock_memory()
        with patch("app.genie_api.MemoryManager", return_value=mock_mem):
            result = _handle_memory_command("/clear-semantic")
        mock_mem.clear_semantic.assert_called_once()
        assert result == "Semantic cleared"

    def test_clear_memory(self):
        mock_mem = self._mock_memory()
        with patch("app.genie_api.MemoryManager", return_value=mock_mem):
            result = _handle_memory_command("/clear-memory")
        mock_mem.clear_all.assert_called_once()
        assert result == "All cleared"

    def test_unknown_command_returns_message(self):
        mock_mem = self._mock_memory()
        with patch("app.genie_api.MemoryManager", return_value=mock_mem):
            result = _handle_memory_command("/clear-unknown")
        assert "/clear-unknown" in result

    def test_case_insensitive(self):
        mock_mem = self._mock_memory()
        with patch("app.genie_api.MemoryManager", return_value=mock_mem):
            _handle_memory_command("/CLEAR-EPISODIC")
        mock_mem.clear_episodic.assert_called_once()

    def test_strips_whitespace(self):
        mock_mem = self._mock_memory()
        with patch("app.genie_api.MemoryManager", return_value=mock_mem):
            _handle_memory_command("  /clear-semantic  ")
        mock_mem.clear_semantic.assert_called_once()


# ---------------------------------------------------------------------------
# Chat history extraction helper
# ---------------------------------------------------------------------------

class TestExtractChatHistory:
    """Verify _extract_chat_history correctly filters and paginates messages."""

    def _run(self, chat_data, max_messages=6):
        from app.genie_api import _extract_chat_history
        with patch("app.genie_api.chat_storage.get_chat", return_value=chat_data), \
             patch("app.genie_api.get_memory_config", return_value={"currentChatMaxMessages": max_messages}):
            return _extract_chat_history("chat-1")

    def test_no_chat_returns_empty(self):
        from app.genie_api import _extract_chat_history
        with patch("app.genie_api.chat_storage.get_chat", return_value=None):
            assert _extract_chat_history("chat-1") == []

    def test_no_chat_id_returns_empty(self):
        from app.genie_api import _extract_chat_history
        assert _extract_chat_history(None) == []

    def test_basic_pair_extracted(self):
        chat = {
            "messages": [
                {"role": "user", "content": "Q1"},
                {"role": "assistant", "content": "A1", "status": "done"},
            ]
        }
        result = self._run(chat)
        assert len(result) == 1
        assert result[0]["user"] == "Q1"
        assert result[0]["assistant"] == "A1"

    def test_loading_status_excluded(self):
        chat = {
            "messages": [
                {"role": "user", "content": "Q1"},
                {"role": "assistant", "content": "", "status": "loading"},
            ]
        }
        result = self._run(chat)
        assert result == []

    def test_interrupted_status_excluded(self):
        chat = {
            "messages": [
                {"role": "user", "content": "Q1"},
                {"role": "assistant", "content": "partial", "status": "interrupted"},
            ]
        }
        result = self._run(chat)
        assert result == []

    @pytest.mark.parametrize("steps, shown", [
        ([{"name": "Copying", "about": "a.txt"}, {"name": "Running Python code", "about": ""}],
         "Copying a.txt; Running Python code"),
        ([], "none")])
    def test_stopped_request_is_kept_with_its_steps(self, steps, shown):
        result = self._run({"messages": [
            {"role": "user", "content": "Q1"},
            {"role": "assistant", "content": "", "status": "stopped", "steps": steps},
        ]})
        assert result[0]["user"] == "Q1" and "stopped" in result[0]["assistant"] and shown in result[0]["assistant"]

    def test_respects_max_pairs(self):
        messages = []
        for i in range(10):
            messages.append({"role": "user", "content": f"Q{i}"})
            messages.append({"role": "assistant", "content": f"A{i}", "status": "done"})
        chat = {"messages": messages}
        result = self._run(chat, max_messages=4)  # max_pairs = 2
        assert len(result) == 2
        # Should return the LAST 2 pairs
        assert result[-1]["user"] == "Q9"

    def test_empty_assistant_content_excluded(self):
        chat = {
            "messages": [
                {"role": "user", "content": "Q"},
                {"role": "assistant", "content": "   ", "status": "done"},
            ]
        }
        result = self._run(chat)
        assert result == []
