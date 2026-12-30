"""Compare models from config.json on the benchmark tasks. Spends OpenRouter credits.

Usage:
    python -m benchmarks.run --models deepseek gemini-flash
    python -m benchmarks.run --history
"""

import argparse
import copy
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import patch

import requests
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_core.tracers.context import register_configure_hook

from benchmarks.desktop import DESKTOP
from benchmarks.tasks import TASKS, Task
from resources.state_strings import ModelProviders as MP
from resources.ui_strings import BenchmarkStrings as S
from utils import user_config

RESULTS_DIR = Path(__file__).parent / "results"
RESULT_NAME = "%Y-%m-%d_%H%M%S"
PRICES_URL = "https://openrouter.ai/api/v1/models"
MAX_STEPS = 20
PARALLEL_TASKS = 4
# Typical use per task, measured with DeepSeek, Gemini Flash and Kimi. Used only for the estimate.
TYPICAL_INPUT_TOKENS = 35_000
TYPICAL_OUTPUT_TOKENS = 1_000
_TOOL_ERROR = re.compile(r"\s*(error|exit \d|failed|invalid)", re.IGNORECASE)


class _QuietLogger:
    """Logger that drops everything, so parallel runs do not mix their output."""

    def __getattr__(self, name: str) -> Any:
        return lambda *args, **kwargs: None


