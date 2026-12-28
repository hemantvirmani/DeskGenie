"""Unit tests for deskgenie.py helpers — no LLM, no server started."""

import subprocess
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


class TestServerMode:
    def test_only_this_computer_can_connect(self):
        import deskgenie
        with patch("uvicorn.run") as run:
            deskgenie._run_server()
        assert run.call_args.kwargs["host"] == "127.0.0.1"


class TestPythonInExe:
    """The exe acts as python when called with -c."""

    def _run(self, code):
        start = f"import sys; sys.frozen = True; sys._MEIPASS = '.'; sys.argv = ['x.exe', '-c', {code!r}]; import deskgenie"
        return subprocess.run([sys.executable, "-c", start], capture_output=True, encoding="utf-8", timeout=60)

    def test_prints_output(self):
        result = self._run("def f(): return g()\ndef g(): return 42\nprint(f(), __name__)")
        assert (result.returncode, result.stdout.strip()) == (0, "42 __main__")

    def test_error_goes_to_stderr(self):
        result = self._run("1/0")
        assert result.returncode == 1
        assert "ZeroDivisionError" in result.stderr

    def test_output_is_utf8(self):
        assert self._run("print('नमस्ते 🎉')").stdout.strip() == "नमस्ते 🎉"

    def test_exit_code_is_kept(self):
        assert self._run("import sys; sys.exit(3)").returncode == 3
