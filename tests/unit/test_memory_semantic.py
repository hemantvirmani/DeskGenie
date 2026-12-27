"""Unit tests for utils/memory/semantic.py — file read/write in tmp dirs."""

import pytest
from utils.memory.semantic import read_semantic_memory, write_semantic_memory, clear_semantic_memory


class TestReadSemanticMemory:
    def test_missing_returns_empty_string(self, tmp_memory_dir):
        assert read_semantic_memory() == ""

    def test_returns_content(self, tmp_memory_dir):
        (tmp_memory_dir / "semantic_memory.md").write_text(
            "# What I know about you\n- Prefers PDF files\n", encoding="utf-8"
        )
        result = read_semantic_memory()
        assert "Prefers PDF files" in result

    def test_strips_trailing_whitespace(self, tmp_memory_dir):
        (tmp_memory_dir / "semantic_memory.md").write_text("content   \n\n", encoding="utf-8")
        result = read_semantic_memory()
        assert result == "content"


class TestWriteSemanticMemory:
    def test_creates_file(self, tmp_memory_dir):
        write_semantic_memory("# What I know about you\n- fact one")
        assert (tmp_memory_dir / "semantic_memory.md").exists()

    def test_roundtrip(self, tmp_memory_dir):
        content = "# What I know about you\n- Prefers PDF files"
        write_semantic_memory(content)
        assert read_semantic_memory() == content

    def test_strips_and_appends_newline(self, tmp_memory_dir):
        write_semantic_memory("  trimmed content  ")
        raw = (tmp_memory_dir / "semantic_memory.md").read_text(encoding="utf-8")
        assert raw == "trimmed content\n"

    def test_overwrites_previous(self, tmp_memory_dir):
        write_semantic_memory("old content")
        write_semantic_memory("new content")
        assert read_semantic_memory() == "new content"


class TestClearSemanticMemory:
    def test_returns_false_when_missing(self, tmp_memory_dir):
        assert clear_semantic_memory() is False

    def test_deletes_file(self, tmp_memory_dir):
        write_semantic_memory("some facts")
        assert clear_semantic_memory() is True
        assert not (tmp_memory_dir / "semantic_memory.md").exists()

    def test_returns_true_on_success(self, tmp_memory_dir):
        write_semantic_memory("data")
        assert clear_semantic_memory() is True

    def test_read_after_clear_returns_empty(self, tmp_memory_dir):
        write_semantic_memory("data")
        clear_semantic_memory()
        assert read_semantic_memory() == ""


class TestDistillerLLMCall:
    def test_uses_the_agent_roles_primary_llm(self):
        """Config lookup is not mocked: a mismatch with the config schema once disabled distillation."""
        from unittest.mock import MagicMock, patch
        from utils.memory.distiller import _call_llm
        from utils.user_config import DEFAULT_CONFIG
        llm = MagicMock()
        llm.invoke.return_value.content = [{"type": "text", "text": "- fact"}]
        with patch("utils.user_config._load_config", return_value=DEFAULT_CONFIG), \
             patch("agents.llm_factory.build_chat_model", return_value=llm) as build:
            assert _call_llm("prompt") == "- fact"
        assert build.call_args.args[0] == DEFAULT_CONFIG["inference"]["roles"]["agent"]["primary"]

    def test_llm_error_returns_empty(self):
        from unittest.mock import patch
        from utils.memory.distiller import _call_llm
        with patch("agents.llm_factory.build_chat_model", side_effect=ValueError("no key")):
            assert _call_llm("prompt") == ""
