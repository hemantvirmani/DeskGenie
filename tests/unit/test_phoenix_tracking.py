"""Unit tests for utils/phoenix_tracking.py. No Phoenix server is needed."""

import socket
from unittest.mock import patch

import pytest

import utils.phoenix_tracking as pt


def _config(endpoint: str) -> dict:
    return {"phoenix": {"endpoint": endpoint}}


@pytest.fixture
def instrumentor():
    with patch("openinference.instrumentation.langchain.LangChainInstrumentor") as mock:
        yield mock


def test_off_by_default(instrumentor):
    from utils.user_config import DEFAULT_CONFIG
    with patch.object(pt, "get_observability_config", return_value=DEFAULT_CONFIG["observability"]):
        assert pt.start_phoenix_tracing("p") is False
    instrumentor.assert_not_called()


def test_skipped_with_a_message_when_not_running(instrumentor, capsys):
    with patch.object(pt, "get_observability_config", return_value=_config("http://127.0.0.1:6006")), \
         patch.object(pt.socket, "create_connection", side_effect=ConnectionRefusedError):
        assert pt.start_phoenix_tracing("p") is False
    instrumentor.assert_not_called()
    assert "http://127.0.0.1:6006" in capsys.readouterr().out


def test_started_with_a_private_provider(instrumentor):
    from opentelemetry import trace
    with socket.create_server(("127.0.0.1", 0)) as server, \
         patch.object(pt, "get_observability_config",
                      return_value=_config(f"http://127.0.0.1:{server.getsockname()[1]}/")):
        assert pt.start_phoenix_tracing("My project") is True
    options = instrumentor.return_value.instrument.call_args.kwargs
    assert options["separate_trace_from_runtime_context"] is True
    provider = options["tracer_provider"]
    assert provider.resource.attributes["openinference.project.name"] == "My project"
    assert provider is not trace.get_tracer_provider()
    provider.shutdown()
