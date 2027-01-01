"""Loggers for what the agent does: one for the window and one for the command line."""

import functools
import inspect
from contextvars import ContextVar
from typing import Any, Optional, Callable, Dict
from enum import Enum
import threading

from utils.stopping import check_stopped

# Global logger instance - shared across all modules
# Set once at startup via set_global_logger()
_global_logger: Optional["Logger"] = None
_global_logger_lock = threading.Lock()

# LangGraph copies the context into the threads that run tools, so each request keeps its own logger
_request_logger: ContextVar[Optional["Logger"]] = ContextVar("request_logger", default=None)


def set_global_logger(logger: "Logger") -> None:
    """Set the global logger instance.

    This should be called once at application startup:
    - UI mode: set to LogStreamer to show the logs in the window
    - CLI mode: set to ConsoleLogger for terminal output

    Args:
        logger: The logger instance to use globally
    """
    global _global_logger
    with _global_logger_lock:
        _global_logger = logger


def set_request_logger(logger: Optional["Logger"]) -> None:
    """Set the logger for work in the current context. It takes the place of the global one there.

    Args:
        logger: The logger of a request, or None to use the global one.
    """
    _request_logger.set(logger)


def get_global_logger() -> "Logger":
    """Get the logger of the current request, or else the global one.

    If no logger has been set, creates a default ConsoleLogger.

    Returns:
        The logger instance
    """
    if logger := _request_logger.get():
        return logger
    global _global_logger
    with _global_logger_lock:
        if _global_logger is None:
            _global_logger = ConsoleLogger(task_id="default")
        return _global_logger


class LogLevel(Enum):
    """Log levels for categorizing messages."""
    DEBUG = "debug"
    INFO = "info"
    QUESTION = "question"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"
    TOOL = "tool"
    STEP = "step"
    RESULT = "result"


class ConsoleLogger:
    """Logger that prints to the console (for CLI mode), in colors that match the UI panel."""

    def __init__(self, task_id: str = "cli"):
        self.task_id = task_id
        # Import colorama for colored console output
        try:
            from colorama import Fore, Style
            self._colors = {
                LogLevel.DEBUG: Fore.BLUE,
                LogLevel.INFO: Fore.BLUE,
                LogLevel.QUESTION: Fore.YELLOW,
                LogLevel.WARNING: Fore.YELLOW,
                LogLevel.ERROR: Fore.RED,
                LogLevel.SUCCESS: Fore.GREEN,
                LogLevel.TOOL: Fore.MAGENTA,
                LogLevel.STEP: Fore.CYAN,
                LogLevel.RESULT: Fore.LIGHTGREEN_EX,
            }
            self._reset = Style.RESET_ALL
        except ImportError:
            self._colors = {}
            self._reset = ""

    def log(self, message: str, level: LogLevel = LogLevel.INFO, **metadata):
        level_prefix = {
            LogLevel.DEBUG: "[DEBUG]",
            LogLevel.INFO: "[INFO]",
            LogLevel.QUESTION: "[QUESTION]",
            LogLevel.WARNING: "[WARNING]",
            LogLevel.ERROR: "[ERROR]",
            LogLevel.SUCCESS: "[SUCCESS]",
            LogLevel.TOOL: "[TOOL]",
            LogLevel.STEP: "[STEP]",
            LogLevel.RESULT: "[RESULT]",
        }.get(level, "[LOG]")
        color = self._colors.get(level, "")
        print(f"{color}{level_prefix} {message}{self._reset}")

    def info(self, message: str, **metadata):
        self.log(message, LogLevel.INFO, **metadata)

    def question(self, message: str, **metadata):
        self.log(message, LogLevel.QUESTION, **metadata)

    def error(self, message: str, **metadata):
        self.log(message, LogLevel.ERROR, **metadata)

    def warning(self, message: str, **metadata):
        self.log(message, LogLevel.WARNING, **metadata)

    def success(self, message: str, **metadata):
        self.log(message, LogLevel.SUCCESS, **metadata)

    def tool(self, message: str, **metadata):
        self.log(message, LogLevel.TOOL, **metadata)

    def tool_call(self, name: str, detail: str = '', about: str = '', **metadata):
        """Log a tool invocation in standard format: '* Name: detail'. The window also shows "about" in its steps."""
        message = f"* {name}: {detail}" if detail else f"* {name}"
        self.log(message, LogLevel.TOOL, step={"name": name, "about": about}, **metadata)

    def step(self, message: str, **metadata):
        self.log(message, LogLevel.STEP, **metadata)

    def result(self, message: str, **metadata):
        self.log(message, LogLevel.RESULT, **metadata)


