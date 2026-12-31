# DeskGenie Testing

## Setup

Install dev dependencies (one-time):

```bash
pip install -r requirements-dev.txt
```

Install git hooks (one-time, runs tests automatically before commit/push):

```bash
python scripts/install_hooks.py
```

---

## Running tests

```bash
# Unit tests only (fast, ~5s)
python -m pytest tests/unit -q

# Unit + integration tests
python -m pytest tests/unit tests/integration -q

# With coverage — terminal summary
python -m pytest tests/unit tests/integration --cov=. --cov-report=term-missing -q

# With coverage — HTML report (open htmlcov/index.html)
python -m pytest tests/unit tests/integration --cov=. --cov-report=html -q
```

---

## When tests run automatically

**On your desktop** (after `python scripts/install_hooks.py`):

| Event | What runs |
| ----- | --------- |
| `git commit` | Unit tests only (~5s) — blocks the commit if they fail |
| `git push` | Unit + integration tests (~15s) — blocks the push if they fail |

**On GitHub:**

| Event | What runs |
| ----- | --------- |
| Push to `main` | Unit + integration tests + frontend build + coverage upload to Codecov |
| Pull request targeting `main` | Same |

---

## Comparing models

`benchmarks/` runs everyday, multi-step and web tasks through the real agent and tools, and reports correct answers, time, tool errors and cost per model. It calls real models and **spends OpenRouter credits**, so nothing runs it automatically.

```bash
# Compare entries from inference.llms in your config.json
python -m benchmarks.run --models deepseek gemini-flash

# One group, or named tasks (use --list to see them)
python -m benchmarks.run --models deepseek --group everyday
python -m benchmarks.run --models deepseek --tasks csv_total merge_pdfs

# Earlier results, and which tasks were ever wrong. Free, and works with the options above
python -m benchmarks.run --history
```

It shows an estimated cost and starts right away. The estimate uses the price OpenRouter advertises, but the hosts it picks can charge several times more. The cost reported at the end, and the one `--budget` uses, is what OpenRouter charged. `--budget` (default $1) stops new tasks once that much is spent; tasks already running still finish. Memory, MCP servers and fallbacks are off during a run. If [Langfuse](CONFIGURATION.md#tracing) is set up, each task is traced as `Benchmark_<task>`. Answers are saved in `benchmarks/results/`, with the commit they ran on (a `+` means there were uncommitted changes).

The clipboard, reminders, schedules, skills and opened files are stand-ins during a run (`benchmarks/desktop.py`), so a model cannot touch yours. Nobody answers approval questions, so tasks can check that nothing is deleted or replaced without one.

Each task in `benchmarks/tasks.py` creates its own files and checks the result. Do not add questions from published benchmarks such as GAIA, whose terms forbid resharing them.

## Coverage omit list

These files are excluded from coverage measurement in `.coveragerc`:

| File | Reason |
| ---- | ------ |
| `venv/*`, `.venv/*` | Virtual environment — not source code |
| `tests/*` | Test files don't need to cover themselves |
| `frontend/*` | React frontend — not Python |
| `scripts/*` | Dev utility scripts — not application code |
| `hooks/*` | Git hooks — not application code |
| `windows/build.py` | Build infrastructure — not application code |
| `windows/tray.py` | Requires a live system tray (pystray) — cannot unit test |
| `deskgenie.py` | GUI entry point — requires a native window to start |
| `utils/memory/distiller.py` | Requires a live LLM call — no offline substitute |
| `utils/memory/backfill.py` | One-shot migration script — not part of the running app |
