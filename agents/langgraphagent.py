import os
import logging
import warnings
import re
import time

# Suppress TensorFlow/Keras warnings
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
logging.getLogger('tensorflow').setLevel(logging.ERROR)
warnings.filterwarnings('ignore', module='tensorflow')
warnings.filterwarnings('ignore', module='tf_keras')

from typing import Any, TypedDict, Optional, Annotated
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import MessagesState, StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import tools_condition
from langgraph.prebuilt import ToolNode
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint
from langchain_ollama import ChatOllama
from langchain_anthropic import ChatAnthropic

from tools.custom_tools import get_custom_tools_list
from resources.system_prompt import get_system_prompt
from utils.utils import cleanup_answer, extract_text_from_content, get_default_model_name
from app import config
from utils.user_config import get_active_provider, get_llm_config, get_provider_config

from tools.desktop_tools import get_desktop_tools_list
from tools.mcp_tools import get_mcp_tools_list
from utils.langfuse_tracking import track_agent_execution, track_llm_call
from utils.log_streamer import ConsoleLogger, Logger
from resources.ui_strings import AgentStrings as S
from resources.state_strings import StateKeys as SK, AgentReturns as AR, ModelProviders as MP
from resources.error_strings import AgentErrors as AE

# Suppress BeautifulSoup GuessedAtParserWarning
try:
    from bs4 import GuessedAtParserWarning
    warnings.filterwarnings('ignore', category=GuessedAtParserWarning)
except ImportError:
    pass

# Suppress Gemini schema warnings for unsupported JSON Schema keys (e.g. additionalProperties)
logging.getLogger("langchain_google_genai._function_utils").setLevel(logging.ERROR)


class AgentState(TypedDict):
    question: str
    messages: Annotated[list, add_messages]
    answer: str
    step_count: int
    file_name: str
    chat_history: list      # prior Q&A pairs from current session; read-only after init
    episodic_context: str   # formatted past episodes from other sessions; read-only after init
    semantic_context: str   # distilled user facts from semantic_memory.md; read-only after init


