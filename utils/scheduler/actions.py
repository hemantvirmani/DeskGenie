"""Action registry — maps action name strings from config.json to Python callables."""

from typing import Callable, Dict


def _action_distill_memory() -> None:
    from utils.memory import MemoryManager
    MemoryManager().run_distillation()


ACTION_REGISTRY: Dict[str, Callable] = {
    "distill_memory": _action_distill_memory,
}
