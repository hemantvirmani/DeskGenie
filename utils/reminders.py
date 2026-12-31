"""One-time reminders, kept in a file so that they survive a restart."""

import asyncio
import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from app import config
from resources.log_strings import SchedulerMessages as SM
from resources.ui_strings import ReminderStrings as S
from utils.chat_storage import save_scheduled_run
from utils.data_dir import get_data_dir
from utils.notifications import notify

Reminder = Dict[str, str]  # {"id", "time" (ISO, local), "text"}

_lock = threading.Lock()


def _path() -> Path:
    """Return the path of the reminders file."""
    return get_data_dir() / "reminders.json"


def _save(reminders: List[Reminder]) -> None:
    """Write the file in one step, so that a crash cannot leave half of it."""
    temporary = _path().with_suffix(".tmp")
    temporary.write_text(json.dumps(reminders, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, _path())


def list_reminders() -> List[Reminder]:
    """List the reminders that have not been shown yet.

    Returns:
        Reminders, soonest first.
    """
    if not _path().exists():
        return []
    return sorted(json.loads(_path().read_text(encoding="utf-8")), key=lambda r: r["time"])


def add_reminder(text: str, time: datetime) -> Reminder:
    """Save a reminder.

    Args:
        text: What to remind the user of.
        time: When, in local time.

    Returns:
        The saved reminder.
    """
    reminder = {"id": uuid.uuid4().hex[:6], "time": time.isoformat(timespec="seconds"), "text": text}
    with _lock:
        _save([*list_reminders(), reminder])
    return reminder


def cancel_reminder(reminder_id: str) -> bool:
    """Remove a reminder.

    Args:
        reminder_id: ID of the reminder.

    Returns:
        False if there is no such reminder.
    """
    with _lock:
        reminders = list_reminders()
        kept = [r for r in reminders if r["id"] != reminder_id]
        if len(kept) == len(reminders):
            return False
        _save(kept)
        return True


def show_due_reminders() -> None:
    """Show each reminder whose time has come, as a notification and as an unread chat."""
    now = datetime.now().isoformat()
    with _lock:
        reminders = list_reminders()
        due = [r for r in reminders if r["time"] <= now]
        if not due:
            return
        for reminder in due:
            time = format_time(datetime.fromisoformat(reminder["time"]))
            save_scheduled_run(S.CHAT_NAME, [{"user": S.CHAT_REQUEST.format(time=time, text=reminder["text"]),
                                              "assistant": S.CHAT_ANSWER.format(text=reminder["text"])}], limit=None)
        _save([r for r in reminders if r not in due])
    for reminder in due:
        notify(S.NOTIFICATION_TITLE, reminder["text"])


async def watch_reminders() -> None:
    """Show reminders when they are due, for as long as the app runs.

    Checking the file, instead of a timer for each reminder, also covers those that came due while the
    computer slept or the app was closed, and those set from the command line.
    """
    while True:
        try:
            check = asyncio.get_running_loop().run_in_executor(None, show_due_reminders)
        except RuntimeError:  # Python starts no more threads, because the app is closing
            return
        try:
            await check
        except Exception as e:  # one bad check must not stop later reminders
            print(SM.REMINDERS_FAILED.format(error=e))
        await asyncio.sleep(config.REMINDER_CHECK_SECONDS)


def format_time(time: datetime) -> str:
    """Return a time as the user reads it, such as 'Tue, Dec 29 at 5:00 PM'.

    Args:
        time: Local time.

    Returns:
        The time as text.
    """
    return f"{time:%a, %b} {time.day} at {time.hour % 12 or 12}:{time:%M %p}"
