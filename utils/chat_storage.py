"""Chat storage module for persisting chat groups to disk.

Stores each chat group as a separate JSON file in the chats directory.
"""

import contextlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from resources.ui_strings import APIStrings as S
from utils.data_dir import get_chats_dir

SCHEDULED_PREFIX = "scheduled_"
_KEEP_UNREAD_RUNS = 10  # Per task. A task that runs every hour would otherwise fill the chat list


def list_chats() -> list[dict]:
    """List all saved chat groups.

    Returns:
        List of chat group objects, sorted by updatedAt (newest first)
    """
    chats_dir = get_chats_dir()
    chats = []

    for chat_file in chats_dir.glob("*.json"):
        try:
            with open(chat_file, "r", encoding="utf-8") as f:
                chat = json.load(f)
                chats.append(chat)
        except (json.JSONDecodeError, IOError):
            continue

    # Sort by updatedAt, newest first
    chats.sort(key=lambda c: c.get("updatedAt", 0), reverse=True)
    return chats


def get_chat(chat_id: str) -> Optional[dict]:
    """Get a specific chat group by ID.

    Args:
        chat_id: The chat group ID

    Returns:
        Chat group object or None if not found
    """
    chat_path = get_chats_dir() / f"{chat_id}.json"

    if not chat_path.exists():
        return None

    try:
        with open(chat_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_chat(chat: dict) -> None:
    """Save a chat group to disk.

    Args:
        chat: Chat group object with at least an 'id' field

    Raises:
        OSError: If it cannot be saved.
    """
    with open(get_chats_dir() / f"{chat['id']}.json", "w", encoding="utf-8") as f:
        json.dump(chat, f, indent=2, ensure_ascii=False)


def delete_chat(chat_id: str) -> None:
    """Delete a chat group from disk, if it is there.

    Args:
        chat_id: The chat group ID

    Raises:
        OSError: If it cannot be deleted.
    """
    (get_chats_dir() / f"{chat_id}.json").unlink(missing_ok=True)


def list_unread_chats() -> list[dict]:
    """List the scheduled task results that the user has not opened yet.

    Returns:
        List of chat group objects, newest first
    """
    chats = [get_chat(path.stem) for path in get_chats_dir().glob(f"{SCHEDULED_PREFIX}*.json")]
    return sorted((c for c in chats if c and c.get("unread")), key=lambda c: c.get("createdAt", 0), reverse=True)


def save_scheduled_run(task_name: str, steps: list[dict], limit: Optional[int] = _KEEP_UNREAD_RUNS) -> None:
    """Save the answers of a scheduled task as a new unread chat, and drop its oldest unread ones.

    Args:
        task_name: Name of the task
        steps: Dicts with the 'user' request and the 'assistant' answer, in order
        limit: How many unread runs of this task to keep, or None for all

    Raises:
        OSError: If the chat cannot be saved.
    """
    now = datetime.now()
    created = int(now.timestamp() * 1000)
    prefix = SCHEDULED_PREFIX + re.sub(r"\W+", "_", task_name) + "_"
    while (get_chats_dir() / f"{prefix}{created}.json").exists():  # reminders can be due at the same moment
        created += 1
    save_chat({
        "id": f"{prefix}{created}",
        "name": S.SCHEDULED_CHAT_NAME.format(task=task_name, time=f"{now:%b} {now.day}, {now.hour % 12 or 12}:{now:%M %p}"),
        "messages": [{"role": role, "content": step[role]} for step in steps for role in ("user", "assistant")],
        "logs": [],
        "createdAt": created,
        "updatedAt": created,
        "unread": True,
    })
    runs = [c for c in list_unread_chats() if re.fullmatch(rf"{re.escape(prefix)}\d+", c["id"])]
    for chat in runs[limit:] if limit else []:
        with contextlib.suppress(OSError):  # the next run tries again
            delete_chat(chat["id"])
