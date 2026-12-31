"""Stand-in for the parts of the user's computer that benchmark tasks must not touch."""

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, List, Optional
from unittest.mock import patch


class FakeDesktop:
    """What the agent's tools see and change instead of the real clipboard, reminders, schedules, skills and apps."""

    def __init__(self) -> None:
        self.folder = Path()
        self.clipboard = ""
        self.opened: List[str] = []

    @property
    def skills_dir(self) -> Path:
        """Folder with the skills."""
        return self.folder / "skills"

    @contextmanager
    def use(self, folder: Path) -> Iterator[None]:
        """Point the agent's tools here, starting empty.

        Args:
            folder: Empty folder for the reminders and skills.
        """
        self.folder, self.clipboard, self.opened = folder, "", []
        self.skills_dir.mkdir()
        with patch("utils.clipboard.read", lambda: self.clipboard), \
             patch("utils.clipboard.write", self._write_clipboard), \
             patch("utils.reminders.get_data_dir", lambda: self.folder), \
             patch("utils.schedules.get_data_dir", lambda: self.folder), \
             patch("utils.schedules.get_skills_dir", lambda: self.skills_dir), \
             patch("agents.langgraphagent.get_skills_dir", lambda: self.skills_dir), \
             patch("tools.desktop_tools.open_path", self.opened.append), \
             patch("tools.desktop_tools.open_link", self.opened.append):
            yield

    def _write_clipboard(self, text: str) -> None:
        self.clipboard = text


DESKTOP = FakeDesktop()
