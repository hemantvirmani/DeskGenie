"""Centralized log strings for Desktop AI Agent.

This module contains all informational and diagnostic log messages
used throughout the application. These messages are used with print()
statements and logger instances to provide consistent, professional
messaging to users and developers.

Benefits of centralizing log strings:
- Consistent messaging across the application
- Easy maintenance and updates
- Professional, well-formatted messages
- Potential for future localization
- Easier testing and validation
"""


class LogSeparators:
    """Visual separator strings for log output."""
    
    HEADER = '=' * 60
    SECTION = '-' * 74
    SUBSECTION = '-' * 50


class CLIMessages:
    """Messages for command-line interface operations."""
    
    # Query execution
    QUERY_HEADER = f"\n{LogSeparators.HEADER}"
    QUERY_PREFIX = "Query: {query}"
    QUERY_SEPARATOR = f"\n{LogSeparators.HEADER}\n"
    
    # Execution timing
    COMPLETED_IN = "Completed in {minutes}m {seconds}s"
    RESPONSE_PREFIX = "Response: {result}"
    RESPONSE_SEPARATOR = f"\n{LogSeparators.HEADER}\n{LogSeparators.HEADER}\n"
    
    # Startup messages
    SECTION_SEPARATOR = f"\n{LogSeparators.SECTION}\n"
    LAUNCHING_UI = "Launching Web UI..."
    BACKEND_API = "  Backend API: http://localhost:8000"
    FRONTEND_PRODUCTION = "  Frontend:    http://localhost:8000 (production) or http://localhost:5173 (dev)"
    DEV_INSTRUCTIONS = "\nFor development, run 'cd frontend && npm run dev' in a separate terminal."
    
    # Error messages
    ERROR_PREFIX = "Error: {error}"


class APIMessages:
    """Messages for API server operations."""
    
    # Server lifecycle
    SERVER_STARTING = "[API] Server starting..."
    SERVER_SHUTTING_DOWN = "[API] Server shutting down, cancelling background tasks..."
    SHUTDOWN_COMPLETE = "[API] Shutdown complete."


class LangGraphMessages:
    """Messages for LangGraph agent operations."""
    
    # API configuration
    GOOGLE_API_KEY_NOT_FOUND = "GOOGLE_DESKGENIE_KEY environment variable not set"
    
    # Retry logic
    RETRY_ATTEMPT = "Retry attempt {attempt}/{max_retries}..."
    RETRY_WAITING = "Waiting {delay} seconds before retry..."
    RETRIES_EXHAUSTED = "All {max_retries} retry attempts exhausted"
    
    # LLM invocation
    LLM_INVOCATION_FAILED = "LLM invocation failed: {error}"
    LLM_INVOCATION_FAILED_RETRIES = "LLM invocation failed after retries: {error}"
    
    # Execution limits
    MAX_STEPS_REACHED = "Maximum step limit (40) reached"
    FILE_REFERENCE = "Processing file: {file_name}"
    NULL_ANSWER_WARNING = "Agent returned null answer, returning NO_ANSWER"
    AGENT_INVOCATION_FAILED = "Agent invocation failed: {error}"


class ReactMessages:
    """Messages for ReAct LangGraph agent operations."""
    
    # Execution
    NO_MESSAGES_WARNING = "No messages in state, returning NO_ANSWER"
    NULL_ANSWER_WARNING = "Agent returned null answer, returning NO_ANSWER"
    
    # Retry logic
    RETRY_ATTEMPT = "Retry attempt {attempt}/{max_retries}..."
    RETRY_WAITING = "Waiting {delay} seconds before retry..."
    RETRIES_EXHAUSTED = "All {max_retries} retry attempts exhausted"
    
    # Errors
    AGENT_INVOCATION_FAILED_RETRIES = "Agent failed after retries: {error}"
    AGENT_INVOCATION_FAILED = "Agent invocation failed: {error}"


