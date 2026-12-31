"""Unit tests for utils/confirmation.py and utils/recycle_bin.py."""

import sys
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from app import config
from utils.confirmation import ChatAsker, ask_in_console, ask_user, set_asker


def _ask_in_thread(asker, question="Delete?"):
    """Ask from another thread, as a tool does. Returns the thread and a list that receives the answer."""
    answers = []
    thread = threading.Thread(target=lambda: answers.append(asker(question)), daemon=True)
    thread.start()
    return thread, answers


def _wait_for_question(shown, other_than=None):
    deadline = time.time() + 5
    while time.time() < deadline:
        question = shown[-1] if shown else None
        if question and question["id"] != other_than:
            return question
        time.sleep(0.005)
    raise AssertionError("no question appeared")


class TestChatAsker:
    @pytest.mark.parametrize("approved", [True, False])
    def test_waits_for_the_answer(self, approved):
        shown = []
        asker = ChatAsker(shown.append)
        thread, answers = _ask_in_thread(asker)
        question = _wait_for_question(shown)
        assert question["question"] == "Delete?" and answers == []
        assert asker.answer(question["id"], approved)
        thread.join(5)
        assert answers == [approved] and shown == [question, None]

    def test_no_answer_in_time_means_no(self):
        with patch.object(config, "CONFIRMATION_TIMEOUT", 0.01):
            assert ChatAsker(MagicMock())("Delete?") is False

    def test_a_late_click_cannot_approve_the_next_question(self):
        shown = []
        asker = ChatAsker(shown.append)
        first, _ = _ask_in_thread(asker)
        old = _wait_for_question(shown)
        asker.answer(old["id"], True)
        first.join(5)
        second, answers = _ask_in_thread(asker, "Delete more?")
        new = _wait_for_question(shown, other_than=old["id"])
        assert asker.answer(old["id"], True) is False
        assert answers == []
        asker.answer(new["id"], False)
        second.join(5)
        assert answers == [False]

    def test_closing_answers_no_now_and_later(self):
        shown = []
        asker = ChatAsker(shown.append)
        thread, answers = _ask_in_thread(asker)
        _wait_for_question(shown)
        asker.close()
        thread.join(5)
        assert answers == [False]
        assert asker("Again?") is False


class TestAskUser:
    def test_nobody_to_ask(self):
        set_asker(None)
        assert ask_user("Delete?") is None

    @pytest.mark.parametrize("typed, expected", [("y", True), ("YES ", True), ("n", False), ("", False)])
    def test_console(self, typed, expected):
        with patch("builtins.input", return_value=typed):
            assert ask_in_console("Delete?") is expected

    def test_console_without_input(self):
        with patch("builtins.input", side_effect=EOFError):
            assert ask_in_console("Delete?") is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
class TestRecycleOnWindows:
    """The Windows delete is faked, so that tests put nothing in the real Recycle Bin."""

    def _recycle(self, flags, recycled_item="item"):
        import pythoncom
        from win32com.server.exception import COMException
        from utils.recycle_bin import recycle
        sinks = []

        def perform():
            try:
                sinks[0].PreDeleteItem(flags, None)
            except COMException as e:
                raise pythoncom.com_error(e.scode, "Unspecified error", None, None)
            sinks[0].PostDeleteItem(flags, None, 0, recycled_item)
        operation = MagicMock()
        operation.PerformOperations.side_effect = perform
        operation.GetAnyOperationsAborted.return_value = False
        with patch("pythoncom.CoCreateInstance", return_value=operation), \
             patch("pythoncom.WrapObject", side_effect=lambda sink, *a: sinks.append(sink)), \
             patch("win32com.shell.shell.SHCreateItemFromParsingName", create=True):
            recycle("C:\\a.txt")

    def test_recycled(self):
        self._recycle(0x282)

    def test_stopped_where_there_is_no_recycle_bin(self):
        with pytest.raises(OSError, match="no Recycle Bin"):
            self._recycle(0x202)

    def test_permanent_delete_is_reported(self):
        with pytest.raises(OSError, match="permanently"):
            self._recycle(0x282, recycled_item=None)
