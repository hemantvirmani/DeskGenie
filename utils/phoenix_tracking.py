"""Local tracing with Arize Phoenix. Records each model and tool call of the agent."""

import socket
from urllib.parse import urlsplit

from resources.log_strings import PhoenixMessages as PX
from utils.user_config import get_observability_config

_CONNECT_TIMEOUT_SECONDS = 0.5


def _is_reachable(endpoint: str) -> bool:
    """Return True if something is listening at the endpoint."""
    url = urlsplit(endpoint)
    try:
        port = url.port or (443 if url.scheme == "https" else 80)
        with socket.create_connection((url.hostname, port), _CONNECT_TIMEOUT_SECONDS):
            return True
    except (OSError, ValueError):
        return False


def start_phoenix_tracing(project_name: str) -> bool:
    """Send traces to the Phoenix server in config.json, if one is set and running.

    Call once per process, before the agent runs.

    Args:
        project_name: Phoenix project to file the traces under.

    Returns:
        True if tracing was started.
    """
    endpoint = get_observability_config()["phoenix"]["endpoint"].rstrip("/")
    if not endpoint:
        return False
    if not _is_reachable(endpoint):
        print(PX.NOT_RUNNING.format(endpoint=endpoint))
        return False

    from openinference.instrumentation.langchain import LangChainInstrumentor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    # A private provider and separate traces, so this stays independent of Langfuse.
    provider = TracerProvider(resource=Resource.create({"openinference.project.name": project_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces")))
    LangChainInstrumentor().instrument(tracer_provider=provider, separate_trace_from_runtime_context=True)
    print(PX.ENABLED.format(endpoint=endpoint, project_name=project_name))
    return True
