"""Compare models from config.json on the benchmark tasks. Spends OpenRouter credits.

Usage:
    python -m benchmarks.run --models deepseek gemini-flash
"""

import argparse
import copy
import json
import os
import re
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import patch

import requests

from benchmarks.tasks import TASKS, Task
from resources.log_strings import PhoenixMessages as PX
from resources.state_strings import ModelProviders as MP
from resources.ui_strings import BenchmarkStrings as S
from utils import user_config
from utils.phoenix_tracking import start_phoenix_tracing

RESULTS_DIR = Path(__file__).parent / "results"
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


def benchmark_config(config: dict, llm_name: str) -> dict:
    """Return a copy of the user's config set up for one model.

    Args:
        config: The user's full config.
        llm_name: Entry in ``inference.llms`` that drives the agent.

    Returns:
        Config with that model as the agent, and no fallbacks, MCP servers, memory or Langfuse tracing.
    """
    config = copy.deepcopy(config)
    config["inference"]["roles"]["agent"].update(primary=llm_name, fallbacks=[])
    config["agent"]["maxSteps"] = MAX_STEPS
    config["mcpServers"] = {}
    config["memory"]["enabled"] = False
    config["observability"]["langfuse"].update(publicKey="", secretKey="")
    return config


def get_prices() -> Dict[str, Dict[str, float]]:
    """Fetch OpenRouter's prices per token.

    Returns:
        Dict of model ID to its ``prompt``, ``completion`` and ``cached`` price.

    Raises:
        requests.RequestException: If the price list cannot be fetched.
    """
    response = requests.get(PRICES_URL, timeout=30)
    response.raise_for_status()
    prices = {}
    for model in response.json()["data"]:
        p = model["pricing"]
        price = {"prompt": float(p["prompt"]), "completion": float(p["completion"]),
                 "cached": float(p.get("input_cache_read") or p["prompt"])}
        prices.setdefault(model.get("canonical_slug"), price)
        prices[model["id"]] = price
    return prices


def usage_cost(usage: Dict[str, dict], prices: Dict[str, Dict[str, float]], default_model: str) -> float:
    """Price the tokens used in one task.

    Args:
        usage: Token counts by model, from LangChain's usage callback.
        prices: Result of ``get_prices``.
        default_model: Model whose price is used if a reported name is not listed.

    Returns:
        Cost in US dollars. Models without a known price, such as local ones, count as free.
    """
    total = 0.0
    for model, tokens in usage.items():
        price = prices.get(model) or prices.get(default_model)
        if price:
            cached = (tokens.get("input_token_details") or {}).get("cache_read", 0) or 0
            total += ((tokens["input_tokens"] - cached) * price["prompt"] + cached * price["cached"]
                      + tokens["output_tokens"] * price["completion"])
    return total


def run_task(task: Task, folder: Path, prices: Dict[str, Dict[str, float]], model_id: str) -> dict:
    """Run one task through a new agent.

    Args:
        task: The task to run.
        folder: Empty folder for the task's files.
        prices: Result of ``get_prices``.
        model_id: Model ID of the agent, for pricing.

    Returns:
        Dict with the outcome, answer, time, tool errors and cost.
    """
    from agents.langgraphagent import LangGraphAgent
    from langchain_core.callbacks import get_usage_metadata_callback

    question, check = task.setup(folder)
    agent = LangGraphAgent(logger=_QuietLogger())
    agent.graph = _RecordingGraph(agent.graph)
    start = time.time()
    with get_usage_metadata_callback() as usage:
        answer = agent(question)
    seconds = time.time() - start
    try:
        correct = bool(check(answer))
    except Exception:  # an expected output file is missing or unreadable
        correct = False
    return {"task": task.name, "group": task.group, "correct": correct, "seconds": round(seconds, 1),
            "tool_errors": [r[:200] for r in agent.graph.tool_results if _TOOL_ERROR.match(r)],
            "cost": usage_cost(usage.usage_metadata, prices, model_id), "answer": answer}


def run_model(llm_name: str, tasks: List[Task], config: dict, prices: Dict[str, Dict[str, float]],
              budget: float, workdir: Path) -> List[dict]:
    """Run tasks in parallel on one model, starting no new task once the budget is spent.

    Args:
        llm_name: Entry in ``inference.llms``.
        tasks: Tasks to run.
        config: The user's full config.
        prices: Result of ``get_prices``.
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
        folder = workdir / llm_name / task.name
        folder.mkdir(parents=True)
        result = {"model": llm_name, **run_task(task, folder, prices, model_id)}
        with lock:
            results.append(result)
            print(S.TASK_DONE.format(mark=S.PASS if result["correct"] else S.FAIL, model=llm_name,
                                     task=task.name, seconds=result["seconds"]))

    with patch.object(user_config, "_load_config", lambda: benchmark_config(config, llm_name)):
        with ThreadPoolExecutor(PARALLEL_TASKS) as pool:
            list(pool.map(_run, tasks))
    return results


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(prog="python -m benchmarks.run", description=S.DESCRIPTION)
    parser.add_argument("--models", nargs="+", default=[], help=S.HELP_MODELS)
    parser.add_argument("--group", choices=sorted({t.group for t in TASKS.values()}), help=S.HELP_GROUP)
    parser.add_argument("--tasks", nargs="+", choices=list(TASKS), metavar="TASK", help=S.HELP_TASKS)
    parser.add_argument("--budget", type=float, default=1.0, help=S.HELP_BUDGET)
    parser.add_argument("--list", action="store_true", help=S.HELP_LIST)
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
    start_phoenix_tracing(PX.BENCHMARK_PROJECT)
    print(S.ESTIMATE.format(tasks=len(tasks), models=", ".join(args.models), estimate=estimate, budget=args.budget))

    results: List[dict] = []
    start_dir = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="deskgenie_bench_", ignore_cleanup_errors=True) as tmp:
        os.chdir(tmp)  # the agent's own files folder is created here, not in the project
        try:
            for name in args.models:
                spent = sum(r["cost"] for r in results)
                results += run_model(name, tasks, config, prices, args.budget - spent, Path(tmp))
        finally:
            os.chdir(start_dir)

    print(S.TABLE_HEADER)
    for name in args.models:
        rows = [r for r in results if r["model"] == name]
        if rows:
            print(S.TABLE_ROW.format(model=name, score=f"{sum(r['correct'] for r in rows)}/{len(rows)}",
                                     seconds=statistics.median(r["seconds"] for r in rows),
                                     errors=sum(len(r["tool_errors"]) for r in rows), cost=sum(r["cost"] for r in rows)))
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(S.SAVED.format(path=path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
