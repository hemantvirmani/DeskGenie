"""Action registry — maps action name strings from config.json to Python callables."""

import os
from pathlib import Path
from typing import Callable, Dict, List


def _action_distill_memory() -> None:
    from utils.memory import MemoryManager
    MemoryManager().run_distillation()


def _action_prune_memory() -> None:
    from utils.memory import MemoryManager
    MemoryManager().run_pruning()


def _action_run_task_file(task_file_path: str) -> None:
    """Run each non-blank, non-heading line in a markdown task file as an agent query.

    Steps share one conversation, so a later step can use earlier answers. A failed step is
    logged and kept in the history, and the remaining steps still run. The answers are saved as a chat.
    """
    from resources.log_strings import SchedulerMessages as SM
    from agents.agents import DeskGenieAgent
    from resources.ui_strings import ReminderStrings as S
    from utils.chat_storage import save_scheduled_run
    from utils.notifications import notify
    from utils.memory import MemoryManager

    path = os.path.expanduser(task_file_path)
    print(SM.TASK_FILE_RUNNING.format(path=path))

    if not os.path.isfile(path):
        print(SM.TASK_FILE_NOT_FOUND.format(path=path))
        return

    with open(path, encoding="utf-8") as f:
        steps = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    if not steps:
        print(SM.TASK_FILE_EMPTY.format(path=path))
        return

    # User facts only: past episodes could make a recurring job repeat stale answers.
    _, semantic_context = MemoryManager().build_context(steps[0], None)

    agent = DeskGenieAgent()
    history: List[Dict[str, str]] = []
    failed = 0
    for step in steps:
        answer = agent(step, chat_history=history, semantic_context=semantic_context)
        if answer.startswith("Error:"):
            failed += 1
            print(SM.TASK_FILE_STEP_FAILED.format(step=step, error=answer))
        history.append({"user": step, "assistant": answer})
    name = Path(path).stem.replace("_", " ").capitalize()
    save_scheduled_run(name, history)
    notify(name, S.TASK_READY)

    if failed:
        print(SM.TASK_FILE_DONE_WITH_ERRORS.format(failed=failed, total=len(steps), path=path))
    else:
        print(SM.TASK_FILE_DONE.format(path=path))


ACTION_REGISTRY: Dict[str, Callable] = {
    "distill_memory": _action_distill_memory,
    "prune_memory": _action_prune_memory,
    "run_task_file": _action_run_task_file,
}
