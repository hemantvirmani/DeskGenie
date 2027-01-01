"""Runs the agent's Python code in a separate process, and asks the user before it changes their files."""

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import List, Optional, Set, Tuple

import utils.python_guard  # noqa: F401  (the packaged app includes only modules that are imported)
from resources.error_strings import ToolErrors as TE
from resources.ui_strings import DesktopToolStrings as DTS
from utils.confirmation import ask_user
from utils.stopping import on_stop

_PROJECT_ROOT = str(Path(__file__).parent.parent)
# The project folder is on the path only while loading the guard, so the code runs as it would on its own
_START_GUARD = (f"import sys; sys.path.insert(0, {_PROJECT_ROOT!r}); "
                "from utils.python_guard import main; sys.path.pop(0); main()")


class _Approvals:
    """What the user has allowed during one run."""

    def __init__(self) -> None:
        self._folders: Set[str] = set()
        self._refusal = ""

    def refusal(self, action: str, target: str) -> str:
        """Return why the code may not do this, or nothing if it may. Asks the user when needed."""
        if action == "delete":
            return TE.PYTHON_MUST_NOT_DELETE.format(target=target)
        if self._refusal:  # code that carries on after a no must not keep asking
            return self._refusal
        folder, name = os.path.split(target)
        if action == "replace":
            if folder in self._folders:
                return ""
            approved = ask_user(DTS.CONFIRM_PYTHON_REPLACE.format(folder=folder, name=name))
        else:
            approved = ask_user(DTS.CONFIRM_PYTHON_RUN.format(command=target))
        if approved:
            if action == "replace":
                self._folders.add(folder)
            return ""
        self._refusal = (TE.PYTHON_NOBODY_TO_ASK if approved is None else TE.PYTHON_DECLINED).format(target=target)
        return self._refusal


class _Deadline:
    """Kills a process that runs too long. Time spent waiting for the user does not count."""

    def __init__(self, process: subprocess.Popen, seconds: float) -> None:
        self._process = process
        self._left = seconds
        self.passed = False
        self.resume()

    def _kill(self) -> None:
        """Stop the process."""
        self.passed = True
        self._process.kill()

    def resume(self) -> None:
        """Start counting."""
        self._started = time.monotonic()
        self._timer = threading.Timer(max(self._left, 0), self._kill)
        self._timer.daemon = True
        self._timer.start()

    def pause(self) -> None:
        """Stop counting."""
        self._timer.cancel()
        self._left -= time.monotonic() - self._started


def run_python(code: str, timeout: float) -> Tuple[Optional[int], str, str]:
    """Run code like ``python -c``. Asks the user before it replaces files or starts programs.

    Args:
        code: Python source code.
        timeout: Seconds the code may run, not counting time spent waiting for the user.

    Returns:
        The exit code (None if it ran out of time), its output and its error output.
    """
    token = uuid.uuid4().hex
    process = subprocess.Popen(
        [sys.executable, "-c", _START_GUARD],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        # Windows' default encoding cannot print most languages or emoji. The exe sets its own output encoding.
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        encoding="utf-8",
        errors="replace",
    )
    assert process.stdin and process.stdout and process.stderr
    output: List[str] = []
    errors: List[str] = []
    reader = threading.Thread(target=lambda: output.append(process.stdout.read()), daemon=True)
    reader.start()
    deadline = _Deadline(process, timeout)
    approvals = _Approvals()

    def send(message: dict) -> None:
        """Send one line to the process. It may have stopped already."""
        try:
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
        except OSError:
            pass

    with process, on_stop(process.kill):
        send({"token": token, "code": code})
        for line in process.stderr:
            if not line.startswith(token):
                errors.append(line)
                continue
            deadline.pause()
            send({"refusal": approvals.refusal(**json.loads(line[len(token):]))})
            deadline.resume()
        process.wait()
        deadline.pause()
        reader.join()
    return (None if deadline.passed else process.returncode), "".join(output), "".join(errors)
