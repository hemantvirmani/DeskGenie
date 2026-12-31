"""Runs the agent's Python code and asks before it changes files that it did not create.

This module runs in the separate process that ``utils/python_runner.py`` starts, so it uses only the
standard library. Python reports each file action to an audit hook just before doing it, so it does not
matter how the code or a library gets there. It guards against mistakes, not against code that sets out
to get around it, and it cannot see files that a library writes from C, as PyMuPDF does.
"""

import json
import os
import sys
import threading
import traceback
from typing import Any, Callable, Dict, Set, Tuple

_RUN_EVENTS = {"subprocess.Popen", "os.system", "os.startfile", "os.exec", "os.spawn", "os.posix_spawn"}
_WINDOWS_VERSION_COMMAND = '/c "ver"'  # Python itself runs this, for example when pandas is imported on Python 3.11
_WRITING = os.O_WRONLY | os.O_RDWR


def _full_path(path: Any) -> str:
    """Return the absolute path in one spelling, so that paths can be compared."""
    return os.path.normcase(os.path.abspath(os.fsdecode(path)))


class _Guard:
    """Audit hook that asks before a file is replaced, a file is deleted or a program is started."""

    def __init__(self, ask: Callable[[str, str], None]) -> None:
        self._ask = ask  # raises PermissionError when the action is refused
        self._created: Set[str] = set()
        self._moved: Set[str] = set()  # the user's files, under the name that this run gave them

    def _is_ours(self, path: str) -> bool:
        """True if this run created the file, or a folder that it is in, and did not move it there."""
        while path not in self._moved:
            if path in self._created:
                return True
            parent = os.path.dirname(path)
            if parent == path:
                break
            path = parent
        return False

    def _saving(self, target: Any) -> None:
        """Ask before writing to an existing file. Remember a new one as ours."""
        path = _full_path(target)
        if self._is_ours(path):
            return
        if os.path.isfile(path):
            self._ask("replace", os.path.abspath(os.fsdecode(target)))
        elif not os.path.exists(path):
            self._created.add(path)

    def _moving(self, source: Any, target: Any) -> None:
        """Ask before a move replaces a file. The user's file stays theirs under its new name."""
        old, new = _full_path(source), _full_path(target)
        ours = self._is_ours(old)
        self._saving(target)
        if not ours:
            self._moved.add(new)
        # A folder of ours may hold files of theirs
        self._moved |= {new + path[len(old):] for path in self._moved if path.startswith(old + os.sep)}

    def __call__(self, event: str, args: Tuple[Any, ...]) -> None:
        """Check one action. Python calls this for every audited event."""
        if event == "open":
            path, _, flags = args
            # Adding to the end of a file loses nothing
            if isinstance(path, (str, bytes)) and flags & _WRITING and not flags & os.O_APPEND:
                self._saving(path)
        elif event in ("os.remove", "os.rmdir"):
            if not self._is_ours(_full_path(args[0])):
                self._ask("delete", os.path.abspath(os.fsdecode(args[0])))
        elif event in ("os.rename", "os.link", "os.symlink"):
            self._moving(args[0], args[1])
        elif event == "_winapi.CopyFile2":
            self._saving(args[1])
        elif event == "os.truncate":
            if not isinstance(args[0], int):
                self._saving(args[0])
        elif event == "os.mkdir":
            path = _full_path(args[0])
            if not os.path.exists(path):
                self._created.add(path)
        elif event in _RUN_EVENTS:
            command = args[1] if event in ("subprocess.Popen", "os.spawn") else args[0]
            command = command if isinstance(command, str) else " ".join(map(str, command))
            if command != f"{os.environ.get('COMSPEC')} {_WINDOWS_VERSION_COMMAND}":
                self._ask("run", command)


def main() -> None:
    """Read the code from standard input and run it like ``python -c``."""
    answers = open(0, encoding="utf-8", closefd=False)
    request: Dict[str, str] = json.loads(answers.readline())
    sys.stdin = open(os.devnull, encoding="utf-8")
    sys.argv = ["-c"]
    sys.dont_write_bytecode = True  # Python would replace its own cache files
    one_at_a_time = threading.Lock()

    def ask(action: str, target: str) -> None:
        """Ask DeskGenie, which asks the user. Questions travel on the error output, marked with the token."""
        question = json.dumps({"action": action, "target": target})
        with one_at_a_time:
            if sys.stderr:
                sys.stderr.flush()
            os.write(2, f"\n{request['token']}{question}\n".encode())
            refusal = json.loads(answers.readline())["refusal"]
        if refusal:
            raise PermissionError(refusal)

    sys.addaudithook(_Guard(ask))
    try:
        exec(compile(request["code"], "<string>", "exec"), {"__name__": "__main__"})
    except Exception as e:
        # The first entry is this function
        traceback.print_exception(type(e), e, e.__traceback__ and e.__traceback__.tb_next)
        sys.exit(1)
