"""Unit tests for utils/log_streamer.py — no I/O."""

import pytest
from unittest.mock import MagicMock, patch
from utils.log_streamer import (
    LogLevel,
    LogStreamer,
    ConsoleLogger,
    log_tool_call,
    set_global_logger,
    get_global_logger,
)


@pytest.fixture(autouse=True)
def clean_global_logger():
    """Clear the global logger before each test."""
    import utils.log_streamer as ls
    ls._global_logger = None
    yield
    ls._global_logger = None


# ---------------------------------------------------------------------------
# LogStreamer
# ---------------------------------------------------------------------------

class TestLogStreamer:
    def test_passes_entries_on_without_printing(self, capsys):
        entries = []
        streamer = LogStreamer(entries.append)
        streamer.log("hello", detail="not needed")
        streamer.log("boom", LogLevel.ERROR)
        assert entries == [{"level": "info", "message": "hello"}, {"level": "error", "message": "boom"}]
        assert capsys.readouterr().out == ""


# ---------------------------------------------------------------------------
# LogStreamer — shortcut methods
# ---------------------------------------------------------------------------

class TestLogStreamerShortcuts:
    def setup_method(self):
        self.logs = []
        self.s = LogStreamer(self.logs.append)

    def _last_level(self):
        return self.logs[-1]["level"]

    def _last_msg(self):
        return self.logs[-1]["message"]

    def test_info(self):
        self.s.info("x")
        assert self._last_level() == "info"

    def test_error(self):
        self.s.error("x")
        assert self._last_level() == "error"

    def test_warning(self):
        self.s.warning("x")
        assert self._last_level() == "warning"

    def test_success(self):
        self.s.success("x")
        assert self._last_level() == "success"

    def test_tool(self):
        self.s.tool("x")
        assert self._last_level() == "tool"

    def test_step(self):
        self.s.step("x")
        assert self._last_level() == "step"

    def test_result(self):
        self.s.result("x")
        assert self._last_level() == "result"

    def test_question(self):
        self.s.question("x")
        assert self._last_level() == "question"

    def test_tool_call_with_detail(self):
        self.s.tool_call("Web Search", "cats")
        assert self._last_msg() == "* Web Search: cats"
        assert self._last_level() == "tool"

    def test_tool_call_without_detail(self):
        self.s.tool_call("Calculator")
        assert self._last_msg() == "* Calculator"

    def test_tool_call_empty_detail(self):
        self.s.tool_call("Calc", "")
        assert self._last_msg() == "* Calc"


# ---------------------------------------------------------------------------
# ConsoleLogger
# ---------------------------------------------------------------------------

class TestConsoleLogger:
    def test_log_prints(self, capsys):
        c = ConsoleLogger("cli")
        c.log("hello world", LogLevel.INFO)
        out = capsys.readouterr().out
        assert "hello world" in out

    def test_info_prints(self, capsys):
        c = ConsoleLogger("cli")
        c.info("info msg")
        assert "info msg" in capsys.readouterr().out

    def test_error_prints(self, capsys):
        c = ConsoleLogger("cli")
        c.error("err msg")
        assert "err msg" in capsys.readouterr().out

    def test_tool_call_with_detail_prints(self, capsys):
        c = ConsoleLogger("cli")
        c.tool_call("Web Search", "python")
        assert "* Web Search: python" in capsys.readouterr().out

    def test_tool_call_without_detail_prints(self, capsys):
        c = ConsoleLogger("cli")
        c.tool_call("Calc")
        assert "* Calc" in capsys.readouterr().out

    def test_question_warning_success_step_result_print(self, capsys):
        c = ConsoleLogger("cli")
        c.question("q")
        c.warning("w")
        c.success("s")
        c.step("step")
        c.result("done")
        out = capsys.readouterr().out
        for expected in ("[QUESTION] q", "[WARNING] w", "[SUCCESS] s", "[STEP] step", "[RESULT] done"):
            assert expected in out


# ---------------------------------------------------------------------------
# set_global_logger / get_global_logger
# ---------------------------------------------------------------------------

class TestGlobalLogger:
    def test_get_global_logger_creates_console_when_unset(self):
        logger = get_global_logger()
        assert isinstance(logger, ConsoleLogger)

    def test_set_and_get_global_logger(self):
        c = ConsoleLogger("global-test")
        set_global_logger(c)
        assert get_global_logger() is c

    def test_set_global_logger_accepts_streamer(self):
        s = LogStreamer(MagicMock())
        set_global_logger(s)
        assert get_global_logger() is s


# ---------------------------------------------------------------------------
# log_tool_call decorator
# ---------------------------------------------------------------------------

class TestLogToolCallDecorator:
    def test_logs_all_bound_parameters_by_default(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool")
        def demo(alpha, beta="b"):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            assert demo("a", beta="bee") == "ok"

        logger.tool_call.assert_called_once_with("Demo Tool", "alpha=a, beta=bee", "a")

    def test_logs_selected_positional_detail(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool", detail_param=1)
        def demo(alpha, beta):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo("a", "b")

        logger.tool_call.assert_called_once_with("Demo Tool", "beta=b", "b")

    def test_logs_selected_keyword_detail(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool", detail_param=1)
        def demo(alpha, beta):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo("a", beta="b")

        logger.tool_call.assert_called_once_with("Demo Tool", "beta=b", "b")

    def test_missing_selected_detail_logs_empty_detail(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool", detail_param=3)
        def demo(alpha):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo("a")

        logger.tool_call.assert_called_once_with("Demo Tool", "", "")

    def test_long_values_are_truncated(self):
        logger = MagicMock()
        long_value = "x" * 130

        @log_tool_call("Demo Tool")
        def demo(payload):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo(long_value)

        detail = logger.tool_call.call_args.args[1]
        assert detail.startswith("payload=")
        assert detail.endswith("...")
        assert len(detail) < len("payload=" + long_value)

    def test_decorated_exception_still_propagates(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool")
        def demo():
            raise RuntimeError("boom")

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            with pytest.raises(RuntimeError):
                demo()

        logger.tool_call.assert_called_once_with("Demo Tool", "", "")

    @pytest.mark.parametrize("value, about", [
        ("cats", "cats"), (["a.pdf", "b.pdf"], "a.pdf, b.pdf"), ("import os\nprint(1)", ""), (5, "")])
    def test_step_for_the_user(self, value, about):
        entries = []

        @log_tool_call("Demo")
        def demo(alpha, beta=""):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=LogStreamer(entries.append)):
            demo(alpha=value)
        assert entries[0]["step"] == {"name": "Demo", "about": about}
