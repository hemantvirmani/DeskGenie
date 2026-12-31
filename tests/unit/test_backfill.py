"""Unit tests for utils/memory/backfill.py."""

from unittest.mock import patch

from utils.memory.backfill import backfill


def _chat(chat_id: str) -> dict:
    return {
        "id": chat_id,
        "name": "Chat",
        "createdAt": 1_000_000,
        "updatedAt": 4_000_000,
        "messages": [{"role": role, "content": "Text"} for role in ("user", "assistant") * 2],
    }


def _backfilled(chat: dict) -> list:
    with patch("utils.memory.backfill.list_chats", return_value=[chat]), \
         patch("utils.memory.backfill.get_chat", return_value=chat), \
         patch("utils.memory.backfill.index_episode") as index:
        backfill()
    return [call.kwargs for call in index.call_args_list]


def test_uses_the_dates_of_the_chat() -> None:
    assert [e["timestamp"] for e in _backfilled(_chat("group_1"))] == [2000, 4000]


def test_skips_scheduled_runs() -> None:
    assert _backfilled(_chat("scheduled_Morning_briefing_1")) == []
