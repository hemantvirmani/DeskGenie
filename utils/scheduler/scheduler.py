"""APScheduler setup — loads jobs from config.json and manages the scheduler lifecycle."""

import asyncio
import functools
from typing import Callable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from app import config
from resources.log_strings import SchedulerMessages as SM

_scheduler: AsyncIOScheduler | None = None

_INTERVAL_KEYS = ("weeks", "days", "hours", "minutes", "seconds")
_CRON_KEYS = ("year", "month", "day", "week", "day_of_week", "hour", "minute", "second")


def get_scheduler() -> AsyncIOScheduler:
    """Return the singleton AsyncIOScheduler, creating it if necessary."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
    return _scheduler


def load_jobs(scheduler: AsyncIOScheduler) -> None:
    """Read jobs from config.json and register them with the scheduler.

    Unknown actions and triggers are logged and skipped rather than raising.
    Disabled jobs (enabled: false) are silently ignored.

    Args:
        scheduler: The APScheduler instance to register jobs on.
    """
    from utils.user_config import get_scheduler_config
    from utils.scheduler.actions import ACTION_REGISTRY

    jobs = get_scheduler_config().get("jobs", [])
    registered = 0

    for job in jobs:
        if not job.get("enabled", True):
            continue

        job_id = job.get("id", "unnamed")
        action_name = job.get("action", "")
        fn = ACTION_REGISTRY.get(action_name)
        if fn is None:
            print(SM.UNKNOWN_ACTION.format(action=action_name, job_id=job_id))
            continue

        if action_name == "run_task_file":
            task_file = job.get("taskFile")
            if task_file is None:
                print(SM.TASK_FILE_MISSING_KEY.format(job_id=job_id))
                continue
            fn = functools.partial(fn, task_file)

        trigger = _build_trigger(job)
        if trigger is None:
            print(SM.UNKNOWN_TRIGGER.format(trigger=job.get("trigger"), job_id=job_id))
            continue

        scheduler.add_job(fn, trigger, id=job_id, replace_existing=True)
        print(SM.JOB_REGISTERED.format(job_id=job_id, trigger=job.get("trigger")))
        registered += 1

    print(SM.STARTED.format(count=registered))


async def keep_checking(check: Callable[[], None], failed: str) -> None:
    """Check regularly whether something is due, for as long as the app runs.

    Checking a file, instead of a timer for each entry, also covers those that came due while the
    computer slept or the app was closed, and those added from the command line.

    Args:
        check: Function that does what is due.
        failed: What to print if a check fails, with ``{error}``.
    """
    while True:
        try:
            running = asyncio.get_running_loop().run_in_executor(None, check)
        except RuntimeError:  # Python starts no more threads, because the app is closing
            return
        try:
            await running
        except Exception as e:  # one bad check must not stop later ones
            print(failed.format(error=e))
        await asyncio.sleep(config.DUE_CHECK_SECONDS)


def _build_trigger(job: dict) -> IntervalTrigger | CronTrigger | None:
    """Build an APScheduler trigger from a job config dict."""
    trigger_type = job.get("trigger")

    if trigger_type == "interval":
        kwargs = {k: job[k] for k in _INTERVAL_KEYS if job.get(k)}
        if not kwargs:
            return None
        return IntervalTrigger(**kwargs)

    if trigger_type == "cron":
        kwargs = {k: job[k] for k in _CRON_KEYS if k in job}
        return CronTrigger(**kwargs)

    return None