class _RecordingGraph:
    """Agent graph that also keeps the text of each tool result."""

    def __init__(self, graph: Any) -> None:
        self._graph = graph
        self.tool_results: List[str] = []

    def invoke(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """Run the wrapped graph."""
        state = self._graph.invoke(*args, **kwargs)
        self.tool_results = [str(m.content) for m in state["messages"] if m.type == "tool"]
        return state


class _CostCounter(BaseCallbackHandler):
    """Collects what OpenRouter charged for each model call, including calls made inside tools."""

    def __init__(self) -> None:
        self.charges: List[float] = []

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Record the charge. Local models report none and count as free."""
        self.charges.append(response.generations[-1][-1].message.response_metadata.get("cost") or 0.0)


# LangChain adds the counter set here to every model call made in the same context.
_cost_counter: ContextVar[Optional[_CostCounter]] = ContextVar("benchmark_cost_counter", default=None)
register_configure_hook(_cost_counter, inheritable=True)


def benchmark_config(config: dict, llm_name: str) -> dict:
    """Return a copy of the user's config set up for one model.

    Args:
        config: The user's full config.
        llm_name: Entry in ``inference.llms`` that drives the agent.

    Returns:
        Config with that model as the agent, and no fallbacks, MCP servers or memory.
    """
    config = copy.deepcopy(config)
    config["inference"]["roles"]["agent"].update(primary=llm_name, fallbacks=[])
    config["agent"]["maxSteps"] = MAX_STEPS
    config["mcpServers"] = {}
    config["memory"]["enabled"] = False
    return config


def get_prices() -> Dict[str, Dict[str, float]]:
    """Fetch OpenRouter's advertised prices per token, used only for the estimate.

    The real charge depends on which host OpenRouter picks for each call.

    Returns:
        Dict of model ID to its ``prompt`` and ``completion`` price.

    Raises:
        requests.RequestException: If the price list cannot be fetched.
    """
    response = requests.get(PRICES_URL, timeout=30)
    response.raise_for_status()
    prices = {}
    for model in response.json()["data"]:
        p = model["pricing"]
        price = {"prompt": float(p["prompt"]), "completion": float(p["completion"])}
        prices.setdefault(model.get("canonical_slug"), price)
        prices[model["id"]] = price
    return prices


def run_task(task: Task, folder: Path, model_id: str) -> dict:
    """Run one task through a new agent.

    Args:
        task: The task to run.
        folder: Empty folder for the task's files.
        model_id: Model ID of the agent, shown in the trace.

    Returns:
        Dict with the outcome, answer, time, tool errors and cost.
    """
    from agents.langgraphagent import LangGraphAgent
    from utils.langfuse_tracking import track_session

    question, check = task.setup(folder)
    agent = LangGraphAgent(logger=_QuietLogger())
    agent.graph = _RecordingGraph(agent.graph)
    counter = _CostCounter()
    token = _cost_counter.set(counter)
    try:
        with track_session(f"Benchmark_{task.name}", {"model": model_id}, question) as span:
            start = time.time()
            answer = agent(question)
            seconds = time.time() - start
            if span:
                span.update(output=answer)
    finally:
        _cost_counter.reset(token)
    try:
        correct = bool(check(answer))
    except Exception:  # an expected output file is missing or unreadable
        correct = False
    return {"task": task.name, "group": task.group, "correct": correct, "seconds": round(seconds, 1),
            "tool_errors": [r[:200] for r in agent.graph.tool_results if _TOOL_ERROR.match(r)],
            "cost": sum(counter.charges), "answer": answer}


def run_model(llm_name: str, tasks: List[Task], config: dict, budget: float,
              workdir: Path) -> List[dict]:
    """Run tasks in parallel on one model, starting no new task once the budget is spent.

    Args:
        llm_name: Entry in ``inference.llms``.
        tasks: Tasks to run.
        config: The user's full config.
        budget: Dollars this model may spend.
        workdir: Folder that holds the task folders.

    Returns:
        One result per task that ran.
    """
    model_id = config["inference"]["llms"][llm_name]["model"]
    results: List[dict] = []
    lock = threading.Lock()

    def _run(task: Task) -> None:
        """Run one task unless the budget is spent."""
        with lock:
            if sum(r["cost"] for r in results) >= budget:
                print(S.SKIPPED_BUDGET.format(model=llm_name, task=task.name))
                return
        folder = Path(tempfile.mkdtemp(prefix="files_", dir=workdir))  # models read paths, so give nothing away
        result = {"model": llm_name, **run_task(task, folder, model_id)}
        with lock:
            results.append(result)
            print(S.TASK_DONE.format(mark=S.PASS if result["correct"] else S.FAIL, model=llm_name,
                                     task=task.name, seconds=result["seconds"]))

    model_config = benchmark_config(config, llm_name)
    model_config["preferences"]["default_output_dir"] = str(workdir)
    with patch.object(user_config, "_load_config", lambda: model_config), \
         DESKTOP.use(Path(tempfile.mkdtemp(prefix="files_", dir=workdir))):
        with ThreadPoolExecutor(PARALLEL_TASKS) as pool:
            list(pool.map(_run, tasks))
    return results


def _get_commit() -> str:
    """Return the short hash of the code being tested, with a + if it has uncommitted changes."""
    result = subprocess.run(["git", "describe", "--always", "--dirty=+", "--exclude=*"], cwd=Path(__file__).parent,
                            capture_output=True, encoding="utf-8")
    return result.stdout.strip()


def _print_history(models: List[str], task_names: List[str]) -> None:
    """Show each saved run, then the tasks that were ever wrong. No models means all of them."""
    correct: Dict[Tuple[str, str], List[bool]] = {}
    lines = []
    for path in sorted(RESULTS_DIR.glob("*.json")):
        run = datetime.strptime(path.stem, RESULT_NAME)
        saved = [r for r in json.loads(path.read_text(encoding="utf-8")) if r["task"] in task_names]
        for model in dict.fromkeys(r["model"] for r in saved):
            if models and model not in models:
                continue
            rows = [r for r in saved if r["model"] == model]
            for r in rows:
                correct.setdefault((r["task"], model), []).append(r["correct"])
            lines.append(S.HISTORY_ROW.format(
                run=f"{run:%Y-%m-%d %H:%M}", commit=rows[0].get("commit", ""), model=model,
                score=f"{sum(r['correct'] for r in rows)}/{len(rows)}", cost=sum(r["cost"] for r in rows),
                seconds=statistics.median(r["seconds"] for r in rows),
                wrong=", ".join(r["task"] for r in rows if not r["correct"])))
    if not lines:
        print(S.NO_HISTORY)
        return
    print("\n".join([S.HISTORY_HEADER, *lines]))
    sometimes_wrong = [(key, outcomes) for key, outcomes in sorted(correct.items()) if not all(outcomes)]
    if sometimes_wrong:
        print(S.HISTORY_TASKS_HEADER)
    for (task, model), outcomes in sometimes_wrong:
        print(S.HISTORY_TASK_ROW.format(task=task, model=model, score=f"{sum(outcomes)}/{len(outcomes)}"))


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(prog="python -m benchmarks.run", description=S.DESCRIPTION)
    parser.add_argument("--models", nargs="+", default=[], help=S.HELP_MODELS)
    parser.add_argument("--group", choices=sorted({t.group for t in TASKS.values()}), help=S.HELP_GROUP)
    parser.add_argument("--tasks", nargs="+", choices=list(TASKS), metavar="TASK", help=S.HELP_TASKS)
    parser.add_argument("--budget", type=float, default=1.0, help=S.HELP_BUDGET)
    parser.add_argument("--list", action="store_true", help=S.HELP_LIST)
    parser.add_argument("--history", action="store_true", help=S.HELP_HISTORY)
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the benchmark from the command line.

    Args:
        argv: Arguments, or None for ``sys.argv``.

    Returns:
        Process exit code.
    """
    args = _parse_args(argv)
    tasks = [t for t in TASKS.values()
             if (not args.group or t.group == args.group) and (not args.tasks or t.name in args.tasks)]
    if args.list:
        for task in tasks:
            print(S.LIST_LINE.format(group=task.group, task=task.name))
        return 0
    if args.history:
        _print_history(args.models, [t.name for t in tasks])
        return 0

    config = user_config.get_full_config()
    llms = config["inference"]["llms"]
    unknown = [m for m in args.models if m not in llms]
    if not args.models or unknown or not tasks:
        print(S.BAD_SELECTION.format(unknown=", ".join(unknown) or "-", available=", ".join(llms)))
        return 2

    prices = get_prices()
    estimate = 0.0
    for name in args.models:
        price = prices.get(llms[name]["model"])
        if price:
            estimate += len(tasks) * (TYPICAL_INPUT_TOKENS * price["prompt"] + TYPICAL_OUTPUT_TOKENS * price["completion"])
        elif llms[name].get("type") == MP.OPENROUTER:
            print(S.NO_PRICE.format(model=name))
            return 2
    print(S.ESTIMATE.format(tasks=len(tasks), models=", ".join(args.models), estimate=estimate, budget=args.budget))

    results: List[dict] = []
    start_dir = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="deskgenie_", ignore_cleanup_errors=True) as tmp:
        os.chdir(tmp)  # the agent's own files folder is created here, not in the project
        try:
            for name in args.models:
                spent = sum(r["cost"] for r in results)
                results += run_model(name, tasks, config, args.budget - spent, Path(tmp))
        finally:
            os.chdir(start_dir)

    print(S.TABLE_HEADER)
    for name in args.models:
        rows = [r for r in results if r["model"] == name]
        if rows:
            print(S.TABLE_ROW.format(model=name, score=f"{sum(r['correct'] for r in rows)}/{len(rows)}",
                                     seconds=statistics.median(r["seconds"] for r in rows),
                                     errors=sum(len(r["tool_errors"]) for r in rows), cost=sum(r["cost"] for r in rows)))
    commit = _get_commit()
    results = [{"commit": commit, **r} for r in results]
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{datetime.now().strftime(RESULT_NAME)}.json"
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(S.SAVED.format(path=path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
