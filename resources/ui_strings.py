"""Centralized UI strings for Desktop AI Agent.

All user-facing strings displayed in the UI log panel and console are defined here.
This makes it easy to update messaging and enables future localization.
"""


class AgentStrings:
    """Strings for agent operations."""

    # Separators
    LINE_SEPARATOR = "=" * 60

    # Initialization
    ERROR_INSTANTIATING_AGENT = "Failed to Create Agent: {error}"

    # LangGraph Agent
    LANGGRAPH_STARTING = "LangGraph Agent Starting: {question}"
    LANGGRAPH_FILE = "File: {file_name}"
    LANGGRAPH_REQUESTING_TOOLS = "Requesting {count} Tool(s): {tools}"
    LANGGRAPH_MAX_STEPS = "Maximum Steps Reached (40)"
    LANGGRAPH_RECURSION_LIMIT = "Recursion limit reached, agent could not resolve the question"
    CALLING_TOOLS = "Calling tools"
    LANGGRAPH_NULL_ANSWER = "Agent Returned No Answer"

    # ReAct Agent
    REACT_STARTING = "ReAct Agent Starting: {question}"
    REACT_NO_MESSAGES = "Agent Returned No Messages"
    REACT_NULL_ANSWER = "Agent Returned No Answer"

    # LLM Calls
    STEP_CALLING_LLM = "Step {step}: Calling LLM with {count} messages"
    RETRY_ATTEMPT = "Retry {attempt}/{max_retries}: {error}"
    RETRY_EMPTY_RESPONSE = "Retry {attempt}/{max_retries}: Empty LLM response (no tools, no content)"
    EMPTY_RESPONSE_NUDGE = "\n\nIMPORTANT: You must use the available tools to research and answer this question. Do not return an empty response."
    RETRY_WAITING = "Retrying in {delay:.1f} seconds..."
    RETRIES_EXHAUSTED = "Retries Exhausted ({max_retries})"
    LLM_INVOCATION_FAILED_RETRIES = "LLM Failed After Retries: {error}"
    LLM_INVOCATION_FAILED = "LLM Failed: {error}"
    AGENT_INVOCATION_FAILED_RETRIES = "Agent Failed After Retries: {error}"
    AGENT_INVOCATION_FAILED = "Agent Failed: {error}"

    # MCP Tools
    MCP_TOOLS_LOADED = "Loaded {count} MCP tool(s) from {servers} MCP server(s)"
    MCP_TOOLS_NONE_CONFIGURED = "No MCP servers configured — skipping MCP tool discovery"
    MCP_TOOLS_FAILED = "MCP tool loading failed: {error}"
    MCP_TOOL_CALLED = "MCP: {server} › {tool}"
    MCP_APPROVAL_QUESTION = "{server} needs your approval ({tool}):"
    MCP_RISKY_QUESTION = "Allow this action in {server}?\n\n{tool}\n{arguments}"
    MCP_SIGN_IN_QUESTION = "You need to sign in to use {server}. Open your browser now?"
    MCP_SIGN_IN_WAITING = "Waiting for you to sign in to {server} in your browser..."

    # Results
    FINAL_ANSWER = "Final Answer: {answer}"

    # Memory
    MEMORY_SEMANTIC_HEADER = (
        "## What I generally know about this user\n\n"
        "The following facts have been distilled from many past interactions. "
        "Apply them proactively — do not say you lack access to this information."
    )
    MEMORY_EPISODIC_HEADER = (
        "## What I already know about this user\n\n"
        "The following was established in prior conversations with this user. "
        "Use it to answer questions — do not say you lack access to this information."
    )
    MEMORY_EPISODIC_RETRIEVED = "[Memory] Retrieved {count} relevant past episode(s)"
    MEMORY_SEMANTIC_LOADED = "[Memory] Injecting semantic memory ({chars} chars)"