class LLMFactoryMessages:
    """Messages for LLM client factory operations."""

    FALLBACK_ACTIVATING   = "Primary '{primary}' failed — trying fallback '{fallback}'"
    FALLBACK_SUCCESS      = "Fallback '{fallback}' responded successfully"
    FALLBACK_EXHAUSTED    = "All providers exhausted for role '{role}' — returning error"
    PROVIDER_BUILD_FAILED = "Failed to build LLM client for '{name}' (type='{ptype}'): {error}"
    UNKNOWN_PROVIDER_TYPE = "Unknown provider type '{ptype}' for '{name}'"
    OPENROUTER_KEY_MISSING = "No OpenRouter API key for '{name}'. Set inference.llms.{name}.apiKey in config.json or the OPENROUTER_API_KEY environment variable"


class ConfigMessages:
    """Messages for configuration operations."""

    # Config loading
    CONFIG_PARSE_ERROR = "[WARNING] Invalid JSON in config.json: {error}. Using default settings."
    CONFIG_READ_ERROR = "[WARNING] Could not read config.json: {error}. Using default settings."
    CONFIG_PATH_INFO = "  Config location: {path}"

    # Two-path fallback loader
    CONFIG_NOT_FOUND_DEFAULT = (
        "[CONFIG] config.json not found at default location: {path}\n"
        "         Falling back to: {fallback}"
    )
    CONFIG_LOADED_FALLBACK = "[CONFIG] Loaded config.json from fallback location: {path}"
    CONFIG_LOADED = "[CONFIG] Loaded config.json from: {path}"
    CONFIG_NOT_FOUND_ANYWHERE = (
        "[CONFIG] config.json not found in default location ({default}) or fallback ({fallback}).\n"
        "         Using built-in defaults. Create config.json to customise settings.\n"
        "         Example file: config.json.example in the DeskGenie folder."
    )

    # LLM config warnings
    LLM_API_KEY_MISSING = (
        "[CONFIG] Warning: API key for provider '{provider}' is empty in config.json.\n"
        "         LLM calls will fail. Set llm.providers.{provider}.apiKey in config.json."
    )
    LLM_UNKNOWN_PROVIDER = "[CONFIG] Unknown LLM provider '{provider}'. Falling back to 'google'."

    # Log level
    LOG_LEVEL_INVALID = "[CONFIG] Invalid log level '{level}' in config.json. Using INFO."


class LangfuseMessages:
    """Messages for Langfuse tracking operations."""

    # Installation check
    NOT_INSTALLED = "[INFO] Langfuse not installed. Tracking is disabled. Install with: pip install langfuse"
    
    # Configuration
    TRACKING_ENABLED = "[LANGFUSE] Tracking enabled (project: {project_name}, host: {host})"
    TRACKING_DISABLED = "[LANGFUSE] Tracking disabled. Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to enable."


class ResultFormatterMessages:
    """Messages for result formatter operations."""
    
    # Note: These are handled via colorama formatting, not direct strings
    # The actual messages are generated dynamically in the formatter


class UtilityMessages:
    """Messages for utility functions."""
    
    # Retry logic
    RETRY_FAILED = "[RETRY] Attempt {attempt}/{max_retries} failed: {error}"
    RETRY_WAITING = "[RETRY] Retrying in {delay:.1f} seconds..."
    RETRY_EXHAUSTED = "[RETRY] All {max_retries} retries exhausted"
    
    # Content conversion
    CONTENT_DICT_WARNING = "[WARNING] Content was dict without 'text' field, converting to string"


