"""Configuration settings for Desktop AI Agent.

LLM settings, MCP servers, and log level have moved to config.json.
Edit %LOCALAPPDATA%\\DeskGenie\\config.json (or the config.json next to the
exe) to change those values.  See config.json.example for the full schema.

This file now holds only internal engine constants that end-users do not
need to touch: timeouts, retry logic, search limits, etc.
"""

# =============================================================================
# Desktop Agent Configuration
# =============================================================================

SINGLE_INSTANCE_PORT = 41954   # Held while the desktop app runs, so that a second copy does not start
DESKTOP_APP_PORT = 41955       # Preferred port for the desktop app (uncommon to avoid conflicts)

# =============================================================================
# Internal Engine Constants
# =============================================================================

AGENT_TIMEOUT_SECONDS = 180  # 3 minutes max per question
DUE_CHECK_SECONDS = 5  # How late a reminder or a scheduled skill can be
CONFIRMATION_TIMEOUT = 300  # Seconds to wait for the user to answer yes or no; no answer means no

FILES_DIR = "files"
OLLAMA_CONTEXT_TOKENS = 32_768  # The instructions and tools alone need over 6,000. Ollama silently drops what does not fit
MAX_READ_FILE_BYTES = 200_000  # read_file puts the whole file in the prompt

# API Timeouts (in seconds)
FETCH_TIMEOUT = 15
SUBMIT_TIMEOUT = 60
WEBPAGE_TIMEOUT = 30

# MCP servers
MCP_CONNECT_TIMEOUT = 30
MCP_READ_TIMEOUT = 300
MCP_TOOLS_MAX_AGE = 600  # Seconds before a server's tool list is loaded again, in the background
OAUTH_CALLBACK_PORT = 41956  # Users register this address with Google, so changing it breaks their sign-in

WEB_USER_AGENT = "DeskGenie/1.0"  # Some sites, such as Wikipedia, refuse requests without one
# Wikipedia allows 10 API requests a minute without contact details and 200 with them; one wiki_search makes about 11
WIKIPEDIA_USER_AGENT = f"{WEB_USER_AGENT} (https://github.com/hemantvirmani/DeskGenie)"
RATE_LIMIT_WAITS = (10, 20, 30)  # Seconds http_request waits after each HTTP 429, unless the server says how long
MAX_RATE_LIMIT_WAIT = 60  # Give up when the server asks for a longer wait
MAX_TOOL_TEXT_CHARS = 50_000  # Longer pages, PDFs and API responses are cut to protect the prompt

# Display Configuration
QUESTION_PREVIEW_LENGTH = 200  # Characters to show in question preview
ERROR_MESSAGE_LENGTH = 100  # Characters to show in error messages
SEPARATOR_WIDTH = 60  # Width of separator lines

ARXIV_TIMEOUT_SECONDS = 30  # Max wait for ArXiv loader before giving up
WIKI_QUERY_MAX_CHARS = 300  # Wikipedia rejects longer search queries
WIKI_PAGE_MAX_CHARS = 4000  # Max characters returned per Wikipedia page

# Retry Configuration for transient LLM errors (timeouts, rate limits, provider outages)
RETRYABLE_STATUS_CODES = (408, 429, 500, 502, 503, 504, 524, 529)
INITIAL_RETRY_DELAY = 2.0  # seconds
RETRY_BACKOFF_FACTOR = 2.0

# Retry configuration for silent empty LLM responses (longer delays needed)
EMPTY_RESPONSE_RETRY_DELAY = 15.0  # seconds (initial delay before first retry)
EMPTY_RESPONSE_RETRY_BACKOFF = 2.0  # multiplier for subsequent retries

# Agent Step / Recursion Limits
AGENT_RECURSION_LIMIT = 500
# Langfuse observability keys have moved to config.json → observability.langfuse.*

