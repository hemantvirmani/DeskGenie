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
| `mcp_servers/file_ops_server.py` | Requires a running MCP subprocess — cannot unit test |
| `tools/mcp_tools.py` | Requires MCP process to load — cannot unit test |
| `deskgenie.py` | GUI entry point — requires a native window to start |
| `utils/memory/distiller.py` | Requires a live LLM call — no offline substitute |
| `utils/memory/backfill.py` | One-shot migration script — not part of the running app |
