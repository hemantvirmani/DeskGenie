"""Ask the user a yes/no question from inside a tool, and wait for the answer.

The chat and the command line each set how to ask. Scheduled tasks and the benchmark set nothing,
since nobody is there to answer.
"""

import os
import threading
import uuid
from contextvars import ContextVar
from typing import Callable, Dict, List, Optional

from app import config
from resources.error_strings import DesktopToolErrors as DTE
from resources.ui_strings import DesktopToolStrings as DTS

Asker = Callable[[str], bool]

_MAX_LISTED = 20  # Longest list of files shown to the user or returned to the model

# LangGraph copies the context into the threads that run tools, so each chat keeps its own asker
_asker: ContextVar[Optional[Asker]] = ContextVar("confirmation_asker", default=None)


def set_asker(asker: Optional[Asker]) -> None:
    """Set how to ask the user, for tools run from the current context.

    Args:
        asker: Function that takes a question and returns True for yes, or None if nobody can answer.
    """
    _asker.set(asker)


def ask_user(question: str) -> Optional[bool]:
    """Ask the user a yes/no question and wait for the answer.

    Args:
        question: The question to show.

    Returns:
        True for yes, False for no or no answer in time, None if nobody is there to ask.
    """
    asker = _asker.get()
    return asker(question) if asker else None


def list_items(items: List[str]) -> str:
    """List files one per line, cutting a long list short.

    Args:
        items: Paths to list.

    Returns:
        The list as text.
    """
    extra = len(items) - _MAX_LISTED
    return "\n".join(items[:_MAX_LISTED] + ([DTS.MORE_ITEMS.format(count=extra)] if extra > 0 else []))


def refuse_replacing(paths: List[str]) -> str:
    """Ask the user before a tool replaces files. Asks nothing if none of them exist yet.

    Args:
        paths: Every file the tool is about to save.

    Returns:
        Empty if the tool may save, otherwise the message to return instead of saving.
    """
    existing = [os.path.abspath(path) for path in paths if os.path.isfile(path)]
    if not existing:
        return ""
    question = DTS.CONFIRM_REPLACE_ONE if len(existing) == 1 else DTS.CONFIRM_REPLACE.format(count=len(existing))
    approved = ask_user(f"{question}\n{list_items(existing)}")
    if approved:
        return ""
    return (DTE.REPLACE_NOBODY_TO_ASK if approved is None else DTE.REPLACE_DECLINED).format(items=list_items(existing))


def ask_in_console(question: str) -> bool:
    """Ask on the command line.

    Args:
        question: The question to show.

    Returns:
        True only if the user types y or yes.
    """
    try:
        return input(f"\n{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


class ChatAsker:
    """Asks in the chat window, which sends the answer to ``answer``."""

    def __init__(self, show: Callable[[Optional[Dict[str, str]]], None]) -> None:
        """Create an asker.

        Args:
            show: Shows a question with its ``id`` and ``question``, or removes it when it gets None.
        """
        self._show = show
        self._pending_id: Optional[str] = None
        self._one_at_a_time = threading.Lock()  # tools can run in parallel
        self._answered = threading.Event()
        self._approved = False
        self._closed = False

    def __call__(self, question: str) -> bool:
        """Show a question and wait. No answer in time counts as no."""
        with self._one_at_a_time:
            self._approved = False
            self._answered.clear()
            self._pending_id = str(uuid.uuid4())
            self._show({"id": self._pending_id, "question": question})
            if not self._closed:
                self._answered.wait(config.CONFIRMATION_TIMEOUT)
            self._pending_id = None
            self._show(None)
            return self._approved

    def answer(self, question_id: str, approved: bool) -> bool:
        """Answer the question on screen.

        Args:
            question_id: ID of the question the user saw.
            approved: True for yes.

        Returns:
            False if that question is no longer open.
        """
        if question_id != self._pending_id:
            return False
        self._approved = approved
        self._answered.set()
        return True

    def close(self) -> None:
        """Answer no to this and any later question, so that the app can quit."""
        self._closed = True
        self._answered.set()
