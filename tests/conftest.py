"""Shared pytest fixtures for DeskGenie test suite."""

import sys
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure project root is on sys.path for all test modules
_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


# Tests read the real config.json, so keep them from sending traces to Langfuse.
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"


# ---------------------------------------------------------------------------
# File-system fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_dir():
    """Isolated temporary directory, cleaned up after each test."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def tmp_chats_dir(tmp_dir):
    """Temporary chats directory, wired into chat_storage functions."""
    chats = tmp_dir / "chats"
    chats.mkdir()
    with patch("utils.chat_storage.get_chats_dir", return_value=chats):
        yield chats


@pytest.fixture
def tmp_memory_dir(tmp_dir):
    """Temporary memory directory, wired into semantic + manager functions."""
    mem = tmp_dir / "memory"
    mem.mkdir()
    with patch("utils.memory.semantic.get_memory_dir", return_value=mem), \
         patch("utils.memory.memory_manager.get_memory_dir", return_value=mem):
        yield mem


@pytest.fixture
def tmp_config_dir(tmp_dir):
    """Temporary config dir where no config.json exists (forces defaults)."""
    with patch("utils.user_config.get_config_path", return_value=tmp_dir / "config.json"), \
         patch("utils.user_config._get_fallback_dir", return_value=tmp_dir):
        yield tmp_dir


# ---------------------------------------------------------------------------
# Sample data fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_chat():
    return {
        "id": "chat-001",
        "name": "Test Chat",
        "messages": [],
        "logs": [],
        "createdAt": 1700000000,
        "updatedAt": 1700000100,
    }


@pytest.fixture
def sample_results():
    """Three (task_id, question, answer) tuples."""
    return [
        ("tid-1", "What is the capital of France?", "Paris"),
        ("tid-2", "What is 2+2?", "4"),
        ("tid-3", "Who wrote Hamlet?", "Shakespeare"),
    ]


# ---------------------------------------------------------------------------
# The API of the page
# ---------------------------------------------------------------------------

@pytest.fixture
def events():
    """What the page was sent while a request ran."""
    return []


@pytest.fixture
def api(tmp_chats_dir, tmp_dir, events):
    """The API that the page calls, with the background work running but no real scheduler or MCP servers."""
    with patch("app.genie_api.get_scheduler"), \
         patch("app.genie_api.load_jobs"), \
         patch("app.genie_api.get_server_tools"), \
         patch("utils.reminders.get_data_dir", return_value=tmp_dir), \
         patch("utils.schedules.get_data_dir", return_value=tmp_dir), \
         patch("app.genie_api.set_global_logger"):
        from app.genie_api import open_api
        with open_api(events.append) as api:
            yield api
