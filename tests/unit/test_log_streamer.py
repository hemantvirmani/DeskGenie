"""Unit tests for utils/log_streamer.py — no I/O, no SSE."""

import time
import pytest
from unittest.mock import MagicMock, patch
from utils.log_streamer import (
    LogEntry,
    LogLevel,
    LogStreamer,
    ConsoleLogger,
    create_logger,
    log_tool_call,
    set_global_logger,
    get_global_logger,
)


@pytest.fixture(autouse=True)
def clean_streamer_registry():
    """Clear the global streamer registry and global logger before each test."""
    import utils.log_streamer as ls
    LogStreamer._streamers.clear()
    ls._global_logger = None
    yield
    LogStreamer._streamers.clear()
    ls._global_logger = None


# ---------------------------------------------------------------------------
# LogEntry
# ---------------------------------------------------------------------------

class TestLogEntry:
    def test_to_dict_contains_all_keys(self):
        entry = LogEntry(timestamp=1.0, level=LogLevel.INFO, message="hello")
        d = entry.to_dict()
        assert set(d.keys()) == {"timestamp", "level", "message", "metadata"}

    def test_to_dict_level_is_string_value(self):
        entry = LogEntry(timestamp=1.0, level=LogLevel.ERROR, message="oops")
        assert entry.to_dict()["level"] == "error"

    def test_to_dict_metadata_preserved(self):
        entry = LogEntry(timestamp=1.0, level=LogLevel.TOOL, message="t", metadata={"k": "v"})
        assert entry.to_dict()["metadata"] == {"k": "v"}

    def test_to_dict_empty_metadata_by_default(self):
        entry = LogEntry(timestamp=1.0, level=LogLevel.INFO, message="x")
        assert entry.to_dict()["metadata"] == {}


# ---------------------------------------------------------------------------
# LogStreamer — registration
# ---------------------------------------------------------------------------

class TestLogStreamerRegistry:
    def test_init_registers_in_streamers(self):
        s = LogStreamer("task-reg")
        assert LogStreamer.get("task-reg") is s

    def test_get_returns_none_for_unknown(self):
        assert LogStreamer.get("no-such-task") is None

    def test_create_or_get_returns_existing(self):
        s1 = LogStreamer("task-cog")
        s2 = LogStreamer.create_or_get("task-cog")
        assert s1 is s2

    def test_create_or_get_creates_when_missing(self):
        s = LogStreamer.create_or_get("task-new")
        assert s is not None
        assert LogStreamer.get("task-new") is s

    def test_close_removes_from_registry(self):
        s = LogStreamer("task-close")
        s.close()
        assert LogStreamer.get("task-close") is None

    def test_close_sets_closed_flag(self):
        s = LogStreamer("task-flag")
        s.close()
        assert s._closed is True


# ---------------------------------------------------------------------------
# LogStreamer — log() and get_logs()
# ---------------------------------------------------------------------------

