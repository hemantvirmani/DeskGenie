"""Unit tests for agents/llm_factory.py — no real LLM calls made."""

import pytest
from langchain_core.callbacks import BaseCallbackHandler
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_factory(tools=None, logger=None):
    from agents.llm_factory import LLMClientFactory
    return LLMClientFactory(tools or [], logger or MagicMock())


def _openrouter_cfg(model="google/gemini-3.8-flash"):
    return {"type": "openrouter", "apiKey": "test-key", "model": model}


def _role_cfg(primary="gemini-flash", temperature=0.0, fallbacks=None):
    return {"primary": primary, "temperature": temperature, "fallbacks": fallbacks or []}


def _patch_model_config(cfg: dict):
    return patch("agents.llm_factory.get_model_config", return_value=cfg)


def _patch_inference_config(timeout=300):
    return patch(
        "agents.llm_factory.get_inference_config",
        return_value={"callTimeout": timeout},
    )


def _patch_role_config(primary="gemini-flash", temperature=0.0, fallbacks=None):
    return patch(
        "agents.llm_factory.get_role_config",
        return_value=_role_cfg(primary, temperature, fallbacks),
    )


# ---------------------------------------------------------------------------
# build() — provider type dispatch
# ---------------------------------------------------------------------------

class TestBuildProviderTypes:

    def test_openrouter_provider(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm) as MockOpenRouter:
            _make_factory().build("gemini-flash", temperature=0.0)
            MockOpenRouter.assert_called_once()
            call_kwargs = MockOpenRouter.call_args.kwargs
            assert call_kwargs["model"] == "google/gemini-3.8-flash"
            assert call_kwargs["api_key"] == "test-key"
            assert call_kwargs["temperature"] == 0.0

    def test_openrouter_provider_passes_temperature(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm) as MockOpenRouter:
            _make_factory().build("gemini-flash", temperature=0.7)
            assert MockOpenRouter.call_args.kwargs["temperature"] == 0.7

    def test_ollama_provider(self):
        cfg = {"type": "ollama", "baseUrl": "http://localhost:11434", "model": "qwen3.5:2b"}
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_model_config(cfg), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOllama", return_value=mock_llm) as MockOllama:
            _make_factory().build("local", temperature=0.0)
            MockOllama.assert_called_once()
            assert MockOllama.call_args.kwargs["base_url"] == "http://localhost:11434"
            # The instructions and tools alone need over 6,000 tokens
            assert MockOllama.call_args.kwargs["num_ctx"] >= 16_000

    def test_unknown_type_raises(self):
        cfg = {"type": "unknown-provider", "model": "some-model"}
        with _patch_model_config(cfg), _patch_inference_config():
            with pytest.raises(ValueError, match="Unknown provider type"):
                _make_factory().build("mystery", temperature=0.0)


class TestBuildChatModel:
    """Plain models: no tools bound, optional output cap."""

    def test_no_tools_bound_and_no_output_cap(self):
        from agents.llm_factory import build_chat_model
        with _patch_model_config(_openrouter_cfg()), _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter") as MockOpenRouter:
            llm = build_chat_model("gemini-pro")
        llm.bind_tools.assert_not_called()
        assert MockOpenRouter.call_args.kwargs["max_tokens"] is None

    def test_max_tokens_passed_through(self):
        from agents.llm_factory import build_chat_model
        with _patch_model_config(_openrouter_cfg()), _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter") as MockOpenRouter:
            build_chat_model("gemini-flash", max_tokens=99)
        assert MockOpenRouter.call_args.kwargs["max_tokens"] == 99


