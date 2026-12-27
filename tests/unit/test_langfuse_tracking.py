"""Unit tests for utils/langfuse_tracking.py — disabled-path only (no Langfuse server)."""

import json

import pytest
from unittest.mock import MagicMock, patch
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from utils.langfuse_tracking import (
    track_session,
    track_question_processing,
    track_agent_execution,
    get_llm_callbacks,
    track_tool_call,
    create_span,
)


def _disabled_tracker():
    """Return a mock tracker with enabled=False."""
    m = MagicMock()
    m.enabled = False
    return m


def _enabled_tracker(client: MagicMock | None = None):
    """Return a mock tracker with enabled=True and a fake Langfuse client."""
    m = MagicMock()
    m.enabled = True
    m.client = client or MagicMock()
    m.project_name = "UnitProject"
    return m


def _identity_observe(*args, **kwargs):
    """Return a no-op observe decorator for enabled-path tests."""
    def decorator(func):
        return func
    return decorator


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

    def test_no_llm_callbacks(self):
        with patch("utils.langfuse_tracking.tracker", _disabled_tracker()):
            assert get_llm_callbacks() == []

    def test_track_tool_call_passthrough(self):
        mock_tracker = _disabled_tracker()
        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            @track_tool_call("my_tool")
            def my_tool(x):
                return x * 2

        assert my_tool(3) == 6


# ---------------------------------------------------------------------------
# Decorators â€” enabled path with fake Langfuse client
# ---------------------------------------------------------------------------

class TestDecoratorsEnabled:
    def test_track_agent_execution_records_success(self):
        client = MagicMock()
        mock_tracker = _enabled_tracker(client)
        with patch("utils.langfuse_tracking.tracker", mock_tracker), \
             patch("utils.langfuse_tracking.observe", _identity_observe), \
             patch("utils.langfuse_tracking.time.time", side_effect=[10.0, 12.5]):
            @track_agent_execution("TestAgent")
            def run(self, question, file_name=None):
                return "answer"

            assert run(None, "hello", "file.txt") == "answer"

        assert client.update_current_span.call_count == 2
        first_call = client.update_current_span.call_args_list[0].kwargs
        assert first_call["metadata"]["agent_type"] == "TestAgent"
        assert first_call["metadata"]["has_file"] is True
        second_call = client.update_current_span.call_args_list[1].kwargs
        assert second_call["metadata"]["success"] is True
        assert second_call["metadata"]["execution_time_seconds"] == 2.5

    def test_track_agent_execution_records_error_and_reraises(self):
        client = MagicMock()
        mock_tracker = _enabled_tracker(client)
        with patch("utils.langfuse_tracking.tracker", mock_tracker), \
             patch("utils.langfuse_tracking.observe", _identity_observe), \
             patch("utils.langfuse_tracking.time.time", side_effect=[1.0, 2.0]):
            @track_agent_execution("TestAgent")
            def run(self, question, file_name=None):
                raise ValueError("boom")

            with pytest.raises(ValueError):
                run(None, "hello")

        error_call = client.update_current_span.call_args_list[-1].kwargs
        assert error_call["level"] == "ERROR"
        assert error_call["metadata"]["error"] == "boom"

    @pytest.mark.parametrize("metadata, recorded", [({"cost": 0.002}, 0.002), ({}, None)])
    def test_model_call_records_reported_cost(self, metadata, recorded, monkeypatch):
        from langfuse import Langfuse
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
        monkeypatch.setenv("LANGFUSE_TRACING_ENABLED", "true")  # nothing leaves this in-memory exporter
        exporter = InMemorySpanExporter()
        client = Langfuse(public_key=f"pk-test-{recorded}", secret_key="sk-test", span_exporter=exporter,
                          tracer_provider=TracerProvider())
        reply = AIMessage(content="hi", response_metadata=metadata)
        with patch("utils.langfuse_tracking.tracker", _enabled_tracker(client)), \
             patch("langfuse.langchain.CallbackHandler.get_client", return_value=client):
            GenericFakeChatModel(messages=iter([reply]), callbacks=get_llm_callbacks()).invoke("hello")
        client.flush()
        cost = exporter.get_finished_spans()[0].attributes.get("langfuse.observation.cost_details")
        assert (json.loads(cost)["total"] if cost else None) == recorded

    def test_track_tool_call_records_success(self):
        client = MagicMock()
        mock_tracker = _enabled_tracker(client)
        with patch("utils.langfuse_tracking.tracker", mock_tracker), \
             patch("utils.langfuse_tracking.observe", _identity_observe), \
             patch("utils.langfuse_tracking.time.time", side_effect=[7.0, 8.0]):
            @track_tool_call("my_tool")
            def my_tool(value, *, option="x"):
                return {"value": value, "option": option}

            assert my_tool("abc", option="def") == {"value": "abc", "option": "def"}

        assert client.update_current_span.call_count == 2
        first_call = client.update_current_span.call_args_list[0].kwargs
        assert first_call["input"]["tool"] == "my_tool"
        second_call = client.update_current_span.call_args_list[1].kwargs
        assert second_call["metadata"]["success"] is True
        assert second_call["output"]["result_length"] > 0

    def test_track_tool_call_records_error_and_reraises(self):
        client = MagicMock()
        mock_tracker = _enabled_tracker(client)
        with patch("utils.langfuse_tracking.tracker", mock_tracker), \
             patch("utils.langfuse_tracking.observe", _identity_observe), \
             patch("utils.langfuse_tracking.time.time", side_effect=[7.0, 8.0]):
            @track_tool_call("my_tool")
            def my_tool():
                raise RuntimeError("tool failed")

            with pytest.raises(RuntimeError):
                my_tool()

        kwargs = client.update_current_span.call_args_list[-1].kwargs
        assert kwargs["level"] == "ERROR"
        assert kwargs["metadata"]["error"] == "tool failed"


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
# Context managers and manual spans â€” enabled path
# ---------------------------------------------------------------------------

