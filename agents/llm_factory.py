"""LLM client factory for role-based model routing.

Builds bound LangChain chat clients from the ``inference`` section of
config.json.  Callers ask for a role (``"agent"``, ``"vision"``,
``"advisor"``); the factory resolves the primary LLM name from the role
config and instantiates the correct LangChain class based on the provider
type declared in that LLM's config block.
"""

from typing import Any, List, Tuple

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_anthropic import ChatAnthropic
from langchain_ollama import ChatOllama
from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint

from resources.state_strings import ModelProviders as MP
from resources.log_strings import LLMFactoryMessages as FM
from utils.user_config import get_inference_config, get_role_config, get_model_config, get_fallback_providers
from utils.log_streamer import Logger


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
        cfg = get_model_config(llm_name)
        inf = get_inference_config()
        timeout: int = inf.get("callTimeout", 300)
        ptype: str = cfg.get("type", "")

        if ptype == MP.GOOGLE:
            return ChatGoogleGenerativeAI(
                model=cfg["model"],
                temperature=temperature,
                api_key=cfg.get("apiKey", ""),
                timeout=timeout,
                thinking_budget=0,
            ).bind_tools(self.tools)

        if ptype == MP.ANTHROPIC:
            return ChatAnthropic(  # type: ignore[call-arg]
                model=cfg["model"],
                api_key=cfg.get("apiKey", ""),  # type: ignore[call-arg]
                temperature=temperature,  # type: ignore[call-arg]
            ).bind_tools(self.tools)

        if ptype == MP.OLLAMA:
            return ChatOllama(  # type: ignore[call-arg]
                model=cfg["model"],
                base_url=cfg.get("baseUrl", "http://127.0.0.1:11434"),
                temperature=temperature,
                num_ctx=4096,
            ).bind_tools(self.tools)

        if ptype == MP.OPENAI_COMPATIBLE:
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(
                model=cfg["model"],
                api_key=cfg.get("apiKey", ""),
                base_url=cfg.get("baseUrl"),
                temperature=temperature,
                timeout=timeout,
            ).bind_tools(self.tools)

        if ptype == MP.HUGGINGFACE:
            endpoint = HuggingFaceEndpoint(  # type: ignore[call-arg]
                repo_id=cfg.get("model", "meta-llama/Llama-3.1-8B-Instruct"),
                task="text-generation",
                max_new_tokens=512,
                temperature=0.7,
                do_sample=False,
                repetition_penalty=1.03,
                huggingfacehub_api_token=cfg.get("apiKey", ""),
            )
            return ChatHuggingFace(llm=endpoint).bind_tools(self.tools)

        raise ValueError(FM.UNKNOWN_PROVIDER_TYPE.format(ptype=ptype, name=llm_name))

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
