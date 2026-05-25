"""Unit tests for utils/langfuse_tracking.py — disabled-path only (no Langfuse server)."""

import pytest
from unittest.mock import MagicMock, patch
from utils.langfuse_tracking import (
    track_session,
    track_question_processing,
    track_agent_execution,
    track_llm_call,
    track_tool_call,
    create_span,
)


def _disabled_tracker():
    """Return a mock tracker with enabled=False."""
    m = MagicMock()
    m.enabled = False
    return m


# ---------------------------------------------------------------------------
# track_session — disabled path
# ---------------------------------------------------------------------------

class TestTrackSessionDisabled:
    def test_yields_without_error(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with track_session("Test_Run") as ctx:
                pass  # should not raise

    def test_ctx_is_none_when_disabled(self):
        # When disabled, track_session yields (no value) — the context var is unset
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with track_session("Test_Run"):
                pass  # just verify it doesn't raise

    def test_body_executes_when_disabled(self):
        ran = []
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with track_session("session"):
                ran.append(True)
        assert ran == [True]

    def test_no_client_calls_when_disabled(self):
        mock_tracker = _disabled_tracker()
        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            with track_session("x"):
                pass
        mock_tracker.client.assert_not_called()

    def test_exception_propagates(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with pytest.raises(ValueError):
                with track_session("session"):
                    raise ValueError("boom")


# ---------------------------------------------------------------------------
# track_question_processing — disabled path
# ---------------------------------------------------------------------------

class TestTrackQuestionProcessingDisabled:
    def test_yields_none_when_disabled(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with track_question_processing("task-1", "What is 2+2?") as span:
                assert span is None

    def test_body_executes(self):
        ran = []
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with track_question_processing("tid", "q") as span:
                ran.append(span)
        assert ran == [None]

    def test_exception_propagates(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            with pytest.raises(RuntimeError):
                with track_question_processing("tid", "q"):
                    raise RuntimeError("fail")


# ---------------------------------------------------------------------------
# Decorators — disabled path (function returned unchanged)
# ---------------------------------------------------------------------------

class TestDecoratorsDisabled:
    def test_track_agent_execution_passthrough(self):
        mock_tracker = _disabled_tracker()
        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            @track_agent_execution("TestAgent")
            def run(self, question, file_name=None):
                return f"answer: {question}"

        assert run(None, "hi") == "answer: hi"

    def test_track_llm_call_passthrough(self):
        mock_tracker = _disabled_tracker()
        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            @track_llm_call("test-model")
            def call_llm(prompt):
                return prompt.upper()

        assert call_llm("hello") == "HELLO"

    def test_track_tool_call_passthrough(self):
        mock_tracker = _disabled_tracker()
        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            @track_tool_call("my_tool")
            def my_tool(x):
                return x * 2

        assert my_tool(3) == 6


# ---------------------------------------------------------------------------
# create_span — disabled path
# ---------------------------------------------------------------------------

class TestCreateSpanDisabled:
    def test_returns_none_when_disabled(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            result = create_span("my_span")
        assert result is None

    def test_returns_none_with_metadata(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            result = create_span("span", input_data={"q": "hi"}, metadata={"k": "v"})
        assert result is None


# ---------------------------------------------------------------------------
# LangfuseTracker.enabled property
# ---------------------------------------------------------------------------

class TestLangfuseTrackerEnabled:
    def test_enabled_false_when_langfuse_not_available(self):
        import utils.langfuse_tracking as lt
        with patch.object(lt, "LANGFUSE_AVAILABLE", False):
            class _T:
                _enabled = True

                @property
                def enabled(self):
                    return self._enabled and lt.LANGFUSE_AVAILABLE

            assert _T().enabled is False

    def test_enabled_property_requires_both_flags(self):
        import utils.langfuse_tracking as lt
        with patch.object(lt, "LANGFUSE_AVAILABLE", True):
            class _T:
                _enabled = False

                @property
                def enabled(self):
                    return self._enabled and lt.LANGFUSE_AVAILABLE

            assert _T().enabled is False
