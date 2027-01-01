"""Centralized error strings for Desktop AI Agent.

This module contains all error messages returned by agents and tools.
Separating errors from success messages allows for:
- Easier error tracking and monitoring
- Consistent error message formatting
- Potential future localization of error messages
"""


class AgentErrors:
    """Error strings for agent operations."""

    NO_ANSWER = "Error: No answer generated"
    MAX_ITERATIONS = "Error: Maximum iteration limit reached"
    AGENT_FAILED = "Error: Agent failed - {error}"
    AGENT_FAILED_RETRIES = "Error: Agent failed after {max_retries} retries - {error}"
    GENERIC = "Error: {error}"


class ToolErrors:
    """Error strings for tool operations."""

    # Time
    TIME_FETCH = "Error fetching time for timezone '{timezone}': {error}"

    # Web Search
    SEARCH_NO_RESULTS = "No results found. Try search with a different query."
    SEARCH_FAILED = "Search error (try again): {error}"

    # Wikipedia
    WIKI_SEARCH = "Error performing wikipedia search: {error}. try again."

    # ArXiv
    ARXIV_SEARCH = "Error performing arxiv search: {error}. try again."

    # Webpage
    WEBPAGE_FETCH = "get_webpage_content failed: {error}"

    # Excel
    EXCEL_READ = "Error: Failed to read Excel file. {data}"
    EXCEL_READ_REASON = "Error: Failed to read the Excel file. Reason: {error}"

    # Python Script
    PYTHON_READ = "Error: Failed to read Python script. {data}"
    PYTHON_READ_REASON = "Error: Failed to read the Python script. Reason: {error}"

    # Download File
    DOWNLOAD_FILE_FAILED = "Error: Failed to download file from {url}: {error}"
    DOWNLOAD_FILE_TRAVERSAL = "Error: path traversal not allowed in file_name"

    # Reminders
    REMINDER_BAD_TIME = "Error: Could not read the time '{time}'. Use YYYY-MM-DD HH:MM or HH:MM (24-hour)."
    REMINDER_PAST = "Error: {time} has passed. It is now {now}."
    REMINDER_NO_TIME = "Error: Say when, with either date_time or in_minutes."
    SCHEDULE_NO_SKILL = "Error: There is no skill called '{skill}'. Saved skills: {skills}. Save it as a skill first."
    SCHEDULE_BAD_TIME = "Error: Could not read the time '{time}'. Use HH:MM (24-hour)."
    SCHEDULE_NOT_FOUND = "Error: There is no schedule with ID '{id}'. Use list_schedules to find it."
    REMINDER_NOT_FOUND = "Error: There is no reminder with ID '{id}'. Use list_reminders to find it."

    # Clipboard
    CLIPBOARD_FAILED = "Error: Could not use the clipboard: {error}"
    CLIPBOARD_BUSY = "another program is using it. Try again"
    CLIPBOARD_PRIVATE = "a password manager marked what the user copied as private, so it was not read. Do not read it another way"

    # Python execution
    EXECUTE_PYTHON_TIMEOUT = "execute_python: code timed out after {timeout}s"
    EXECUTE_PYTHON_FAILED = "execute_python error: {error}"
    PYTHON_MUST_NOT_DELETE = "Python code cannot delete the user's files. Use delete_files, which asks the user: {target}"
    PYTHON_DECLINED = "The user did not approve this, so it was not done. Do not do it another way: {target}"
    PYTHON_NOBODY_TO_ASK = "This needs the user's approval and nobody is there to give it. Do not do it another way. Save files under a new name: {target}"

    # MCP servers
    MCP_TOOL_FAILED = "Error: {error}"
    MCP_DECLINED = "The user did not approve this, so it was not done. Do not do it another way."
    MCP_NOBODY_TO_ASK = "Error: This was not done, because it needs the user's approval and nobody is there to give it. Do not do it another way."
    MCP_FORM_UNSUPPORTED = "Error: This was not done, because the server asked for details that DeskGenie cannot ask the user for."
    MCP_SIGN_IN_DECLINED = "The user chose not to sign in to {server}, so this was not done."
    MCP_SIGN_IN_NOBODY_TO_ASK = "The user is not signed in to {server}, and nobody is there to sign in. They can sign in under Settings, or by asking about {server} in the chat."
    MCP_SIGN_IN_NO_ACCESS = "{server} did not give access. Sign in again, and if the page shows checkboxes, tick all of them."
    MCP_SIGN_IN_BUSY = "another sign-in is waiting in your browser. Finish that one first."
    MCP_CONTENT_NOT_SHOWN = "[{type} content, which cannot be shown here]"
    MCP_RESULT_CUT = "\n\n[Cut at {limit} of {total} characters. Ask for less, for example fewer items.]"

    # HTTP Request
    HTTP_REQUEST_FAILED = "http_request failed ({method} {url}): {error}"
    HTTP_REQUEST_BAD_JSON = "http_request: invalid JSON for {param}: {error}"

    # PDF and Word
    DOCUMENT_READ = "Error: Failed to read {ext} file. Reason: {error}"

    # Write Text File
    WRITE_FILE_FULL_PATH = "Error: The file must have a full path, not '{path}'. Use get_directory to find the folder."
    WRITE_FILE_CONFIG = "Error: DeskGenie's own config.json cannot be changed."
    WRITE_FILE_FAILED = "Error: Failed to write {path}. Reason: {error}"

    # Audio
    AUDIO_READ = "Error: Failed to read audio file. {data}"
    AUDIO_API = "Error: Could not request results from Google Web Speech API; {error}"
    AUDIO_FFMPEG = "Error: Failed to process audio. Reason: {error}. Ensure ffmpeg is installed and in your system's PATH."
    AUDIO_PARSE = "Error: Failed to parse the audio file. Reason: {error}"

    # Image/Video Analysis
    LLM_EMPTY_RESPONSE = "The model returned no text (its output token limit may be too low)"
    IMAGE_READ = "Error: Failed to read image file. {image_data}"
    FILE_NOT_FOUND = "File not found: {path}"
    FILE_TOO_LARGE = "Error: {path} is too large to read whole ({size_kb} KB, limit {limit_kb} KB). Use execute_python to read or summarize only what you need."
    CONFIG_FILE_PRIVATE = "DeskGenie's own config.json holds API keys and cannot be read."
    SIGN_INS_PRIVATE = "DeskGenie's saved sign-ins cannot be read."
    IMAGE_TYPE_UNSUPPORTED = "Only these image types are supported: {types}. Convert other image formats first."


