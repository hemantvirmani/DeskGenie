"""Unit tests for deskgenie.py helpers — no LLM, no server started."""

import sys
import pytest
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# Helpers — import the private functions directly without triggering the
# __main__ block or any server/agent startup.
# ---------------------------------------------------------------------------

def _import_run_benchmark():
    """Import _run_benchmark lazily to avoid module-level side effects."""
    import importlib
    import deskgenie
    importlib.reload(deskgenie)
    return deskgenie._run_benchmark


class TestRunBenchmarkArgParsing:
    """Test the gaia argument parsing logic inside _run_benchmark."""

    # _run_benchmark imports run_gaia_questions locally, so patch at the source module.

    def test_all_calls_run_without_filter(self):
        mock_run = MagicMock()
        with patch("runners.question_runner.run_gaia_questions", mock_run):
            from deskgenie import _run_benchmark
            _run_benchmark("all")
        mock_run.assert_called_once()
        _, kwargs = mock_run.call_args
        assert kwargs.get("filter") is None

    def test_single_index_parsed(self):
        mock_run = MagicMock()
        with patch("runners.question_runner.run_gaia_questions", mock_run):
            from deskgenie import _run_benchmark
            _run_benchmark("1")
        mock_run.assert_called_once()
        _, kwargs = mock_run.call_args
        # 1-based index "1" → 0-based tuple (0,)
        assert kwargs["filter"] == (0,)

    def test_multiple_indices_parsed(self):
        mock_run = MagicMock()
        with patch("runners.question_runner.run_gaia_questions", mock_run):
            from deskgenie import _run_benchmark
            _run_benchmark("1,3,5")
        _, kwargs = mock_run.call_args
        assert kwargs["filter"] == (0, 2, 4)

    def test_invalid_index_prints_error_and_returns(self, capsys):
        mock_run = MagicMock()
        with patch("runners.question_runner.run_gaia_questions", mock_run):
            from deskgenie import _run_benchmark
            _run_benchmark("abc")
        mock_run.assert_not_called()

    def test_spaces_in_indices_tolerated(self):
        mock_run = MagicMock()
        with patch("runners.question_runner.run_gaia_questions", mock_run):
            from deskgenie import _run_benchmark
            _run_benchmark("2, 4")
        _, kwargs = mock_run.call_args
        assert kwargs["filter"] == (1, 3)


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

    def test_gaia_flag_sets_is_cli(self):
        with patch.object(sys, "argv", ["deskgenie.py", "--gaia"]):
            import importlib, deskgenie
            importlib.reload(deskgenie)
            assert deskgenie._is_cli is True
