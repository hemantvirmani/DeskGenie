"""Agent wrapper module."""

from typing import Optional

from utils.log_streamer import ConsoleLogger, Logger
from agents.langgraphagent import LangGraphAgent

# All agents are imported lazily to avoid loading unnecessary dependencies
# and suppress warnings from unused agent implementations


class DeskGenieAgent:
    """Wrapper class for the LangGraph agent."""

    def __init__(self, logger: Optional[Logger] = None):
        """Initialize the wrapper with the LangGraph agent.

        Args:
            logger: Optional logger for streaming logs to UI. If None, uses ConsoleLogger.
        """
        # Use ConsoleLogger if no logger provided (CLI mode)
        self.logger = logger or ConsoleLogger()
        self.agent = LangGraphAgent(logger=self.logger)

    def __call__(self, question: str, file_name: Optional[str] = None, chat_history: Optional[list] = None, episodic_context: Optional[str] = None, semantic_context: Optional[str] = None) -> str:
        """Invoke the active agent with the given question.

        Args:
            question: The question to answer
            file_name: Optional file name if the question references a file
            chat_history: Prior Q&A pairs from the current chat session
            episodic_context: Formatted past episodes from other chat sessions
            semantic_context: Distilled user facts from semantic_memory.md

        Returns:
            The agent's answer as a string
        """
        return self.agent(question, file_name, chat_history=chat_history, episodic_context=episodic_context, semantic_context=semantic_context)
