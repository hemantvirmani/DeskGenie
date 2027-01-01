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


class LLMFactoryMessages:
    """Messages for LLM client factory operations."""

    FALLBACK_ACTIVATING   = "Primary '{primary}' failed — trying fallback '{fallback}'"
    FALLBACK_SUCCESS      = "Fallback '{fallback}' responded successfully"
    FALLBACK_EXHAUSTED    = "All providers exhausted for role '{role}' — returning error"
    PROVIDER_BUILD_FAILED = "Failed to build LLM client for '{name}' (type='{ptype}'): {error}"
    UNKNOWN_PROVIDER_TYPE = "Unknown provider type '{ptype}' for '{name}'. Set inference.llms.{name}.type in config.json to 'openrouter' or 'ollama'."
    OPENROUTER_KEY_MISSING = "No OpenRouter API key for '{name}'. Add it in Settings, or set inference.llms.{name}.apiKey in config.json or the OPENROUTER_API_KEY environment variable"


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
    CONFIG_NOT_FOUND_ANYWHERE = (
        "[CONFIG] config.json not found in default location ({default}) or fallback ({fallback}).\n"
        "         Using built-in defaults. Create config.json to customise settings.\n"
        "         Example file: config.json.example in the DeskGenie folder."
    )

    # Log level
    LOG_LEVEL_INVALID = "[CONFIG] Invalid log level '{level}' in config.json. Using INFO."


class LangfuseMessages:
    """Messages for Langfuse tracking operations."""

    # Installation check
    NOT_INSTALLED = "[INFO] Langfuse not installed. Tracking is disabled. Install with: pip install langfuse"
    
    # Configuration
    TRACKING_ENABLED = "[LANGFUSE] Tracking enabled (project: {project_name}, host: {host})"
    TRACKING_DISABLED = "[LANGFUSE] Tracking disabled. Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to enable."


class UtilityMessages:
    """Messages for utility functions."""
    
    # Content conversion
    CONTENT_DICT_WARNING = "[WARNING] Content was dict without 'text' field, converting to string"


class ToolLogging:
    """Logging strings for tool operations."""

    # Basic utilities
    CURRENT_TIME_CALLED = "Current Time"


class MemoryMessages:
    """Log strings for memory (episodic + semantic) operations."""
    EPISODIC_INDEXED = "[MEMORY] Indexed episode {doc_id}"
    EPISODIC_INDEX_ERROR = "[MEMORY] Failed to index episode: {error}"
    EPISODIC_QUERY_ERROR = "[MEMORY] Episodic query failed: {error}"
    EPISODIC_SKIPPED_ERROR = "[MEMORY] Skipping indexing — answer is an error response"
    EPISODIC_SKIPPED_DISABLED = "[MEMORY] Episodic memory disabled — skipping"
    BACKFILL_COMPLETE = "[MEMORY] Backfill complete: indexed {total} episodes from {chats} chats"
    SEMANTIC_DISTILLED = "[MEMORY] Semantic memory updated ({facts} facts)"
    SEMANTIC_DISTILL_EMPTY = "[MEMORY] Distiller returned empty output — semantic_memory.md unchanged"
    SEMANTIC_DISTILL_ERROR = "[MEMORY] Semantic distillation failed: {error}"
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
    REMINDERS_FAILED = "[SCHEDULER] Could not check the reminders: {error}"
    SCHEDULES_FAILED = "[SCHEDULER] Could not check the scheduled skills: {error}"
    SCHEDULE_FAILED = "[SCHEDULER] Could not run the skill '{skill}': {error}"