class LogStreamer(ConsoleLogger):
    """Logger for the window: passes each entry on instead of printing it."""

    def __init__(self, send: Callable[[Dict[str, Any]], None]) -> None:
        """Create a logger.

        Args:
            send: Receives each entry, a dict with its ``level`` and ``message``. Entries of tools also have a
                ``step`` for the user, with its ``name`` and what it is ``about``.
        """
        super().__init__()
        self._send = send

    def log(self, message: str, level: LogLevel = LogLevel.INFO, **metadata) -> None:
        step = {"step": metadata["step"]} if "step" in metadata else {}
        self._send({"level": level.value, "message": message, **step})


# Type alias for logger interface
Logger = LogStreamer | ConsoleLogger


def log_tool_call(display_name: str, detail_param: int | None = None):
    """Decorator that logs a tool invocation via the global logger before execution.

    This is the single place where all tool call logging originates. Apply it to
    every tool function so the body never needs a manual get_global_logger().tool_call().

    Args:
        display_name: The display name string constant (e.g. ToolStrings.WEBSEARCH_CALLED).
        detail_param: Optional index of a preferred positional parameter to log.
                      If None, all passed parameters are logged as key=value pairs.

    Usage:
        @tool
        @track_tool_call("websearch")
        @log_tool_call(ToolStrings.WEBSEARCH_CALLED)
        def websearch(query: str) -> str:
            ...
    """
    def decorator(func):
        signature = inspect.signature(func)
        params = list(signature.parameters.keys())

        def _format_value(value: Any, max_len: int = 120) -> str:
            rendered = value if isinstance(value, str) else repr(value)
            if len(rendered) > max_len:
                return f"{rendered[:max_len - 3]}..."
            return rendered

        def _resolve_detail(args, kwargs) -> str:
            # Backward-compatible behavior for tools that explicitly set detail_param
            if detail_param is not None:
                if detail_param < len(args):
                    arg_name = params[detail_param] if detail_param < len(params) else f"arg{detail_param}"
                    return f"{arg_name}={_format_value(args[detail_param])}"
                if detail_param < len(params) and params[detail_param] in kwargs:
                    arg_name = params[detail_param]
                    return f"{arg_name}={_format_value(kwargs[arg_name])}"
                return ""

            # Default behavior: log all bound parameters
            try:
                bound = signature.bind_partial(*args, **kwargs)
                return ", ".join(
                    f"{name}={_format_value(value)}"
                    for name, value in bound.arguments.items()
                )
            except Exception:
                return ""

        def _resolve_about(args, kwargs) -> str:
            """Return the main parameter in a form for the user, or nothing if it is code or a long text."""
            index = detail_param or 0
            value = args[index] if index < len(args) else kwargs.get(params[index]) if index < len(params) else ""
            if isinstance(value, list):
                value = ", ".join(map(str, value))
            return _format_value(value) if isinstance(value, str) and "\n" not in value else ""

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            check_stopped()
            detail = _resolve_detail(args, kwargs)
            get_global_logger().tool_call(display_name, detail, _resolve_about(args, kwargs))
            return func(*args, **kwargs)

        return wrapper
    return decorator