class ToolStrings:
    """Strings for tool operations."""

    # Web Search
    WEBSEARCH_CALLED = "Web Search"
    WEBSEARCH_RESULTS = "Web Search Results: {count}"

    # Wikipedia
    WIKI_SEARCH_CALLED = "Wikipedia"
    WIKI_RESULTS = "Wikipedia Results: {count} characters"

    # ArXiv
    ARXIV_SEARCH_CALLED = "ArXiv Search"
    ARXIV_RESULTS = "ArXiv Results: {count} characters"

    # YouTube
    YOUTUBE_CALLED = "YouTube"
    YOUTUBE_TRANSCRIPT_ERROR = "Failed to Get Transcript: {url}"
    ANALYZE_YOUTUBE_ERROR = "Error Analyzing YouTube Video: {url}"

    # Webpage
    WEBPAGE_CONTENT_CALLED = "Web Page"
    WEBPAGE_CONTENT_RESULT = "Webpage Content: {count} characters"

    # Files
    READ_FILE_CALLED = "Read File"
    WRITE_TEXT_FILE_CALLED = "Write File"
    PARSE_AUDIO_CALLED = "Audio File"
    DOWNLOAD_FILE_CALLED = "Download File"
    SET_REMINDER_CALLED = "Setting Reminder"
    LIST_REMINDERS_CALLED = "Listing Reminders"
    CANCEL_REMINDER_CALLED = "Canceling Reminder"
    SCHEDULE_SKILL_CALLED = "Scheduling Skill"
    LIST_SCHEDULES_CALLED = "Listing Schedules"
    CANCEL_SCHEDULE_CALLED = "Canceling Schedule"
    READ_CLIPBOARD_CALLED = "Reading Clipboard"
    WRITE_CLIPBOARD_CALLED = "Copying to Clipboard"

    # Image Analysis
    ANALYZE_IMAGE_CALLED = "Image Analysis"
    ANALYZE_IMAGE_ERROR = "Error Analyzing Image: {file_name}"

    # HTTP Request
    HTTP_REQUEST_CALLED = "HTTP {method}"

    # Python execution
    EXECUTE_PYTHON_CALLED = "Run Python"
    RATE_LIMIT_WAIT = "Rate limited. Waiting {seconds}s before trying again..."
    ASK_ADVISOR_CALLED = "Advisor"


class DesktopToolStrings:
    """Strings for desktop tool operations.

    Each constant holds the display name passed as the first argument to
    logger.tool_call(name, detail). The detail (file path, directory, etc.)
    is passed separately at the call site.
    """

    # PDF Tools
    PDF_EDIT_PAGES = "Editing PDF Pages"
    PDF_MERGE = "Merging PDFs"
    PDF_SPLIT = "Splitting PDF"
    PDF_TO_IMAGES = "Converting PDF to Images"

    # Image Tools
    PROCESS_IMAGE = "Processing Image"
    IMAGES_TO_PDF = "Converting Images to PDF"

    # File Management Tools
    BATCH_RENAME = "Renaming Files"
    ORGANIZE_FILES = "Organizing Files"
    FIND_DUPLICATES = "Finding Duplicates"
    FIND_FILES = "Finding Files"
    MOVE_OR_COPY_FILES = "Moving or Copying Files"
    DELETE_FILES = "Deleting Files"
    CONFIRM_DELETE = "Move {count} to the Recycle Bin?\n{items}"
    CONFIRM_REPLACE_ONE = "Replace this file?"
    CONFIRM_REPLACE = "Replace these {count} files?"
    CONFIRM_PYTHON_REPLACE = "Let Python code written by DeskGenie change files that already exist in this folder? Yes covers the whole folder until the code finishes.\n{folder}\nFirst file: {name}"
    CONFIRM_PYTHON_RUN = "Let Python code written by DeskGenie run this command?\n{command}"
    ITEM_COUNT_ONE = "1 item"
    ITEM_COUNT = "{count} items"
    FOLDER_ITEM = "{path} (folder with {files} files)"
    MORE_ITEMS = "... and {count} more"

    # Document Tools
    CREATE_WORD = "Creating Word Document"
    CREATE_EXCEL = "Creating Excel Workbook"
    WORD_TO_PDF = "Converting Word to PDF"
    OCR_IMAGE = "Extracting Text via OCR"

    # Media Tools
    VIDEO_TO_AUDIO = "Extracting Audio"
    COMPRESS_VIDEO = "Compressing Video"
    GET_MEDIA_INFO = "Media Info"

    # Directory / System Tools
    GET_DIRECTORY = "Get Directory"
    LIST_DIRECTORY = "List Directory"

    # Opening Things
    OPEN_ITEM = "Opening"
    CONFIRM_OPEN_PROGRAM = "Run this program?\n{path}"


class ReminderStrings:
    """Strings for reminders and notifications."""

    CHAT_NAME = "Reminder"
    CHAT_REQUEST = "Remind me on {time}: {text}"
    CHAT_ANSWER = "⏰ {text}"
    NOTIFICATION_TITLE = "Reminder"
    LINE = "{id}: {time} - {text}"