class TestLogStreamerLogs:
    def test_log_appends_entry(self):
        s = LogStreamer("task-l1", console_output=False)
        s.log("hello")
        logs = s.get_logs()
        assert len(logs) == 1
        assert logs[0]["message"] == "hello"

    def test_log_default_level_is_info(self):
        s = LogStreamer("task-l2", console_output=False)
        s.log("hi")
        assert s.get_logs()[0]["level"] == "info"

    def test_log_with_explicit_level(self):
        s = LogStreamer("task-l3", console_output=False)
        s.log("boom", LogLevel.ERROR)
        assert s.get_logs()[0]["level"] == "error"

    def test_log_metadata_as_kwargs(self):
        s = LogStreamer("task-l4", console_output=False)
        s.log("msg", LogLevel.INFO, key="val")
        assert s.get_logs()[0]["metadata"] == {"key": "val"}

    def test_log_after_close_is_ignored(self):
        s = LogStreamer("task-l5", console_output=False)
        s.close()
        s.log("should not appear")
        # streamer is unregistered; access _logs directly
        assert len(s._logs) == 0

    def test_get_logs_since_filters_old(self):
        s = LogStreamer("task-l6", console_output=False)
        timestamps = iter([1000.0, 2000.0])
        with patch("utils.log_streamer.time.time", side_effect=timestamps):
            s.log("old")
            s.log("new")
        logs = s.get_logs(since=1500.0)
        assert len(logs) == 1
        assert logs[0]["message"] == "new"

    def test_get_logs_since_zero_returns_all(self):
        s = LogStreamer("task-l7", console_output=False)
        s.log("a")
        s.log("b")
        assert len(s.get_logs(since=0)) == 2

    def test_max_logs_respected(self):
        s = LogStreamer("task-l8", max_logs=3, console_output=False)
        for i in range(5):
            s.log(f"msg{i}")
        assert len(s.get_logs()) == 3

    @pytest.mark.asyncio
    async def test_subscriber_receives_log_entry(self):
        s = LogStreamer("task-sub", console_output=False)
        queue = await s.subscribe()
        s.log("hello subscriber")
        entry = queue.get_nowait()
        assert entry.message == "hello subscriber"

    @pytest.mark.asyncio
    async def test_unsubscribe_removes_queue(self):
        s = LogStreamer("task-unsub", console_output=False)
        queue = await s.subscribe()
        s.unsubscribe(queue)
        s.log("not delivered")
        assert queue.empty()

    @pytest.mark.asyncio
    async def test_close_notifies_subscribers_with_none(self):
        s = LogStreamer("task-close-sub", console_output=False)
        queue = await s.subscribe()
        s.close()
        assert queue.get_nowait() is None

    def test_console_output_prints_level_prefix(self, capsys):
        s = LogStreamer("task-console", console_output=True)
        s.warning("careful")
        assert "[WARNING] careful" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# LogStreamer — shortcut methods
# ---------------------------------------------------------------------------

class TestLogStreamerShortcuts:
    def setup_method(self):
        self.s = LogStreamer("task-sc", console_output=False)

    def _last_level(self):
        return self.s.get_logs()[-1]["level"]

    def _last_msg(self):
        return self.s.get_logs()[-1]["message"]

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
    def test_get_logs_returns_empty_list(self):
        c = ConsoleLogger("cli")
        assert c.get_logs() == []

    def test_get_logs_since_returns_empty(self):
        c = ConsoleLogger("cli")
        assert c.get_logs(since=9999) == []

    def test_close_is_noop(self):
        c = ConsoleLogger("cli")
        c.close()  # should not raise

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
# create_logger factory
# ---------------------------------------------------------------------------

class TestCreateLogger:
    def test_streaming_true_returns_log_streamer(self):
        logger = create_logger("task-fac1", streaming=True)
        assert isinstance(logger, LogStreamer)

    def test_streaming_false_returns_console_logger(self):
        logger = create_logger("task-fac2", streaming=False)
        assert isinstance(logger, ConsoleLogger)

    def test_streaming_default_no_console_output(self):
        logger = create_logger("task-fac3")
        assert isinstance(logger, LogStreamer)
        assert logger.console_output is False

    def test_console_output_override(self):
        logger = create_logger("task-fac4", streaming=True, console_output=True)
        assert logger.console_output is True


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
        s = LogStreamer("global-streamer", console_output=False)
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

        logger.tool_call.assert_called_once_with("Demo Tool", "alpha=a, beta=bee")

    def test_logs_selected_positional_detail(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool", detail_param=1)
        def demo(alpha, beta):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo("a", "b")

        logger.tool_call.assert_called_once_with("Demo Tool", "beta=b")

    def test_logs_selected_keyword_detail(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool", detail_param=1)
        def demo(alpha, beta):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo("a", beta="b")

        logger.tool_call.assert_called_once_with("Demo Tool", "beta=b")

    def test_missing_selected_detail_logs_empty_detail(self):
        logger = MagicMock()

        @log_tool_call("Demo Tool", detail_param=3)
        def demo(alpha):
            return "ok"

        with patch("utils.log_streamer.get_global_logger", return_value=logger):
            demo("a")

        logger.tool_call.assert_called_once_with("Demo Tool", "")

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

        logger.tool_call.assert_called_once_with("Demo Tool", "")
