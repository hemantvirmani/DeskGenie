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
    GOOGLE_API_KEY_NOT_FOUND = "GOOGLE_API_KEY Not Found"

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
    RETRY_ATTEMPT = "Retry {attempt}/{max_retries}: Timeout"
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
    CALCULATE_CALLED = "Calculate"
    READ_FILE_CALLED = "Read File"
    PARSE_AUDIO_CALLED = "Audio File"
    DOWNLOAD_FILE_CALLED = "Download File"

    # Image Analysis
    ANALYZE_IMAGE_CALLED = "Image Analysis"
    ANALYZE_IMAGE_ERROR = "Error Analyzing Image: {file_name}"

    # HTTP Request
    HTTP_REQUEST_CALLED = "HTTP {method}"

    # Home File
    HOME_FILE_CALLED = "Home File ({action})"

    # Python execution
    EXECUTE_PYTHON_CALLED = "Run Python"
    CLASSICAL_CIPHER_CALLED = "Classical Cipher"
    WAIT_SECONDS_CALLED = "Wait"
    ASK_ADVISOR_CALLED = "Advisor (Gemini Pro)"


class DesktopToolStrings:
    """Strings for desktop tool operations.

    Each constant holds the display name passed as the first argument to
    logger.tool_call(name, detail). The detail (file path, directory, etc.)
    is passed separately at the call site.
    """

    # PDF Tools
    PDF_EXTRACT_PAGES = "Extracting PDF Pages"
    PDF_DELETE_PAGES = "Deleting PDF Pages"
    PDF_MERGE = "Merging PDFs"
    PDF_SPLIT = "Splitting PDF"
    PDF_TO_IMAGES = "Converting PDF to Images"
    EXTRACT_TEXT_PDF = "Extracting Text from PDF"

    # Image Tools
    PROCESS_IMAGE = "Processing Image"
    BATCH_CONVERT = "Batch Converting Images"
    IMAGES_TO_PDF = "Converting Images to PDF"

    # File Management Tools
    BATCH_RENAME = "Renaming Files"
    ORGANIZE_FILES = "Organizing Files"
    FIND_DUPLICATES = "Finding Duplicates"

    # Document Tools
    WORD_TO_PDF = "Converting Word to PDF"
    OCR_IMAGE = "Extracting Text via OCR"

    # Media Tools
    VIDEO_TO_AUDIO = "Extracting Audio"
    COMPRESS_VIDEO = "Compressing Video"
    GET_MEDIA_INFO = "Media Info"

    # Directory / System Tools
    GET_DIRECTORY = "Get Directory"
    RESOLVING_PATH = "Resolving Path"
    PREFERENCE = "Preference"
    LIST_DIRECTORY = "List Directory"


class APIStrings:
    """Strings for API operations."""

    # API Identity
    API_TITLE = "DeskGenie API"
    SERVICE_NAME = "DeskGenie"

    # Memory commands
    UNKNOWN_COMMAND = "Unknown command: {command}"

    # Chat
    CHAT_COMPLETED_WITH_TIME = "Chat completed in {minutes}m {seconds}s"
    CHAT_FAILED = "Chat task failed: {error}"