class ScheduleStrings:
    """Strings for scheduled skills."""

    REQUEST = "Run my skill '{skill}'."
    READY = "Your result is ready. Click to open DeskGenie."
    EVERY_DAY = "every day"
    LINE = "{id}: {skill}, {days} at {time}, {next}"
    NEXT = "next on {time}"
    OFF = "switched off in Settings"


class APIStrings:
    """Strings for API operations."""

    # API Identity
    API_TITLE = "DeskGenie API"
    SERVICE_NAME = "DeskGenie"

    # Scheduled tasks
    SCHEDULED_CHAT_NAME = "{time} - {task}"

    # Memory commands
    UNKNOWN_COMMAND = "Unknown command: {command}"

    # Chat
    CHAT_COMPLETED_WITH_TIME = "Chat completed in {minutes}m {seconds}s"
    CHAT_FAILED = "Chat task failed: {error}"
    TASK_NOT_FOUND = "Task not found"
    QUESTION_CLOSED = "This question is no longer open"

    # Settings
    CONFIG_UNREADABLE = "DeskGenie can't read config.json. Fix this first: {error}"
    CONFIG_NOT_WRITTEN = "config.json could not be saved: {error}"
    CONFIG_NOT_OPENED = "config.json could not be opened: {error}"
    CONFIG_NOT_CREATED = "There is no config.json yet. Saving your settings creates it."
    MODEL_UNKNOWN = "There is no model called '{name}' in config.json."
    FOLDER_INCOMPLETE = "Every folder needs both a name and a full path."
    FOLDER_BAD_NAME = "The folder name '{name}' can't start with $."
    FOLDER_DUPLICATE = "The folder name '{name}' is used twice."
    FOLDER_NOT_FOUND = "This folder does not exist: {path}"
    GOOGLE_CLIENT_WRONG = "Paste both the client ID, which ends in .apps.googleusercontent.com, and the client secret."
    ACCOUNT_UNKNOWN = "There is no account called '{name}' in config.json."
    SIGN_IN_FAILED = "You are not signed in to {server}: {error}"
    SIGN_IN_RESTARTED = "You started signing in again."
    SIGN_OUT_FAILED = "You could not be signed out of {server}: {error}"


class BenchmarkStrings:
    """Strings for the model benchmark (benchmarks/run.py)."""

    DESCRIPTION = "Compare models from config.json on DeskGenie tasks. Spends OpenRouter credits."
    HELP_MODELS = "Entries from inference.llms in config.json"
    HELP_GROUP = "Run only this group of tasks"
    HELP_TASKS = "Run only these tasks"
    HELP_BUDGET = "Start no new tasks once this many dollars are spent (default: 1)"
    HELP_LIST = "List the tasks and exit"
    HELP_HISTORY = "Show the results of earlier runs and exit. Combine with the options above to show less"
    LIST_LINE = "{group:<10} {task}"
    BAD_SELECTION = "Nothing to run. Unknown models: {unknown}. Pass --models with any of: {available}"
    NO_PRICE = "OpenRouter lists no price for '{model}', so its cost cannot be estimated. Check its model ID in config.json."
    ESTIMATE = "{tasks} tasks on each of: {models}\nEstimated cost at OpenRouter's advertised price: about ${estimate:.2f} (stops starting tasks at ${budget:.2f})"
    PASS = "PASS"
    FAIL = "FAIL"
    TASK_DONE = "{mark}  {model:<14} {task:<28} {seconds:>5.1f}s"
    SKIPPED_BUDGET = "SKIP  {model:<14} {task} (budget reached)"
    TABLE_HEADER = "\nModel          Correct  Median time  Tool errors  Cost"
    TABLE_ROW = "{model:<14} {score:>7}  {seconds:>10.1f}s  {errors:>11}  ${cost:.4f}"
    SAVED = "\nAnswers saved to {path}"
    NO_HISTORY = "No saved results."
    HISTORY_HEADER = "Run               Commit    Model          Correct  Median time     Cost  Wrong"
    HISTORY_ROW = "{run:<16}  {commit:<8}  {model:<14} {score:>7}  {seconds:>10.1f}s  ${cost:.4f}  {wrong}"
    HISTORY_TASKS_HEADER = "\nTasks that were wrong at least once\nTask                         Model          Correct"
    HISTORY_TASK_ROW = "{task:<28} {model:<14} {score:>7}"
