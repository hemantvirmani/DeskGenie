"""Lets the user stop a request that is still running.

Python cannot end a thread from outside, so the work checks in between its steps whether it should go on.
"""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable, Iterator, List, Optional


class RequestStopped(Exception):
    """The user stopped this request."""


class StopSwitch:
    """Tells the work of one request to stop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._actions: List[Callable[[], None]] = []
        self.is_stopped = False

    def stop(self) -> None:
        """Stop the request. Its next step will not start."""
        with self._lock:
            self.is_stopped = True
            actions, self._actions = self._actions, []
        for action in actions:
            action()

    def add_action(self, action: Callable[[], None]) -> None:
        """Do something when the user stops the request, or now if that has happened already.

        Args:
            action: Function to call, at most once.
        """
        with self._lock:
            if not self.is_stopped:
                self._actions.append(action)
                return
        action()

    def remove_action(self, action: Callable[[], None]) -> None:
        """Forget an action that is no longer needed.

        Args:
            action: The function that was added.
        """
        with self._lock:
            if action in self._actions:
                self._actions.remove(action)


# LangGraph copies the context into the threads that run tools, so each request keeps its own switch
_switch: ContextVar[Optional[StopSwitch]] = ContextVar("stop_switch", default=None)


def set_stop_switch(switch: Optional[StopSwitch]) -> None:
    """Set the switch that stops work in the current context.

    Args:
        switch: The switch, or None if nobody can stop the work.
    """
    _switch.set(switch)


def check_stopped() -> None:
    """Do nothing, unless the user stopped this request.

    Raises:
        RequestStopped: If the user did.
    """
    switch = _switch.get()
    if switch and switch.is_stopped:
        raise RequestStopped


@contextmanager
def on_stop(action: Callable[[], None]) -> Iterator[None]:
    """Do something if the user stops this request while the ``with`` block runs.

    Args:
        action: For example, a function that ends a program.
    """
    switch = _switch.get()
    if not switch:
        yield
        return
    switch.add_action(action)
    try:
        yield
    finally:
        switch.remove_action(action)