class LangGraphAgent:

    def __init__(self, logger: Optional[Logger] = None):
        """Initialize the LangGraph agent.

        Args:
            logger: Optional logger for streaming logs to UI. If None, uses ConsoleLogger.
        """
        self.logger = logger or ConsoleLogger()

        # Validate API key for the active provider
        _active = get_active_provider()
        if _active == MP.GOOGLE and not get_provider_config(MP.GOOGLE).get("apiKey"):
            self.logger.warning(S.GOOGLE_API_KEY_NOT_FOUND)

        self.tools = self._get_all_tools()
        self.llm_client_with_tools = self._create_llm_client()
        self.graph = self._build_graph()

    def _get_all_tools(self) -> list:
        """Get all available tools."""
        tools = get_custom_tools_list()

        # Add desktop tools
        desktop_tools = get_desktop_tools_list()
        tools.extend(desktop_tools)

        # Add MCP tools (auto-discovered from configured MCP servers)
        mcp_tools = get_mcp_tools_list()
        tools.extend(mcp_tools)

        return tools

    def _create_llm_client(self, model_provider: str = None):
        """Create and return the LLM client with tools bound based on the model provider."""
        llm_cfg = get_llm_config()
        model_provider = model_provider or get_active_provider()
        temperature: float = llm_cfg.get("agentTemperature", 0.0)
        timeout: int = llm_cfg.get("callTimeout", 300)

        if model_provider == MP.GOOGLE:
            google_cfg = get_provider_config(MP.GOOGLE)
            return ChatGoogleGenerativeAI(
                model=get_default_model_name(model_provider),
                temperature=temperature,
                api_key=google_cfg.get("apiKey", ""),
                timeout=timeout,
                thinking_budget=0,
                ).bind_tools(self.tools)

        elif model_provider == MP.HUGGINGFACE:
            hf_cfg = get_provider_config(MP.HUGGINGFACE)
            llmObject = HuggingFaceEndpoint(  # type: ignore[call-arg]
                repo_id=hf_cfg.get("model", "meta-llama/Llama-3.1-8B-Instruct"),  # type: ignore[call-arg]
                task="text-generation",  # type: ignore[call-arg]
                max_new_tokens=512,  # type: ignore[call-arg]
                temperature=0.7,  # type: ignore[call-arg]
                do_sample=False,  # type: ignore[call-arg]
                repetition_penalty=1.03,  # type: ignore[call-arg]
                huggingfacehub_api_token=hf_cfg.get("apiKey", "")  # type: ignore[call-arg]
            )
            return ChatHuggingFace(llm=llmObject).bind_tools(self.tools)

        elif model_provider == MP.OLLAMA:
            # Ollama runs locally - ensure Ollama server is running with the model pulled
            # e.g., `ollama serve` then `ollama pull qwen2.5:14b-instruct`
            ollama_cfg = get_provider_config(MP.OLLAMA)
            return ChatOllama(  # type: ignore[call-arg]
                model=ollama_cfg.get("model", "qwen3.5:2b"),
                base_url=ollama_cfg.get("baseUrl", "http://127.0.0.1:11434"),
                temperature=temperature,
                num_ctx=4096,  # Context window size
            ).bind_tools(self.tools)

        elif model_provider == MP.ANTHROPIC:
            anthropic_cfg = get_provider_config(MP.ANTHROPIC)
            return ChatAnthropic(  # type: ignore[call-arg]
                model=get_default_model_name(model_provider),
                api_key=anthropic_cfg.get("apiKey", ""),  # type: ignore[call-arg]
                temperature=temperature  # type: ignore[call-arg]
            ).bind_tools(self.tools)

        raise ValueError(f"Unsupported model provider: {model_provider}")

    # Nodes
    def _init_questions(self, state: AgentState):
        """Initialize the messages in the state with system prompt, chat history, and current question."""

        question_content = state[SK.QUESTION]
        if state.get(SK.FILE_NAME):
            question_content += AR.FILE_REFERENCE_NOTE.format(file_name=state[SK.FILE_NAME])

        # Build system prompt — semantic facts first, then episodic episodes
        system_content = get_system_prompt()
        semantic = state.get(SK.SEMANTIC_CONTEXT, "")
        if semantic:
            system_content += f"\n\n{S.MEMORY_SEMANTIC_HEADER}\n{semantic}"
            self.logger.info(S.MEMORY_SEMANTIC_LOADED.format(chars=len(semantic)))
        episodic = state.get(SK.EPISODIC_CONTEXT, "")
        if episodic:
            system_content += f"\n\n{S.MEMORY_EPISODIC_HEADER}\n{episodic}"
            self.logger.info(S.MEMORY_EPISODIC_RETRIEVED.format(count=episodic.count("[")))

        messages = [SystemMessage(content=system_content)]

        for pair in state.get(SK.CHAT_HISTORY, []):
            messages.append(HumanMessage(content=pair["user"]))
            messages.append(AIMessage(content=pair["assistant"]))

        messages.append(HumanMessage(content=question_content))

        return {SK.MESSAGES: messages, SK.STEP_COUNT: 0}

    @track_llm_call(get_default_model_name())
    def _assistant(self, state: AgentState):
        """Assistant node which calls the LLM with tools"""

        # Track and log current step
        current_step = state.get(SK.STEP_COUNT, 0) + 1
        self.logger.step(S.STEP_CALLING_LLM.format(step=current_step, count=len(state[SK.MESSAGES])))

        # Invoke LLM with tools enabled, with retry logic for 504 errors and empty responses
        from utils.user_config import get_agent_config
        max_retries = get_agent_config().get("maxRetries", 3)
        delay = config.INITIAL_RETRY_DELAY
        empty_delay = config.EMPTY_RESPONSE_RETRY_DELAY
        messages_to_send = state[SK.MESSAGES]  # may have nudge appended on empty-response retry

        response = None
        for attempt in range(max_retries + 1):
            try:
                response = self.llm_client_with_tools.invoke(messages_to_send)
            except Exception as e:
                error_msg = str(e)

                # Check if this is a 504 DEADLINE_EXCEEDED error
                if "504" in error_msg and "DEADLINE_EXCEEDED" in error_msg:
                    if attempt < max_retries:
                        self.logger.warning(S.RETRY_ATTEMPT.format(attempt=attempt + 1, max_retries=max_retries))
                        self.logger.info(S.RETRY_WAITING.format(delay=delay))
                        time.sleep(delay)
                        delay *= config.RETRY_BACKOFF_FACTOR
                        continue
                    else:
                        self.logger.error(S.RETRIES_EXHAUSTED.format(max_retries=max_retries))
                        self.logger.error(S.LLM_INVOCATION_FAILED_RETRIES.format(error=e))
                        return {
                            SK.MESSAGES: [],
                            SK.ANSWER: AE.AGENT_FAILED_RETRIES.format(max_retries=max_retries, error=str(e)[:100]),
                            SK.STEP_COUNT: current_step
                        }
                else:
                    # Not a 504 error - fail immediately without retry
                    self.logger.error(S.LLM_INVOCATION_FAILED.format(error=e))
                    return {
                        SK.MESSAGES: [],
                        SK.ANSWER: AE.AGENT_FAILED.format(error=str(e)[:100]),
                        SK.STEP_COUNT: current_step
                    }

            # Retry if the model returned no tool calls and no content (silent empty response)
            if not response.tool_calls and not str(response.content).strip():
                if attempt < max_retries:
                    self.logger.warning(S.RETRY_EMPTY_RESPONSE.format(attempt=attempt + 1, max_retries=max_retries))
                    self.logger.info(S.RETRY_WAITING.format(delay=empty_delay))
                    time.sleep(empty_delay)
                    empty_delay *= config.EMPTY_RESPONSE_RETRY_BACKOFF
                    # Inline nudge into the original HumanMessage (avoids invalid empty AIMessage)
                    original_messages = state[SK.MESSAGES]
                    last_human = next((m for m in reversed(original_messages) if isinstance(m, HumanMessage)), None)
                    if last_human:
                        nudged = HumanMessage(content=str(last_human.content) + S.EMPTY_RESPONSE_NUDGE)
                        messages_to_send = [nudged if m is last_human else m for m in original_messages]
                    # Recreate the LLM client to clear any stale session state
                    self.llm_client_with_tools = self._create_llm_client()
                    continue
                # All retries exhausted with empty responses - fall through
                self.logger.warning(S.RETRIES_EXHAUSTED.format(max_retries=max_retries))

            # Valid response (has tool calls or non-empty content) - exit retry loop
            break

        # If no tool calls, set the final answer
        assert response is not None
        if not response.tool_calls:
            content: Any = response.content

            # Handle case where content is a list (e.g. mixed content from Gemini)
            if isinstance(content, list):
                # Extract text from list of content parts
                text_parts = []
                for item in content:
                    if isinstance(item, dict) and 'text' in item:
                        text_parts.append(item['text'])
                    elif hasattr(item, 'text'):
                        text_parts.append(getattr(item, 'text'))
                    else:
                        text_parts.append(str(item))
                content = " ".join(text_parts)
            elif isinstance(content, dict) and 'text' in content:
                # Handle single dict with 'text' field
                content = content['text']
            elif hasattr(content, 'text'):
                # Handle object with text attribute
                content = getattr(content, 'text')
            else:
                # Fallback to string conversion
                content = str(content)

            # Clean up any remaining noise
            content = content.strip()

            return {
                SK.MESSAGES: [response],
                SK.ANSWER: content,
                SK.STEP_COUNT: current_step
            }

        return {
            SK.MESSAGES: [response],
            SK.STEP_COUNT: current_step
        }


    def _should_continue(self, state: AgentState):
        """Check if we should continue or stop based on step count and other conditions."""

        step_count = state.get(SK.STEP_COUNT, 0)

        # Stop if we've exceeded maximum steps
        from utils.user_config import get_agent_config
        if step_count >= get_agent_config().get("maxSteps", 25):
            self.logger.warning(S.LANGGRAPH_MAX_STEPS)
            # Force a final answer if we don't have one
            if not state.get(SK.ANSWER):
                state[SK.ANSWER] = AE.MAX_ITERATIONS
            return END

        # Otherwise use the default tools_condition
        return tools_condition(state)  # type: ignore[arg-type]


    def _build_graph(self):
        """Build and return the Compiled Graph for the agent."""

        graph = StateGraph(AgentState)

        # Build graph
        graph.add_node("init", self._init_questions)
        graph.add_node("assistant", self._assistant)
        graph.add_node("tools", ToolNode(self.tools, handle_tool_errors=True))
        graph.add_edge(START, "init")
        graph.add_edge("init", "assistant")
        graph.add_conditional_edges(
            "assistant",
            # Use custom should_continue instead of tools_condition
            self._should_continue,
        )
        graph.add_edge("tools", "assistant")
        # Compile graph
        return graph.compile()

    @track_agent_execution("LangGraph")
    def __call__(self, question: str, file_name: Optional[str] = None, chat_history: Optional[list] = None, episodic_context: Optional[str] = None, semantic_context: Optional[str] = None) -> str:
        """Invoke the agent graph with the given question and return the final answer.

        Args:
            question: The question to answer
            file_name: Optional file name if the question references a file
            chat_history: Prior Q&A pairs from the current chat session
            episodic_context: Formatted past episodes from other chat sessions
            semantic_context: Distilled user facts from semantic_memory.md
        """

        truncated_q = f"{question[:50]}..." if len(question) > 50 else question
        self.logger.step(S.LANGGRAPH_STARTING.format(question=truncated_q))
        if file_name:
            self.logger.info(S.LANGGRAPH_FILE.format(file_name=file_name))

        try:
            response = self.graph.invoke(
                {
                    SK.QUESTION: question,
                    SK.MESSAGES: [],
                    SK.ANSWER: "",
                    SK.STEP_COUNT: 0,
                    SK.FILE_NAME: file_name or "",
                    SK.CHAT_HISTORY: chat_history or [],
                    SK.EPISODIC_CONTEXT: episodic_context or "",
                    SK.SEMANTIC_CONTEXT: semantic_context or "",
                },
                config={"recursion_limit": config.AGENT_RECURSION_LIMIT}
            )

            answer = response.get(SK.ANSWER)
            if not answer or answer is None:
                self.logger.warning(S.LANGGRAPH_NULL_ANSWER)
                return AE.NO_ANSWER

            # Use utility function to extract text from various content formats
            answer = extract_text_from_content(answer)

            # Clean up the answer using utility function (includes stripping)
            answer = cleanup_answer(answer)

            truncated_ans = f"{answer[:200]}..." if len(answer) > 200 else answer
            self.logger.result(S.FINAL_ANSWER.format(answer=truncated_ans))
            return answer

        except GraphRecursionError:
            self.logger.warning(S.LANGGRAPH_RECURSION_LIMIT)
            return AE.MAX_ITERATIONS
        except Exception as e:
            self.logger.error(S.AGENT_INVOCATION_FAILED.format(error=e))
            return AE.GENERIC.format(error=str(e)[:100])
