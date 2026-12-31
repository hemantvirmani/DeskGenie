"""Unit tests for utils/memory/distiller.py."""

from unittest.mock import patch

import pytest

from utils.memory.distiller import run_distillation

_NEWEST_FIRST = [
    {"text": "Q: Use kilometres.\nA: OK.", "metadata": {"chat_name": "New", "timestamp": 200}},
    {"text": "Q: Use miles.\nA: OK.", "metadata": {"chat_name": "Old", "timestamp": 100}},
]


@pytest.mark.parametrize("last_distilled_at, source", [
    (0.0, "get_recent_episodes"),
    (50.0, "get_episodes_since"),
])
def test_llm_reads_the_oldest_episode_first(last_distilled_at: float, source: str) -> None:
    with patch(f"utils.memory.episodic.{source}", return_value=_NEWEST_FIRST), \
         patch("utils.memory.semantic.read_semantic_memory", return_value=""), \
         patch("utils.memory.semantic.write_semantic_memory"), \
         patch("utils.memory.distiller._call_llm", return_value="# Facts\n- Uses kilometres") as llm:
        assert run_distillation(last_distilled_at) is True

    prompt = llm.call_args.args[0]
    assert prompt.index("Use miles") < prompt.index("Use kilometres")
