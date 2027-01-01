"""Unit tests for utils/stopping.py."""

import time
from contextvars import copy_context
from unittest.mock import MagicMock

import pytest

from utils.log_streamer import log_tool_call
from utils.python_runner import run_python
from utils.stopping import RequestStopped, StopSwitch, check_stopped, on_stop, set_stop_switch


def _with_switch(work):
    """Run work that a switch can stop, without a trace in later tests."""
    switch = StopSwitch()

    def run():
        set_stop_switch(switch)
        return work(switch)

    return copy_context().run(run)


def test_work_without_a_switch_goes_on():
    check_stopped()
    with on_stop(MagicMock()):
        pass


def test_no_tool_starts_after_stop():
    body = MagicMock(__name__="tool")

    @log_tool_call("Tool")
    def tool(x):
        return body(x)

    def work(switch):
        tool("before")
        switch.stop()
        with pytest.raises(RequestStopped):
            tool("after")

    _with_switch(work)
    body.assert_called_once_with("before")


def test_actions_run_once_and_only_while_needed():
    during, after, late = MagicMock(), MagicMock(), MagicMock()

    def work(switch):
        with on_stop(after):
            pass
        with on_stop(during):
            switch.stop()
            switch.stop()
        with on_stop(late):
            late.assert_called_once()

    _with_switch(work)
    during.assert_called_once()
    after.assert_not_called()


def test_ends_running_python_code():
    def work(switch):
        import threading
        threading.Timer(1, switch.stop).start()
        return run_python("import time; time.sleep(20)", 25)

    start = time.monotonic()
    _with_switch(work)
    assert time.monotonic() - start < 10
