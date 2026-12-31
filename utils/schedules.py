"""Skills that run on their own at set times, kept in a file so that they survive a restart."""

import json
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

from resources.log_strings import SchedulerMessages as SM
from resources.ui_strings import ScheduleStrings as S
from utils.chat_storage import save_scheduled_run
from utils.data_dir import get_data_dir, get_skills_dir, save_json
from utils.notifications import notify
from utils.scheduler.scheduler import keep_checking

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

Schedule = Dict[str, Any]  # {"id", "skill", "time" ("HH:MM", local), "days" (empty for every day),
                           #  "next" (ISO, or None while it is switched off)}

_lock = threading.Lock()


def _path() -> Path:
    """Return the path of the schedules file."""
    return get_data_dir() / "schedules.json"


def _next_run(time: str, days: List[str], after: datetime) -> datetime:
    """Return the first moment after the given one that fits the time and the days."""
    run = datetime.combine(after, datetime.strptime(time, "%H:%M").time())
    while run <= after or (days and DAYS[run.weekday()] not in days):
        run += timedelta(days=1)
    return run


def list_skills() -> List[str]:
    """List the names of the saved skills.

    Returns:
        Names in alphabetical order.
    """
    return sorted(file.stem for file in get_skills_dir().glob("*.md"))


def list_schedules() -> List[Schedule]:
    """List the schedules.

    Returns:
        Schedules, the one that runs next first and those that are switched off last.
    """
    if not _path().exists():
        return []
    return sorted(json.loads(_path().read_text(encoding="utf-8")), key=lambda s: s["next"] or "off")


def add_schedule(skill: str, time: str, days: List[str]) -> Schedule:
    """Save a schedule.

    Args:
        skill: Name of the skill.
        time: 'HH:MM' (24-hour), in local time.
        days: Some of ``DAYS``, or empty for every day.

    Returns:
        The saved schedule.

    Raises:
        ValueError: If the time cannot be read.
    """
    schedule = {"id": uuid.uuid4().hex[:6], "skill": skill, "time": time, "days": [d for d in DAYS if d in days],
                "next": _next_run(time, days, datetime.now()).isoformat()}
    with _lock:
        save_json(_path(), [*list_schedules(), schedule])
    return schedule


def cancel_schedule(schedule_id: str) -> bool:
    """Remove a schedule. The skill stays.

    Args:
        schedule_id: ID of the schedule.

    Returns:
        False if there is no such schedule.
    """
    with _lock:
        schedules = list_schedules()
        kept = [s for s in schedules if s["id"] != schedule_id]
        if len(kept) == len(schedules):
            return False
        save_json(_path(), kept)
        return True


def change_schedules(changes: Dict[str, str]) -> None:
    """Switch schedules on or off, or delete them.

    Args:
        changes: "on", "off" or "deleted" by schedule ID. IDs that are gone by now are ignored.
    """
    with _lock:
        kept = [s for s in list_schedules() if changes.get(s["id"]) != "deleted"]
        for schedule in kept:
            change = changes.get(schedule["id"])
            if change == "off":
                schedule["next"] = None
            elif change == "on" and not schedule["next"]:
                schedule["next"] = _next_run(schedule["time"], schedule["days"], datetime.now()).isoformat()
        save_json(_path(), kept)


def _run_skill(skill: str) -> None:
    """Ask the agent to run a skill, save its answer as a new chat and notify the user."""
    from agents.agents import DeskGenieAgent  # imported late, because the agent's tools import this file
    from utils.memory import MemoryManager

    request = S.REQUEST.format(skill=skill)
    # User facts only: past episodes could make a regular run repeat stale answers.
    _, semantic_context = MemoryManager().build_context(request, None)
    answer = DeskGenieAgent()(request, semantic_context=semantic_context)
    if answer.startswith("Error:"):
        print(SM.SCHEDULE_FAILED.format(skill=skill, error=answer))
    name = skill.capitalize()
    save_scheduled_run(name, [{"user": request, "assistant": answer}])
    notify(name, S.READY)


def run_due_schedules() -> None:
    """Run each skill whose time has come, once even if it missed several times."""
    now = datetime.now()
    with _lock:
        schedules = list_schedules()
        due = [s for s in schedules if s["next"] and s["next"] <= now.isoformat()]
        if not due:
            return
        # Saved before running, so that a skill that crashes the app does not run again at every start
        for schedule in due:
            schedule["next"] = _next_run(schedule["time"], schedule["days"], now).isoformat()
        save_json(_path(), schedules)
    for schedule in due:
        try:
            _run_skill(schedule["skill"])
        except Exception as e:  # the others must still run
            print(SM.SCHEDULE_FAILED.format(skill=schedule["skill"], error=e))


async def watch_schedules() -> None:
    """Run skills when they are due, for as long as the app runs."""
    await keep_checking(run_due_schedules, SM.SCHEDULES_FAILED)