class TestOpenRouter:
    CFG = {"type": "openrouter", "apiKey": "or-key", "model": "google/gemini-3.8-flash"}

    def test_builds_client(self):
        from agents.llm_factory import build_chat_model
        with _patch_model_config(self.CFG), _patch_inference_config(timeout=300):
            llm = build_chat_model("gemini-flash", temperature=0.2, max_tokens=50)
        assert llm.model_name == "google/gemini-3.8-flash"
        assert llm.openrouter_api_key.get_secret_value() == "or-key"
        assert llm.request_timeout == 300_000  # milliseconds
        assert llm.temperature == 0.2
        assert llm.max_tokens == 50

    def test_key_falls_back_to_environment(self, monkeypatch):
        from agents.llm_factory import build_chat_model
        monkeypatch.setenv("OPENROUTER_API_KEY", "env-key")
        with _patch_model_config({**self.CFG, "apiKey": ""}), _patch_inference_config():
            llm = build_chat_model("gemini-flash")
        assert llm.openrouter_api_key.get_secret_value() == "env-key"

    def test_missing_key_says_where_to_set_it(self, monkeypatch):
        from agents.llm_factory import build_chat_model
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        with _patch_model_config({**self.CFG, "apiKey": ""}), _patch_inference_config():
            with pytest.raises(ValueError, match=r"inference\.llms\.gemini-flash\.apiKey"):
                build_chat_model("gemini-flash")

    def test_calls_are_traced(self):
        from agents.llm_factory import build_chat_model
        handler = BaseCallbackHandler()
        with _patch_model_config(self.CFG), _patch_inference_config(), \
             patch("agents.llm_factory.get_llm_callbacks", return_value=[handler]):
            assert build_chat_model("gemini-flash").callbacks == [handler]

    def test_sdk_does_not_retry_on_its_own(self):
        import httpx
        from agents.llm_factory import build_chat_model
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(503, json={"error": {"code": 503, "message": "down"}})

        real_client = httpx.Client
        with _patch_model_config(self.CFG), _patch_inference_config(), \
             patch("httpx.Client", lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw)):
            llm = build_chat_model("gemini-flash")
        with pytest.raises(Exception, match="down"):
            llm.invoke("hi")
        assert len(requests) == 1

    def test_reasoning_is_sent_back_after_a_tool_call(self):
        """Gemini 3+ can reject the next turn if its reasoning_details are dropped."""
        from langchain_core.messages import AIMessage
        from langchain_openrouter.chat_models import _convert_message_to_dict
        details = [{"type": "reasoning.encrypted", "data": "sig"}]
        message = AIMessage(content="", additional_kwargs={"reasoning_details": details},
                            tool_calls=[{"name": "t", "args": {}, "id": "1"}])
        assert _convert_message_to_dict(message)["reasoning_details"] == details


# ---------------------------------------------------------------------------
# build_for_role() — reads temperature from role config
# ---------------------------------------------------------------------------

class TestBuildForRole:

    def test_uses_primary_from_role_config(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_role_config(primary="gemini-flash", temperature=0.0), \
             _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm):
            client = _make_factory().build_for_role("agent")
            assert client is mock_llm

    def test_passes_role_temperature_to_llm(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_role_config(primary="gemini-flash", temperature=0.5), \
             _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm) as MockOpenRouter:
            _make_factory().build_for_role("vision")
            assert MockOpenRouter.call_args.kwargs["temperature"] == 0.5

    def test_defaults_temperature_to_zero_when_missing(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with patch("agents.llm_factory.get_role_config", return_value={"primary": "gemini-flash"}), \
             _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm) as MockOpenRouter:
            _make_factory().build_for_role("agent")
            assert MockOpenRouter.call_args.kwargs["temperature"] == 0.0


# ---------------------------------------------------------------------------
# build_fallbacks() — fallbacks inherit role temperature
# ---------------------------------------------------------------------------

class TestBuildFallbacks:

    def test_returns_ordered_list(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_role_config(temperature=0.0, fallbacks=["gemini-pro", "claude"]), \
             patch("agents.llm_factory.get_fallback_providers", return_value=["gemini-pro", "claude"]), \
             _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm):
            result = _make_factory().build_fallbacks("agent")
            assert [name for name, _ in result] == ["gemini-pro", "claude"]

    def test_fallbacks_inherit_role_temperature(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        with _patch_role_config(temperature=0.3, fallbacks=["gemini-pro"]), \
             patch("agents.llm_factory.get_fallback_providers", return_value=["gemini-pro"]), \
             _patch_model_config(_openrouter_cfg()), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm) as MockOpenRouter:
            _make_factory().build_fallbacks("agent")
            assert MockOpenRouter.call_args.kwargs["temperature"] == 0.3

    def test_skips_broken_provider_and_logs_warning(self):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = mock_llm
        good_cfg = _openrouter_cfg()
        bad_cfg = {"type": "unknown-type", "model": "x"}

        def side_effect_model_config(name):
            return bad_cfg if name == "broken" else good_cfg

        logger = MagicMock()
        with _patch_role_config(temperature=0.0, fallbacks=["broken", "gemini-pro"]), \
             patch("agents.llm_factory.get_fallback_providers", return_value=["broken", "gemini-pro"]), \
             patch("agents.llm_factory.get_model_config", side_effect=side_effect_model_config), \
             _patch_inference_config(), \
             patch("agents.llm_factory.ChatOpenRouter", return_value=mock_llm):
            result = _make_factory(logger=logger).build_fallbacks("agent")
            assert len(result) == 1
            assert result[0][0] == "gemini-pro"
            logger.warning.assert_called_once()

    def test_empty_when_no_fallbacks_configured(self):
        with _patch_role_config(fallbacks=[]), \
             patch("agents.llm_factory.get_fallback_providers", return_value=[]):
            result = _make_factory().build_fallbacks("agent")
            assert result == []
