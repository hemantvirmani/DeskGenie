"""Unit tests for deskgenie.py helpers — no LLM, no server started."""

import sys
import pytest
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# Module-level flag detection
# ---------------------------------------------------------------------------

class TestModuleLevelFlags:
    """Verify _is_cli / _is_server detection based on sys.argv."""

    def test_is_cli_set_for_query_flag(self):
        with patch.object(sys, "argv", ["deskgenie.py", "--query", "hello"]):
            import importlib, deskgenie
            importlib.reload(deskgenie)
            assert deskgenie._is_cli is True
            assert deskgenie._is_server is False

    def test_is_server_set_for_server_flag(self):
        with patch.object(sys, "argv", ["deskgenie.py", "--server"]):
            import importlib, deskgenie
            importlib.reload(deskgenie)
            assert deskgenie._is_server is True
            assert deskgenie._is_cli is False

    def test_no_flags_all_false(self):
        with patch.object(sys, "argv", ["deskgenie.py"]):
            import importlib, deskgenie
            importlib.reload(deskgenie)
            assert deskgenie._is_cli is False
            assert deskgenie._is_server is False
            assert deskgenie._is_smoke_test is False

