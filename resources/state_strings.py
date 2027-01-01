"""Centralized state keys and success return strings for Desktop AI Agent.

This module contains:
1. State keys used in LangGraph agent states
2. Success/info return strings (non-error messages)

Error messages are in error_strings.py.
"""


class StateKeys:
    """Keys used in agent state dictionaries."""
    QUESTION = "question"
    MESSAGES = "messages"
    ANSWER = "answer"
    STEP_COUNT = "step_count"
    FILE_NAME = "file_name"
    CHAT_HISTORY = "chat_history"
    EPISODIC_CONTEXT = "episodic_context"
    SEMANTIC_CONTEXT = "semantic_context"


class ModelProviders:
    """Model provider identifiers for LLM client creation."""
    OLLAMA = "ollama"
    OPENROUTER = "openrouter"

class AgentReturns:
    """Non-error return strings for agent operations."""

    # File reference note
    FILE_REFERENCE_NOTE = "\n\nNote: This question references a file: {file_name}"


class ToolReturns:
    """Success return strings for tool operations."""

    # Time
    TIME_RESULT = "The current local time in {timezone} is: {local_time}"
    WIKI_RESULTS = "wiki_results"
    ARVIX_RESULTS = "arvix_results"

    # Web
    TEXT_PART = "\n\n[Characters {start} to {end} of {total}. To read on, call {tool} again with start={end}.]"
    HTTP_RESPONSE_CUT = "\n\n[Response cut at {limit} of {total} characters. Use the API's filter or paging options to get less, or read a public page in parts with get_webpage_content.]"

    # Files
    FILE_WRITTEN = "Wrote {count} characters to {path}"
    REMINDER_SET = "Reminder set for {time}. It shows while DeskGenie is running. If DeskGenie is closed then, it shows the next time DeskGenie starts."
    REMINDER_NONE = "There are no reminders."
    REMINDER_CANCELED = "Reminder canceled."
    SCHEDULE_SET = "Scheduled. It runs next on {next}, and each result appears as a new chat. DeskGenie must be running; if it is closed then, the skill runs once when DeskGenie starts. Nobody can approve anything during a run, so steps that need a yes, such as sending email, are skipped."
    SCHEDULE_NONE = "There are no scheduled skills."
    SCHEDULE_CANCELED = "Schedule canceled. The skill is still saved."
    CLIPBOARD_EMPTY = "The clipboard is empty."
    CLIPBOARD_FILES = "The user copied these files:\n{paths}"
    CLIPBOARD_PICTURE = "The user copied a picture. It is saved at {path}. Use analyze_image to look at it."
    CLIPBOARD_WRITTEN = "Copied {count} characters to the clipboard"


class DesktopToolReturns:
    """Success return strings for desktop tool operations."""

    # File Operations
    FILES_RECYCLED = "Moved to the Recycle Bin:\n{items}"
    OPENED = "Opened: {item}"

    # Document Operations
    CREATED = "Created {path}"