class AgentLogging:
    """Logging strings for agent operations."""

    # Separators
    LINE_SEPARATOR = "=" * 60

    # Initialization
    ERROR_INSTANTIATING_AGENT = "Error instantiating agent: {error}"
    GOOGLE_API_KEY_NOT_FOUND = "GOOGLE_API_KEY not found - analyze_youtube_video will fail"

    # LangGraph Agent
    LANGGRAPH_STARTING = "LangGraph Agent starting - Question: {question}"
    LANGGRAPH_FILE = "File: {file_name}"
    LANGGRAPH_REQUESTING_TOOLS = "Agent requesting {count} tool(s): {tools}"
    LANGGRAPH_MAX_STEPS = "Max steps (40) reached, forcing termination"
    LANGGRAPH_RECURSION_LIMIT = "Recursion limit reached, agent could not resolve the question"
    LANGGRAPH_NULL_ANSWER = "Agent completed but returned None as answer"

    # ReAct Agent
    REACT_STARTING = "ReAct Agent starting - Question: {question}"
    REACT_NO_MESSAGES = "Agent completed but returned no messages"
    REACT_NULL_ANSWER = "Agent completed but returned None as answer"

    # LLM Calls
    STEP_CALLING_LLM = "Step {step}: Calling LLM with {count} messages"
    RETRY_ATTEMPT = "Attempt {attempt}/{max_retries} failed with 504 DEADLINE_EXCEEDED"
    RETRY_WAITING = "Retrying in {delay:.1f} seconds..."
    RETRIES_EXHAUSTED = "All {max_retries} retries exhausted for 504 error"
    LLM_INVOCATION_FAILED_RETRIES = "LLM invocation failed after retries: {error}"
    LLM_INVOCATION_FAILED = "LLM invocation failed: {error}"
    AGENT_INVOCATION_FAILED_RETRIES = "Agent invocation failed after retries: {error}"
    AGENT_INVOCATION_FAILED = "Agent invocation failed: {error}"

    # Results
    FINAL_ANSWER = "Final answer: {answer}"


class ToolLogging:
    """Logging strings for tool operations."""

    # Basic utilities
    CALCULATE_CALLED = "Calculate"
    STRING_REVERSE_CALLED = "String Reverse"
    CURRENT_TIME_CALLED = "Current Time"

    # Web Search
    WEBSEARCH_CALLED = "websearch called: {query}"
    WEBSEARCH_RESULTS = "websearch results: {count}"

    # Wikipedia
    WIKI_SEARCH_CALLED = "wiki_search called: {query}"
    WIKI_RESULTS = "wiki_results: {count} characters"

    # ArXiv
    ARXIV_SEARCH_CALLED = "arvix_search called: {query}"
    ARXIV_RESULTS = "arvix_results: {count} characters"

    # YouTube
    YOUTUBE_CALLED = "youtube_tool called: {url}"

    # Webpage
    WEBPAGE_CONTENT_CALLED = "get_webpage_content called: with url {url}"
    WEBPAGE_CONTENT_RESULT = "webpage_content: {count} characters"

    # Files
    READ_FILE_CALLED = "read_file called: with file {file_name}"
    PARSE_AUDIO_CALLED = "parse_audio_file called: with file {file_name}"
    DOWNLOAD_FILE_CALLED = "download_file called: {url} -> {file_name}"

    # Image Analysis
    ANALYZE_IMAGE_CALLED = "analyze_image called: {file_name} with question: {question}"
    ANALYZE_IMAGE_ERROR = "Error analyzing image {file_name}: {error}"

    # HTTP Request
    HTTP_REQUEST_CALLED = "http_request called: {method} {url}"

    # Home File
    HOME_FILE_CALLED = "home_file called: {action} {filename}"

    # Python execution
    EXECUTE_PYTHON_CALLED = "execute_python called ({length} chars)"


class DesktopToolLogging:
    """Logging strings for desktop tool operations."""

    # PDF Tools
    PDF_EXTRACT_PAGES = "pdf_extract_pages: {input_pdf} -> {output_pdf}, pages: {page_range}"
    PDF_DELETE_PAGES = "pdf_delete_pages: {input_pdf} -> {output_pdf}, delete pages: {page_range}"
    PDF_MERGE = "pdf_merge: {pdf_files} -> {output_pdf}"
    PDF_SPLIT = "pdf_split: {input_pdf} -> {output_dir}, {pages_per_split} pages each"
    PDF_TO_IMAGES = "pdf_to_images: {input_pdf} -> {output_dir}"
    EXTRACT_TEXT_PDF = "extract_text_from_pdf: {input_pdf}"

    # Image Tools
    PROCESS_IMAGE = "process_image: {operation} {input_image} -> {output_image}"
    BATCH_CONVERT = "batch_convert_images: {input_dir} -> {output_dir}"

    # File Management Tools
    BATCH_RENAME = "batch_rename_files: {directory}, pattern: {pattern} -> {replacement}"
    ORGANIZE_FILES = "organize_files_by_type: {source_dir}, by: {organize_by}"
    FIND_DUPLICATES = "find_duplicate_files: {directory}, by_content: {by_content}"

    # Document Tools
    WORD_TO_PDF = "word_to_pdf: {input_docx} -> {output_pdf}"
    OCR_IMAGE = "ocr_image: {input_image}"

    # Media Tools
    VIDEO_TO_AUDIO = "video_to_audio: {input_video} -> {output_audio}"
    COMPRESS_VIDEO = "compress_video: {input_video} -> {output_video}, target: {target_size_mb}MB"
    GET_MEDIA_INFO = "get_media_info: {file_path}"