class DesktopToolErrors:
    """Error strings for desktop tool operations."""

    PDF_EDIT_OPERATION = "Error: Unknown operation '{operation}'. Use 'extract' or 'delete'."

    # PDF Operations
    PDF_INVALID_PAGE_RANGE = "Error: Invalid page range '{page_range}'. Total pages: {total_pages}"
    PDF_EXTRACT = "Error extracting PDF pages: {error}"
    PDF_DELETE = "Error deleting PDF pages: {error}"
    PDF_DELETE_ALL = "Error: Cannot delete all pages from PDF"
    PDF_FILE_NOT_FOUND = "Error: File not found: {pdf_path}"
    PDF_MERGE = "Error merging PDFs: {error}"
    PDF_SPLIT = "Error splitting PDF: {error}"
    PDF_TO_IMAGES = "Error converting PDF to images: {error}"
    PDF_TEXT_EXTRACT = "Error extracting text from PDF: {error}"

    # Image Operations
    IMAGE_CONVERT = "Error converting image: {error}"
    IMAGE_RESIZE_NO_DIMENSIONS = "Error: Must specify at least width or height"
    IMAGE_RESIZE = "Error resizing image: {error}"
    IMAGE_COMPRESS = "Error compressing image: {error}"

    # Batch Operations
    BATCH_CONVERT = "Error in batch conversion: {error}"
    BATCH_RENAME_NO_MATCH = "No files matched pattern '{pattern}'"
    BATCH_RENAME = "Error in batch rename: {error}"

    # Moving, copying and deleting files
    NOT_A_FULL_PATH = "Error: '{path}' is not a full path. Use get_directory to find the folder."
    PATH_NOT_FOUND = "Error: Nothing was changed, because '{path}' was not found."
    PATH_PROTECTED = "Error: Nothing was changed, because '{path}' is a whole drive or holds DeskGenie's own settings."
    NO_RECYCLE_BIN = "Windows has no Recycle Bin for this drive, so deleting would be permanent. It was left in place"
    FILE_IN_USE = "It is open in another program"
    RECYCLE_STOPPED = "Windows stopped before finishing"
    DELETED_FOR_GOOD = "Windows deleted it permanently instead of moving it to the Recycle Bin"
    DELETE_DECLINED = "The user did not approve, so nothing was deleted. Do not delete it another way."
    DELETE_NOBODY_TO_ASK = "Error: Nothing was deleted, because deleting needs the user's approval and nobody is there to give it. Do not delete it another way."
    DELETE_FAILED = "Error: Could not move {count} to the Recycle Bin:\n{items}"

    # Replacing files
    REPLACE_DECLINED = "The user did not approve replacing these files, so nothing was saved. Do not replace them another way. Offer to save under another name.\n{items}"
    REPLACE_NOBODY_TO_ASK = "Error: Nothing was saved, because these files already exist and nobody is there to approve replacing them. Do not replace them another way. Save under another name.\n{items}"

    # Opening files, apps and links
    OPEN_NOT_FOUND = "Error: '{target}' was not found. Use find_files to look for it."
    OPEN_NO_APP = "Error: No installed app is called '{target}'."
    OPEN_SEVERAL_APPS = "Nothing was opened, because several apps match '{target}'. Call again with the exact name of the right one:\n{names}"
    OPEN_DECLINED = "The user did not approve running this program, so it was not opened. Do not run it another way."
    OPEN_NOBODY_TO_ASK = "Error: Running a program needs the user's approval and nobody is there to give it. Do not run it another way."
    OPEN_FAILED = "Error: Could not open '{target}': {error}"

    # File Operations
    FILE_ORGANIZE = "Error organizing files: {error}"
    FILE_DUPLICATES = "Error finding duplicates: {error}"

    # Document Operations
    CREATE_FAILED = "Error: Could not create '{path}': {error}"
    CREATE_NO_SHEETS = "Error: Give at least one sheet with rows."
    DOCX_TO_PDF = "Error converting Word to PDF: {error}"

    # OCR
    OCR_NOT_INSTALLED = "Error: Tesseract OCR is not installed. Install with: pip install pytesseract and install Tesseract-OCR"
    OCR_FAILED = "Error performing OCR: {error}"

    # Video/Audio Operations
    VIDEO_NO_AUDIO = "Error: Video '{input_video}' has no audio track"
    AUDIO_EXTRACT = "Error extracting audio: {error}"
    VIDEO_COMPRESS = "Error compressing video: {error}"
    MEDIA_INFO = "Error getting media info: {error}"
