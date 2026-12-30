"""Unit tests for the retry and fallback logic in agents/langgraphagent.py."""

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from langchain_core.messages import AIMessage

from agents.langgraphagent import LangGraphAgent, _is_transient_error


class _HTTPError(Exception):
    def __init__(self, status_code, body=""):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code
        self.body = body


@pytest.mark.parametrize("error, expected", [
    (_HTTPError(429), True),
    (_HTTPError(503), True),
    (_HTTPError(200, '{"error": {"code": 502, "message": "upstream"}}'), True),
    (httpx.ReadTimeout("timed out"), True),
    (_HTTPError(401), False),
    (_HTTPError(402), False),
    (_HTTPError(404), False),
    (_HTTPError(200, "not json"), False),
    (ValueError("bad input"), False),
])
def test_is_transient_error(error, expected):
    assert _is_transient_error(error) is expected


def _run_agent(primary, fallbacks=()):
    """Run one question through the real graph with fake LLM clients."""
    factory = MagicMock()
    factory.return_value.build_for_role.return_value = primary
    factory.return_value.build_fallbacks.return_value = list(fallbacks)
    with patch("agents.langgraphagent.LLMClientFactory", factory), \
         patch("agents.langgraphagent.get_mcp_tools_list", return_value=[]), \
         patch("agents.langgraphagent.time.sleep"):
        return LangGraphAgent(logger=MagicMock())("hi")


def _llm(*results):
    return SimpleNamespace(invoke=MagicMock(side_effect=list(results)))


def test_transient_error_is_retried():
    llm = _llm(_HTTPError(503), AIMessage(content="done"))
    assert _run_agent(llm) == "done"
    assert llm.invoke.call_count == 2


def test_out_of_credits_fails_immediately():
    llm = _llm(_HTTPError(402))
    assert _run_agent(llm).startswith("Error:")
    assert llm.invoke.call_count == 1


def test_fallback_used_when_retries_run_out():
    primary = SimpleNamespace(invoke=MagicMock(side_effect=_HTTPError(503)))
    backup = _llm(AIMessage(content="from backup"))
    assert _run_agent(primary, [("backup", backup)]) == "from backup"


def test_agent_is_told_about_saved_skills(tmp_path):
    (tmp_path / "morning briefing.md").write_text("Say hello", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a skill", encoding="utf-8")
    llm = _llm(AIMessage(content="done"))
    with patch("agents.langgraphagent.get_skills_dir", return_value=tmp_path):
        _run_agent(llm)
    system_prompt = llm.invoke.call_args.args[0][0].content
    assert "All saved skills: morning briefing\n" in system_prompt
    assert f"{tmp_path}{os.sep}<name>.md" in system_prompt