class MemoryMessages:
    """Log strings for memory (episodic + semantic) operations."""
    CHROMADB_INIT_ERROR = "[MEMORY] ChromaDB init failed: {error}"
    EPISODIC_INDEXED = "[MEMORY] Indexed episode {doc_id}"
    EPISODIC_INDEX_ERROR = "[MEMORY] Failed to index episode: {error}"
    EPISODIC_QUERY_ERROR = "[MEMORY] Episodic query failed: {error}"
    EPISODIC_SKIPPED_ERROR = "[MEMORY] Skipping indexing — answer is an error response"
    EPISODIC_SKIPPED_DISABLED = "[MEMORY] Episodic memory disabled — skipping"
    BACKFILL_COMPLETE = "[MEMORY] Backfill complete: indexed {total} episodes from {chats} chats"
    SEMANTIC_DISTILLED = "[MEMORY] Semantic memory updated ({facts} facts)"
    SEMANTIC_DISTILL_EMPTY = "[MEMORY] Distiller returned empty output — semantic_memory.md unchanged"
    SEMANTIC_DISTILL_ERROR = "[MEMORY] Semantic distillation failed: {error}"
    SEMANTIC_DISTILL_TIMER = "[MEMORY] Distillation triggered by interval timer ({elapsed:.0f}s elapsed)"
    SEMANTIC_DISTILL_NO_NEW = "[MEMORY] No new episodes since last distillation — skipping"
    SEMANTIC_SKIPPED_DISABLED = "[MEMORY] Semantic memory disabled — skipping"
    EPISODIC_PRUNED = "[MEMORY] Pruned {count} old episode(s) — collection within limit"
    EPISODIC_CLEARED = "[MEMORY] Episodic collection cleared ({count} episode(s) deleted)"
    SEMANTIC_CLEARED = "[MEMORY] semantic_memory.md deleted"
    SEMANTIC_CLEAR_ALREADY_EMPTY = "[MEMORY] semantic_memory.md did not exist — nothing to clear"
    MEMORY_CLEARED = "[MEMORY] All memory cleared ({count} episode(s) deleted, semantic facts reset)"


class SchedulerMessages:
    """Log strings for the APScheduler-backed job runner."""
    JOB_REGISTERED = "[SCHEDULER] Registered job '{job_id}' (trigger: {trigger})"
    UNKNOWN_ACTION = "[SCHEDULER] Unknown action '{action}' for job '{job_id}' — skipping"
    UNKNOWN_TRIGGER = "[SCHEDULER] Unknown trigger '{trigger}' for job '{job_id}' — skipping"
    STARTED = "[SCHEDULER] Started with {count} job(s)"
    STOPPED = "[SCHEDULER] Stopped"
    TASK_FILE_MISSING_KEY = "[SCHEDULER] Job '{job_id}' has action 'run_task_file' but no 'taskFile' key — skipping"
    TASK_FILE_NOT_FOUND = "[SCHEDULER] Task file not found: {path}"
    TASK_FILE_EMPTY = "[SCHEDULER] Task file has no runnable steps: {path}"
    TASK_FILE_RUNNING = "[SCHEDULER] Running task file: {path}"
    TASK_FILE_DONE = "[SCHEDULER] Task file completed: {path}"
    TASK_FILE_STEP_FAILED = "[SCHEDULER] Task file step failed: '{step}' — {error}"
    TASK_FILE_DONE_WITH_ERRORS = "[SCHEDULER] Task file finished with {failed} of {total} step(s) failed: {path}"


class APILogging:
    """Logging strings for API operations."""

    # Chat
    CHAT_COMPLETED_WITH_TIME = "Chat completed in {minutes}m {seconds}s"
    CHAT_FAILED = "Chat task failed: {error}"

