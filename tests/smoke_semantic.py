"""Smoke tests for semantic memory — no LLM, no ChromaDB, no network calls."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class TestSemanticReadWrite(unittest.TestCase):
    def test_read_missing_returns_empty(self):
        from utils.memory.semantic import read_semantic_memory
        with tempfile.TemporaryDirectory() as tmp:
            with patch("utils.memory.semantic.get_memory_dir", return_value=Path(tmp)):
                result = read_semantic_memory()
        self.assertEqual(result, "")

    def test_roundtrip(self):
        from utils.memory.semantic import read_semantic_memory, write_semantic_memory
        content = "# What I know about you\n- Prefers PDF files"
        with tempfile.TemporaryDirectory() as tmp:
            with patch("utils.memory.semantic.get_memory_dir", return_value=Path(tmp)):
                write_semantic_memory(content)
                result = read_semantic_memory()
        self.assertEqual(result, content)


class TestBuildContextReturnType(unittest.TestCase):
    def test_disabled_returns_tuple(self):
        from utils.memory.memory_manager import MemoryManager
        with patch("utils.memory.memory_manager.get_memory_config", return_value={"enabled": False}):
            result = MemoryManager().build_context("hello", "chat123")
        self.assertIsInstance(result, tuple)
        self.assertEqual(result, ("", ""))


class TestDistillationPrompt(unittest.TestCase):
    def test_required_header_present(self):
        from resources.system_prompt import get_distillation_prompt
        prompt = get_distillation_prompt("some episodes", "some existing facts")
        self.assertIn("# What I know about you", prompt)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2)
    sys.exit(0 if result.result.wasSuccessful() else 1)