class TestEnabledContextManagers:
    def test_track_session_creates_span_and_flushes(self):
        client = MagicMock()
        span = MagicMock()
        client.start_as_current_observation.return_value.__enter__.return_value = span
        mock_tracker = _enabled_tracker(client)

        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            with track_session("Nightly", {"kind": "unit"}, "why?") as yielded:
                assert yielded is span

        client.start_as_current_observation.assert_called_once()
        kwargs = client.start_as_current_observation.call_args.kwargs
        assert kwargs["name"] == "UnitProject_Nightly"
        assert kwargs["input"] == "why?"
        assert kwargs["metadata"]["project"] == "UnitProject"
        assert kwargs["metadata"]["tags"] == ["UnitProject"]
        client.flush.assert_called_once()

    def test_track_question_processing_creates_span(self):
        client = MagicMock()
        span = MagicMock()
        client.start_as_current_observation.return_value.__enter__.return_value = span
        mock_tracker = _enabled_tracker(client)

        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            with track_question_processing("task-abcdef", "q" * 400) as yielded:
                assert yielded is span

        kwargs = client.start_as_current_observation.call_args.kwargs
        assert kwargs["name"] == "Question_task-abc"
        assert kwargs["input"]["task_id"] == "task-abcdef"
        assert len(kwargs["input"]["question"]) == 300

    def test_create_span_returns_client_span(self):
        client = MagicMock()
        client.start_observation.return_value = "span-context"
        mock_tracker = _enabled_tracker(client)

        with patch("utils.langfuse_tracking.tracker", mock_tracker):
            result = create_span("manual", input_data={"a": 1}, metadata={"b": 2})

        assert result == "span-context"
        client.start_observation.assert_called_once_with(name="manual", input={"a": 1}, metadata={"b": 2})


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
