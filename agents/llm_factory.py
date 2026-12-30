"""LLM client factory for role-based model routing.

Builds bound LangChain chat clients from the ``inference`` section of
config.json.  Callers ask for a role (``"agent"``, ``"vision"``,
``"advisor"``); the factory resolves the primary LLM name from the role
config and instantiates the correct LangChain class based on the provider
type declared in that LLM's config block.
"""

import os
from typing import Any, List, Optional, Tuple

from langchain_ollama import ChatOllama
from langchain_openrouter import ChatOpenRouter

from app import config
from resources.state_strings import ModelProviders as MP
from resources.log_strings import LLMFactoryMessages as FM
from utils.user_config import get_inference_config, get_role_config, get_model_config, get_fallback_providers
from utils.langfuse_tracking import get_llm_callbacks
from utils.log_streamer import Logger


def build_chat_model(
    llm_name: str,
    temperature: float = 0.0,
    max_tokens: Optional[int] = None,
) -> Any:
    """Build a plain chat model (no tools bound) for a named LLM entry.

    Args:
        llm_name: Key in ``inference.llms`` (e.g. ``"gemini-flash"``).
        temperature: Sampling temperature (0 = deterministic).
        max_tokens: Cap on output tokens; None uses the provider's default.

    Returns:
        LangChain chat model.

    Raises:
        ValueError: If the provider type is unknown or required config is missing.
    """
    cfg = get_model_config(llm_name)
    timeout: int = get_inference_config().get("callTimeout", 300)
    ptype: str = cfg.get("type", "")

    if ptype == MP.OPENROUTER:
        api_key = cfg.get("apiKey") or os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError(FM.OPENROUTER_KEY_MISSING.format(name=llm_name))
        return ChatOpenRouter(
            model=cfg["model"],
            api_key=api_key,
            temperature=temperature,
            timeout=timeout * 1000,  # milliseconds
            # The agent loop does the retrying. max_retries=0 alone would leave the
            # SDK on its own default, which retries 5xx errors for up to an hour.
            max_retries=0,
            model_kwargs={"retries": None},
            max_tokens=max_tokens,
            callbacks=get_llm_callbacks(),
        )

    if ptype == MP.OLLAMA:
        return ChatOllama(  # type: ignore[call-arg]
            model=cfg["model"],
            base_url=cfg.get("baseUrl", "http://127.0.0.1:11434"),
            temperature=temperature,
            num_ctx=config.OLLAMA_CONTEXT_TOKENS,
            num_predict=max_tokens,
            callbacks=get_llm_callbacks(),
        )

    raise ValueError(FM.UNKNOWN_PROVIDER_TYPE.format(ptype=ptype, name=llm_name))


class LLMClientFactory:
    """Builds tool-bound LLM clients from the inference config.

    Args:
        tools: List of LangChain tools to bind to every client.
        logger: Logger instance for warnings and fallback notifications.
    """

    def __init__(self, tools: list, logger: Logger) -> None:
        self.tools = tools
        self.logger = logger

    def build(self, llm_name: str, temperature: float = 0.0) -> Any:
        """Build a tool-bound LLM client for a named LLM entry.

        Args:
            llm_name: Key in ``inference.llms`` (e.g. ``"gemini-flash"``).
            temperature: Sampling temperature (0 = deterministic). Callers
                should pass the role's temperature; defaults to 0.

        Returns:
            LangChain chat model with tools bound.

        Raises:
            ValueError: If the provider type is unknown or required config is missing.
        """
        return build_chat_model(llm_name, temperature).bind_tools(self.tools)

    def build_for_role(self, role: str) -> Any:
        """Build a client for the primary LLM of a role.

        Args:
            role: One of ``"agent"``, ``"vision"``, ``"advisor"``.

        Returns:
            Tool-bound LLM client using the role's primary LLM and temperature.
        """
        role_cfg = get_role_config(role)
        return self.build(
            role_cfg.get("primary", "gemini-flash"),
            temperature=role_cfg.get("temperature", 0.0),
        )

    def build_fallbacks(self, role: str) -> List[Tuple[str, Any]]:
        """Build clients for all fallback LLMs of a role.

        Fallbacks inherit the role's temperature.  Logs and skips any entry
        that fails to build (bad config, missing package).  Callers should
        treat an empty list as "no fallbacks available."

        Args:
            role: One of ``"agent"``, ``"vision"``, ``"advisor"``.

        Returns:
            Ordered list of ``(llm_name, client)`` pairs.
        """
        role_cfg = get_role_config(role)
        temperature: float = role_cfg.get("temperature", 0.0)
        result: List[Tuple[str, Any]] = []
        for name in get_fallback_providers(role):
            try:
                result.append((name, self.build(name, temperature=temperature)))
            except Exception as exc:
                cfg = get_model_config(name)
                self.logger.warning(
                    FM.PROVIDER_BUILD_FAILED.format(
                        name=name, ptype=cfg.get("type", "?"), error=exc
                    )
                )
        return result
