"""LLM client factory for role-based model routing.

Builds bound LangChain chat clients from the ``inference`` section of
config.json.  Callers ask for a role (``"agent"``, ``"vision"``,
``"advisor"``); the factory resolves the primary LLM name from the role
config and instantiates the correct LangChain class based on the provider
type declared in that LLM's config block.
"""

import os
from typing import Any, Dict, List, Optional, Tuple

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_anthropic import ChatAnthropic
from langchain_ollama import ChatOllama
from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint
from langchain_openrouter import ChatOpenRouter

from resources.state_strings import ModelProviders as MP
from resources.log_strings import LLMFactoryMessages as FM
from utils.user_config import get_inference_config, get_role_config, get_model_config, get_fallback_providers
from utils.log_streamer import Logger


def build_chat_model(
    llm_name: str,
    temperature: float = 0.0,
    max_tokens: Optional[int] = None,
    disable_thinking: bool = False,
) -> Any:
    """Build a plain chat model (no tools bound) for a named LLM entry.

    Args:
        llm_name: Key in ``inference.llms`` (e.g. ``"gemini-flash"``).
        temperature: Sampling temperature (0 = deterministic).
        max_tokens: Cap on output tokens; None uses the provider's default.
        disable_thinking: Turn off thinking on Google models. Pro models reject this.

    Returns:
        LangChain chat model.

    Raises:
        ValueError: If the provider type is unknown or required config is missing.
    """
    cfg = get_model_config(llm_name)
    timeout: int = get_inference_config().get("callTimeout", 300)
    ptype: str = cfg.get("type", "")
    limit: Dict[str, int] = {"max_tokens": max_tokens} if max_tokens else {}

    if ptype == MP.OPENROUTER:
        api_key = cfg.get("apiKey") or os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError(FM.OPENROUTER_KEY_MISSING.format(name=llm_name))
        return ChatOpenRouter(
            model=cfg["model"],
            api_key=api_key,
            temperature=temperature,
            timeout=timeout * 1000,  # milliseconds, unlike the other clients
            # The agent loop does the retrying. max_retries=0 alone would leave the
            # SDK on its own default, which retries 5xx errors for up to an hour.
            max_retries=0,
            model_kwargs={"retries": None},
            **limit,
        )

    if ptype == MP.GOOGLE:
        thinking: Dict[str, int] = {"thinking_budget": 0} if disable_thinking else {}
        return ChatGoogleGenerativeAI(
            model=cfg["model"],
            temperature=temperature,
            api_key=cfg.get("apiKey", ""),
            timeout=timeout,
            **thinking,
            **limit,
        )

    if ptype == MP.ANTHROPIC:
        return ChatAnthropic(  # type: ignore[call-arg]
            model=cfg["model"],
            api_key=cfg.get("apiKey", ""),  # type: ignore[call-arg]
            temperature=temperature,  # type: ignore[call-arg]
            **limit,
        )

    if ptype == MP.OLLAMA:
        return ChatOllama(  # type: ignore[call-arg]
            model=cfg["model"],
            base_url=cfg.get("baseUrl", "http://127.0.0.1:11434"),
            temperature=temperature,
            num_ctx=4096,
            num_predict=max_tokens,
        )

    if ptype == MP.OPENAI_COMPATIBLE:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=cfg["model"],
            api_key=cfg.get("apiKey", ""),
            base_url=cfg.get("baseUrl"),
            temperature=temperature,
            timeout=timeout,
            **limit,
        )

    if ptype == MP.HUGGINGFACE:
        endpoint = HuggingFaceEndpoint(  # type: ignore[call-arg]
            repo_id=cfg.get("model", "meta-llama/Llama-3.1-8B-Instruct"),
            task="text-generation",
            max_new_tokens=max_tokens or 512,
            temperature=0.7,
            do_sample=False,
            repetition_penalty=1.03,
            huggingfacehub_api_token=cfg.get("apiKey", ""),
        )
        return ChatHuggingFace(llm=endpoint)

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
        return build_chat_model(llm_name, temperature, disable_thinking=True).bind_tools(self.tools)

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
