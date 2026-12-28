import base64
import concurrent.futures
import pytz
import datetime
from ddgs import DDGS
from bs4 import BeautifulSoup
import requests
import re
import io
import os
import time
from app import config

import arxiv
import wikipedia
from youtube_transcript_api import YouTubeTranscriptApi
from pytube import extract
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from utils.data_dir import get_config_path
from utils.langfuse_tracking import track_tool_call
from utils.log_streamer import log_tool_call, get_global_logger
from utils.utils import extract_text_from_content
from resources.ui_strings import ToolStrings as S
from resources.log_strings import ToolLogging as L
from resources.state_strings import ToolReturns as TR
from resources.error_strings import ToolErrors as TE

import json
import subprocess
import sys
import pandas as pd
import speech_recognition as sr
from pydub import AudioSegment
from pypdf import PdfReader
from io import BytesIO
from markdownify import markdownify as md
from typing import Optional, Tuple, Union
from urllib.parse import urlparse

wikipedia.set_user_agent(config.WIKIPEDIA_USER_AGENT)

# ============================================================================
# Helper Functions (must be defined before tools that use them)
# ============================================================================

def _user_agent_for(url: str) -> str:
    """Return the User-Agent for a URL. Only Wikipedia gets the contact address."""
    host = urlparse(url).hostname or ""
    is_wikipedia = host == "wikipedia.org" or host.endswith(".wikipedia.org")
    return config.WIKIPEDIA_USER_AGENT if is_wikipedia else config.WEB_USER_AGENT


def _sanitize_file_path(file_name: str) -> tuple:
    """
    Sanitize file name to prevent path traversal attacks.

    Args:
        file_name: The file name to sanitize

    Returns:
        tuple: (is_valid: bool, sanitized_name_or_error: str)
    """
    # Check for path traversal attempts
    if '..' in file_name or file_name.startswith('/') or file_name.startswith('\\'):
        return False, "Invalid file name: path traversal not allowed"

    # Check for absolute paths (Windows and Unix)
    if os.path.isabs(file_name):
        return False, "Invalid file name: absolute paths not allowed"

    # Normalize the path and ensure it doesn't escape the files directory
    normalized = os.path.normpath(file_name)
    if normalized.startswith('..') or os.path.isabs(normalized):
        return False, "Invalid file name: path traversal detected"

    return True, normalized

def _get_file_content(file_name: str, mode: str = 'binary'):
    """
    Helper function to get file content from local filesystem or remote URL.

    Args:
        file_name: The file name (without 'files/' prefix)
        mode: 'binary' for bytes, 'text' for string

    Returns:
        tuple: (success: bool, data: bytes/str or error_message: str)
    """
    # Sanitize file name first
    is_valid, result = _sanitize_file_path(file_name)
    if not is_valid:
        return False, result

    file_name = result  # Use sanitized name
    file_path = f"files/{file_name}"

    # Read local file
    if os.path.exists(file_path):
        try:
            if mode == 'binary':
                with open(file_path, 'rb') as f:
                    return True, f.read()
            else:  # text mode
                with open(file_path, 'r') as f:
                    return True, f.read()
        except Exception as e:
            return False, f"Error reading local file: {e}"
    else:
        return False, f"File not found: {file_path}"

def _read_user_file(file_name: str, mode: str = 'binary') -> Tuple[bool, Union[bytes, str]]:
    """Read a full path directly; any other name is looked up in the files folder."""
    path = os.path.expanduser(file_name)
    if not os.path.isabs(path):
        return _get_file_content(file_name, mode)
    if not os.path.isfile(path):
        return False, TE.FILE_NOT_FOUND.format(path=path)
    if os.path.exists(get_config_path()) and os.path.samefile(path, get_config_path()):
        return False, TE.CONFIG_FILE_PRIVATE
    if mode == 'binary':
        with open(path, 'rb') as f:
            return True, f.read()
    with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
        return True, f.read()

def _ask_role_llm(role: str, content: Union[str, list], system: Optional[str] = None) -> str:
    """Send one message to a role's primary LLM, without tools, and return its text."""
    from agents.llm_factory import build_chat_model
    from utils.user_config import get_model_config, get_role_config

    role_cfg = get_role_config(role)
    llm_name = role_cfg["primary"]
    llm = build_chat_model(
        llm_name,
        temperature=role_cfg.get("temperature", 0.0),
        max_tokens=get_model_config(llm_name).get("maxOutputTokens"),
    )
    messages = [SystemMessage(content=system)] if system else []
    messages.append(HumanMessage(content=content))
    text = extract_text_from_content(llm.invoke(messages).content)
    if not text.strip():
        raise ValueError(TE.LLM_EMPTY_RESPONSE)
    return text

_IMAGE_MIME_TYPES = {
    'png': 'image/png',
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'gif': 'image/gif',
    'webp': 'image/webp',
    'bmp': 'image/bmp'
}

def _get_mime_type(file_name: str) -> str:
    """Helper function to determine MIME type from file extension."""
    ext = file_name.lower().split('.')[-1]
    return _IMAGE_MIME_TYPES.get(ext, 'image/png')

def _read_image_at_path(path: str) -> Tuple[bool, Union[bytes, str]]:
    """Read an image from a full path. Other file types are refused, since the content is sent to the vision LLM."""
    if os.path.splitext(path)[1].lower().lstrip('.') not in _IMAGE_MIME_TYPES:
        return False, TE.IMAGE_TYPE_UNSUPPORTED.format(types=", ".join(_IMAGE_MIME_TYPES))
    return _read_user_file(path)

# ============================================================================
# Tools
# ============================================================================

@tool
@track_tool_call("calculate")
@log_tool_call(L.CALCULATE_CALLED)
def calculate(operation: str, a: float, b: float) -> str:
    """Perform a basic math operation on two numbers.

    Args:
        operation: The operation to perform — 'add', 'subtract', 'multiply', 'divide', 'power', 'modulus'
        a: first number
        b: second number
    """
    if operation == "add":
        return str(a + b)
    elif operation == "subtract":
        return str(a - b)
    elif operation == "multiply":
        return str(a * b)
    elif operation == "divide":
        if b == 0:
            return TE.DIVIDE_BY_ZERO
        return str(a / b)
    elif operation == "power":
        return str(a ** b)
    elif operation == "modulus":
        return str(int(a) % int(b))
    return f"Unknown operation: {operation}. Valid: add, subtract, multiply, divide, power, modulus"

@tool
@track_tool_call("string_reverse")
@log_tool_call(L.STRING_REVERSE_CALLED)
def string_reverse(input_string: str) -> str:
    """
    Reverses the input string. Useful whenever a string seems to be non-sensical or
    contains a lot of gibberish. This function can be used to reverse the string
    and check if it makes more sense when reversed.

    Args:
        input_string (str): The string to reverse.

    Returns:
        str: The reversed string.
    """
    return input_string[::-1]


@tool
@track_tool_call("get_current_time_in_timezone")
@log_tool_call(L.CURRENT_TIME_CALLED)
def get_current_time_in_timezone(timezone: str) -> str:
    """A tool that fetches the current local time in a specified timezone.
    Args:
        timezone: A string representing a valid timezone (e.g., 'America/New_York').
    """
    try:
        # Create timezone object
        tz = pytz.timezone(timezone)
        # Get current time in that timezone
        local_time = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")
        return TR.TIME_RESULT.format(timezone=timezone, local_time=local_time)
    except Exception as e:
        return TE.TIME_FETCH.format(timezone=timezone, error=str(e))

@tool
@track_tool_call("websearch")
@log_tool_call(S.WEBSEARCH_CALLED)
def websearch(query: str) -> str:
    """This tool will search the web using DuckDuckGo.

    Args:
        query: The search query.
    """

    try:
        with DDGS() as ddgs:
            from utils.user_config import get_search_config
            results = ddgs.text(query, max_results=get_search_config().get("webMaxResults", 8))
            if results:
                return "\n\n".join([f"Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}" for r in results])
            return TE.SEARCH_NO_RESULTS
    except Exception as e:
        return TE.SEARCH_FAILED.format(error=str(e))

@tool
@track_tool_call("wiki_search")
@log_tool_call(S.WIKI_SEARCH_CALLED)
def wiki_search(query: str) -> str:
    """Search Wikipedia for a query and return maximum 3 results.

    Args:
        query: The search query."""
    try:
        from utils.user_config import get_search_config
        titles = wikipedia.search(query[:config.WIKI_QUERY_MAX_CHARS], results=get_search_config().get("wikiMaxDocs", 5))
        pages = []
        for title in titles:
            try:
                pages.append(wikipedia.page(title=title, auto_suggest=False))
            except (wikipedia.exceptions.PageError, wikipedia.exceptions.DisambiguationError):
                continue
        formatted_search_docs = "\n\n---\n\n".join(
            [
                f'<Document source="{page.url}" page=""/>\n{page.content[:config.WIKI_PAGE_MAX_CHARS]}\n</Document>'
                for page in pages
            ])
        return {TR.WIKI_RESULTS: formatted_search_docs}
    except Exception as e:
        return TE.WIKI_SEARCH.format(error=e)

def _build_arxiv_search(query: str, max_docs: int) -> arxiv.Search:
    """Look papers up by ID when the query is only arXiv IDs, otherwise search by text."""
    terms = query.split()
    if terms and all(re.fullmatch(r"(\d{4}\.\d{4,5}|[a-z-]+/\d{7})(v\d+)?", term) for term in terms):
        return arxiv.Search(id_list=terms, max_results=max_docs)
    # ":" and "-" are operators in arXiv query syntax
    return arxiv.Search(query=query.replace(":", "").replace("-", ""), max_results=max_docs)

@tool
@track_tool_call("arvix_search")
@log_tool_call(S.ARXIV_SEARCH_CALLED)
def arvix_search(query: str) -> str:
    """Search Arxiv for a query and return maximum 3 result.

    Args:
        query: The search query."""
    try:
        from utils.user_config import get_search_config
        max_docs = get_search_config().get("arxivMaxDocs", 3)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                lambda: list(arxiv.Client(page_size=max_docs).results(_build_arxiv_search(query, max_docs)))
            )
            papers = future.result(timeout=config.ARXIV_TIMEOUT_SECONDS)
        formatted_search_docs = "\n\n---\n\n".join(
            [
                f'<Document source="{paper.entry_id}" page=""/>\n{paper.title}\n{", ".join(a.name for a in paper.authors)}\n{paper.published.date()}\n\n{paper.summary}\n</Document>'
                for paper in papers
            ])
        return {TR.ARVIX_RESULTS: formatted_search_docs}
    except concurrent.futures.TimeoutError:
        return TE.ARXIV_SEARCH.format(error=f"ArXiv timed out after {config.ARXIV_TIMEOUT_SECONDS}s — try websearch instead")
    except Exception as e:
        return TE.ARXIV_SEARCH.format(error=e)

@tool
@track_tool_call("youtube_tool")
@log_tool_call(S.YOUTUBE_CALLED)
def youtube_tool(youtube_url: str, question: str = "") -> str:
    """Get information from a YouTube video.

    Leave question empty to get the spoken transcript.
    Provide a question to analyze the video visually using AI (use for visual content not in the transcript).

    Args:
        youtube_url (str): The full HTTPS URL of the YouTube video.
        question (str): Optional question about the video content. Leave empty to get the transcript.
    """
    if not question:
        try:
            video_id = extract.video_id(youtube_url)
            ytt_api = YouTubeTranscriptApi()
            transcript = ytt_api.fetch(video_id)
            return '\n'.join([s.text for s in transcript.snippets])
        except Exception as e:
            return S.YOUTUBE_TRANSCRIPT_ERROR.format(url=youtube_url, error=e)
    else:
        try:
            return _ask_role_llm("vision", [
                {"type": "video", "url": youtube_url},
                {"type": "text", "text": question},
            ])
        except Exception as e:
            return S.ANALYZE_YOUTUBE_ERROR.format(url=youtube_url, error=str(e)[:config.QUESTION_PREVIEW_LENGTH])

@tool
@track_tool_call("get_webpage_content")
@log_tool_call(S.WEBPAGE_CONTENT_CALLED)
def get_webpage_content(page_url: str, start: int = 0) -> str:
    """Load a web page and return it as markdown if possible. Long pages come in parts.

    Args:
        page_url (str): the URL of web page to get
        start (int): character position to start from, to read the next part of a long page

    Returns:
        str: The content of the page(s).
   """

    try:
        r = requests.get(page_url, headers={"User-Agent": _user_agent_for(page_url)}, timeout=30)  # Add 30s timeout
        r.raise_for_status()
        text = ""
        # special case if page is a PDF file
        if r.headers.get('Content-Type', '') == 'application/pdf':
            pdf_file = BytesIO(r.content)
            reader = PdfReader(pdf_file)
            for page in reader.pages:
                text += page.extract_text()
        else:
            soup = BeautifulSoup((r.text), 'html.parser')
            if soup.body:
                # convert to markdown
                text = md(str(soup.body))
            else:
                # return the raw content
                text = r.text
        start = max(start, 0)
        end = start + config.MAX_WEB_RESPONSE_CHARS
        if end < len(text):
            return text[start:end] + TR.WEBPAGE_PART.format(start=start, end=end, total=len(text))
        return text[start:]
    except Exception as e:
        return TE.WEBPAGE_FETCH.format(error=e)

@tool
@track_tool_call("read_file")
@log_tool_call(S.READ_FILE_CALLED)
def read_file(file_name: str) -> str:
    """
    Read a data or text file and return its content.
    Supports Excel spreadsheets (.xlsx) returned as a Markdown table,
    and Python scripts (.py) returned as raw source code.

    Args:
        file_name (str): Full path to the file (e.g., 'C:/Users/me/Documents/sales.csv'), or just the name
            of a file in the 'files' folder (e.g., 'data.xlsx', without the 'files/' prefix).

    Returns:
        str: The file content as text.
    """
    ext = os.path.splitext(file_name)[1].lower()

    path = os.path.expanduser(file_name)
    if os.path.isabs(path) and os.path.isfile(path) and os.path.getsize(path) > config.MAX_READ_FILE_BYTES:
        return TE.FILE_TOO_LARGE.format(path=path, size_kb=os.path.getsize(path) // 1024, limit_kb=config.MAX_READ_FILE_BYTES // 1024)

    if ext == '.xlsx':
        try:
            success, data = _read_user_file(file_name, mode='binary')
            if not success:
                return TE.EXCEL_READ.format(data=data)
            df = pd.read_excel(BytesIO(data))
            return df.to_markdown(index=False)
        except Exception as e:
            return TE.EXCEL_READ_REASON.format(error=e)

    elif ext == '.py':
        try:
            success, data = _read_user_file(file_name, mode='text')
            if not success:
                return TE.PYTHON_READ.format(data=data)
            return data
        except Exception as e:
            return TE.PYTHON_READ_REASON.format(error=e)

    elif ext == '.csv':
        try:
            success, data = _read_user_file(file_name, mode='binary')
            if not success:
                return f"Error: Failed to read CSV file. {data}"
            df = pd.read_csv(BytesIO(data))
            return df.to_markdown(index=False)
        except Exception as e:
            return f"Error: Failed to read the CSV file. Reason: {e}"

    elif ext in ('.txt', '.md'):
        try:
            success, data = _read_user_file(file_name, mode='text')
            if not success:
                return f"Error: Failed to read text file. {data}"
            return data
        except Exception as e:
            return f"Error: Failed to read the text file. Reason: {e}"

    elif ext in ('.json', '.jsonl'):
        try:
            success, data = _read_user_file(file_name, mode='text')
            if not success:
                return f"Error: Failed to read JSON file. {data}"
            return data
        except Exception as e:
            return f"Error: Failed to read the JSON file. Reason: {e}"

    return f"Unsupported file type: {ext}. Supported: .xlsx, .csv, .txt, .md, .json, .jsonl, .py"

@tool
@track_tool_call("parse_audio_file")
@log_tool_call(S.PARSE_AUDIO_CALLED)
def parse_audio_file(file_name: str) -> str:
    """
    Transcribes audio from an MP3 file into text.
    Use this tool to extract speech/text from audio files.

    Args:
        file_name (str): The name of the MP3 file (e.g., 'audio.mp3'). Do not include the 'files/' prefix.

    Returns:
        str: The transcribed text.
    """

    try:
        # Get file content using helper function
        success, data = _get_file_content(file_name, mode='binary')
        if not success:
            return TE.AUDIO_READ.format(data=data)

        # Load audio from bytes
        audio = AudioSegment.from_file(io.BytesIO(data), format="mp3")
        # SpeechRecognition works best with WAV data so we to WAV format in memory
        wav_data = io.BytesIO()
        audio.export(wav_data, format="wav")
        wav_data.seek(0)  # Rewind the buffer to the beginning

        # Now we directly process the WAV data
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_data) as source:
            audio_data = recognizer.record(source)
        text = recognizer.recognize_google(audio_data)
        return text

    except sr.RequestError as e:
        return TE.AUDIO_API.format(error=e)
    except Exception as e:
        if "ffmpeg" in str(e).lower() or "avlib" in str(e).lower():
            return TE.AUDIO_FFMPEG.format(error=e)
        return TE.AUDIO_PARSE.format(error=e)

@tool
@track_tool_call("analyze_image")
@log_tool_call(S.ANALYZE_IMAGE_CALLED, detail_param=1)
def analyze_image(question: str, file_name: str) -> str:
    """
    Analyzes an image file and answers a specific question about it using AI vision.
    Use this tool when you need to understand image content (e.g., chess positions, diagrams, photos).

    Args:
        question (str): The question you want answered about the image.
        file_name (str): Full path to the image (e.g., 'C:/Users/me/Pictures/photo.jpg'), or just the name
            of an image in the 'files' folder (e.g., 'image.png', without the 'files/' prefix).

    Returns:
        str: The answer to the question based on the image analysis.
    """

    try:
        path = os.path.expanduser(file_name)
        if os.path.isabs(path):
            success, image_data = _read_image_at_path(path)
        else:
            success, image_data = _get_file_content(file_name, mode='binary')
        if not success:
            return TE.IMAGE_READ.format(image_data=image_data)

        return _ask_role_llm("vision", [
            {"type": "image", "base64": base64.b64encode(image_data).decode(), "mime_type": _get_mime_type(file_name)},
            {"type": "text", "text": question},
        ])

    except Exception as e:
        error_msg = S.ANALYZE_IMAGE_ERROR.format(file_name=file_name, error=str(e)[:config.QUESTION_PREVIEW_LENGTH])
        return error_msg

@tool
@track_tool_call("execute_python")
@log_tool_call(S.EXECUTE_PYTHON_CALLED)
def execute_python(code: str) -> str:
    """Execute a Python code snippet and return its stdout output.

    Use this for precise computations the LLM cannot do reliably in its head:
    counting characters, implementing algorithms (ciphers, prime sieves),
    math calculations, data transformations, etc.

    Args:
        code (str): Valid Python 3 code. Use print() to produce output.
                    Do not read/write files or make network calls from within the code.

    Returns:
        str: stdout from the code, or an error message if execution failed.
    """
    timeout = 30
    try:
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode == 0:
            return result.stdout.strip() or "(no output)"
        return f"Exit {result.returncode}:\n{result.stderr.strip()}"
    except subprocess.TimeoutExpired:
        return TE.EXECUTE_PYTHON_TIMEOUT.format(timeout=timeout)
    except Exception as e:
        return TE.EXECUTE_PYTHON_FAILED.format(error=e)


@tool
@track_tool_call("wait_seconds")
@log_tool_call(S.WAIT_SECONDS_CALLED)
def wait_seconds(seconds: int) -> str:
    """Pause execution for a short duration.

    Useful for handling API rate limits (HTTP 429) before retrying.

    Args:
        seconds (int): Number of seconds to wait. Clamped to [1, 60].

    Returns:
        str: Confirmation message after waiting.
    """
    try:
        clamped = max(1, min(int(seconds), 60))
        time.sleep(clamped)
        return f"Waited {clamped} seconds."
    except Exception as e:
        return f"wait_seconds failed: {e}"


@tool
@track_tool_call("classical_cipher")
@log_tool_call(S.CLASSICAL_CIPHER_CALLED)
def classical_cipher(cipher_type: str, mode: str, text: str, keyword: str = "", period: int = 5) -> str:
    """Encrypt or decrypt common classical ciphers.

    Supported ciphers:
    - playfair
    - bifid

    Args:
        cipher_type (str): Cipher family: 'playfair' or 'bifid'.
        mode (str): 'encrypt' or 'decrypt'.
        text (str): Input text (letters only are used; j is mapped to i).
        keyword (str): Key phrase used to build the 5x5 square.
        period (int): Bifid period (ignored for Playfair). Default is 5.

    Returns:
        str: Transformed text in lowercase, or an error string.
    """
    ctype = (cipher_type or "").strip().lower()
    op = (mode or "").strip().lower()
    if ctype not in {"playfair", "bifid"}:
        return "Unsupported cipher_type. Use 'playfair' or 'bifid'."
    if op not in {"encrypt", "decrypt"}:
        return "Unsupported mode. Use 'encrypt' or 'decrypt'."
    if period <= 0:
        return "Invalid period. Use a positive integer."

    alphabet = "abcdefghiklmnopqrstuvwxyz"

    def _normalize(s: str) -> str:
        return re.sub(r"[^a-z]", "", (s or "").lower().replace("j", "i"))

    def _build_square(key: str):
        seen = []
        for c in _normalize(key) + alphabet:
            if c not in seen:
                seen.append(c)
        sq = [seen[i * 5:(i + 1) * 5] for i in range(5)]
        pos = {c: (r, cidx) for r, row in enumerate(sq) for cidx, c in enumerate(row)}
        inv = {(r, cidx): ch for r, row in enumerate(sq) for cidx, ch in enumerate(row)}
        return sq, pos, inv

    sq, pos, inv = _build_square(keyword)
    normalized = _normalize(text)
    if not normalized:
        return ""

    if ctype == "playfair":
        if len(normalized) % 2 != 0:
            normalized = normalized + "x"
        d = -1 if op == "decrypt" else 1
        out = []
        for i in range(0, len(normalized), 2):
            a, b = normalized[i], normalized[i + 1]
            ra, ca = pos[a]
            rb, cb = pos[b]
            if ra == rb:
                out.append(sq[ra][(ca + d) % 5])
                out.append(sq[rb][(cb + d) % 5])
            elif ca == cb:
                out.append(sq[(ra + d) % 5][ca])
                out.append(sq[(rb + d) % 5][cb])
            else:
                out.append(sq[ra][cb])
                out.append(sq[rb][ca])
        return "".join(out)

    # bifid
    if op == "encrypt":
        out = []
        for i in range(0, len(normalized), period):
            block = normalized[i:i + period]
            rows = []
            cols = []
            for ch in block:
                r, c = pos[ch]
                rows.append(r + 1)
                cols.append(c + 1)
            nums = rows + cols
            for j in range(0, len(nums), 2):
                rr = nums[j] - 1
                cc = nums[j + 1] - 1
                out.append(inv[(rr, cc)])
        return "".join(out)

    out = []
    for i in range(0, len(normalized), period):
        block = normalized[i:i + period]
        nums = []
        for ch in block:
            r, c = pos[ch]
            nums.extend([r + 1, c + 1])
        half = len(block)
        rows = nums[:half]
        cols = nums[half:]
        for rr, cc in zip(rows, cols):
            out.append(inv[(rr - 1, cc - 1)])
    return "".join(out)


@tool
@track_tool_call("ask_advisor")
@log_tool_call(S.ASK_ADVISOR_CALLED)
def ask_advisor(question: str) -> str:
    """Consult a more powerful AI model when you are stuck or uncertain after 2+ failed attempts.

    Describe what you are trying to solve and what you have already tried.
    The advisor returns a concise recommendation (2-3 sentences) to guide your next step.
    Use sparingly — only for genuinely hard reasoning or planning problems, not for tool failures.

    Args:
        question (str): A clear description of the problem and what approaches you have already tried.

    Returns:
        str: A concise recommendation from the advisor model.
    """
    try:
        return _ask_role_llm("advisor", question, system=(
            "You are an expert advisor for an AI agent. "
            "The agent is stuck on a sub-problem and needs guidance. "
            "Give a concise, actionable recommendation in 2-3 sentences. "
            "Do not solve the full problem — guide the next step only."
        ))
    except Exception as e:
        return f"Advisor unavailable: {e}"


@tool
@track_tool_call("http_request")
@log_tool_call(S.HTTP_REQUEST_CALLED)
def http_request(method: str, url: str, headers_json: str = "{}", body_json: str = "{}") -> str:
    """Make an HTTP request with a custom method, headers, and JSON body.

    Use this for POST, DELETE, or authenticated GET requests that require
    custom headers (e.g. Authorization: Bearer ...) or a request body.

    Args:
        method (str): HTTP method — 'GET', 'POST', or 'DELETE'.
        url (str): The full URL to call (must start with https://).
        headers_json (str): JSON object of request headers, e.g. '{"Authorization": "Bearer TOKEN"}'.
        body_json (str): JSON object for the request body (POST only). Use '{}' for empty body.

    Returns:
        str: Response body as text, prefixed with the HTTP status code.
    """
    method = method.upper()
    try:
        headers = json.loads(headers_json)
    except Exception as e:
        return TE.HTTP_REQUEST_BAD_JSON.format(param="headers_json", error=e)
    try:
        body = json.loads(body_json)
    except Exception as e:
        return TE.HTTP_REQUEST_BAD_JSON.format(param="body_json", error=e)

    # Log notable body fields that are truncated by the decorator (e.g. agent name)
    _logger = get_global_logger()
    if isinstance(body, dict):
        for field in ("name", "agentId", "submissionId"):
            if field in body:
                _logger.info(f"  {field}: {body[field]}")

    try:
        # The caller's headers win, whatever the case of their names
        headers = requests.structures.CaseInsensitiveDict({"User-Agent": _user_agent_for(url), **headers})
        if method == "GET":
            r = requests.get(url, headers=headers, timeout=30)
        elif method == "POST":
            r = requests.post(url, headers=headers, json=body, timeout=30)
        elif method == "DELETE":
            r = requests.delete(url, headers=headers, timeout=30)
        else:
            return f"Unsupported method '{method}'. Use GET, POST, or DELETE."
        # Use r.json() for JSON responses to preserve Unicode (e.g. Japanese text)
        try:
            content = json.dumps(r.json(), ensure_ascii=False)
        except ValueError:
            content = r.text
        if len(content) > config.MAX_WEB_RESPONSE_CHARS:
            content = content[:config.MAX_WEB_RESPONSE_CHARS] + TR.HTTP_RESPONSE_CUT.format(
                limit=config.MAX_WEB_RESPONSE_CHARS, total=len(content))
        return f"HTTP {r.status_code}\n{content}"
    except Exception as e:
        return TE.HTTP_REQUEST_FAILED.format(method=method, url=url, error=e)


@tool
@track_tool_call("read_write_home_file")
@log_tool_call(S.HOME_FILE_CALLED)
def read_write_home_file(action: str, filename: str, content: str = "") -> str:
    """Read or write a file in the user's home directory (~/).

    Use this to persist or retrieve credentials and small config values
    that must survive between sessions (e.g. '~/.kaggle-agent-id').

    Args:
        action (str): 'read' to read the file, 'write' to create/overwrite it.
        filename (str): File name relative to the home directory (e.g. '.kaggle-agent-id').
                        Must not contain path separators or '..' to prevent traversal.
        content (str): Content to write (only used when action='write').

    Returns:
        str: File contents on read, confirmation message on write, or an error string.
    """
    if "/" in filename or "\\" in filename or ".." in filename:
        return TE.HOME_FILE_TRAVERSAL

    home = os.path.expanduser("~")
    file_path = os.path.join(home, filename)

    if action == "read":
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except FileNotFoundError:
            return f"File not found: {file_path}"
        except Exception as e:
            return TE.HOME_FILE_READ.format(filename=filename, error=e)
    elif action == "write":
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            return f"Written to {file_path}"
        except Exception as e:
            return TE.HOME_FILE_WRITE.format(filename=filename, error=e)
    else:
        return f"Unknown action '{action}'. Use 'read' or 'write'."


@tool
@track_tool_call("write_text_file")
@log_tool_call(S.WRITE_TEXT_FILE_CALLED)
def write_text_file(file_path: str, content: str, overwrite: bool = False) -> str:
    """Write text to a file, such as .txt, .md, .csv or .json. Creates missing folders.

    Args:
        file_path (str): Full path to the file (e.g., 'C:/Users/me/Documents/notes.txt').
        content (str): The exact text the file should contain.
        overwrite (bool): Replace the file if it already exists. Set to True only if the user wants that.

    Returns:
        str: Confirmation with the path, or an error message.
    """
    path = os.path.expanduser(file_path)
    if not os.path.isabs(path):
        return TE.WRITE_FILE_FULL_PATH.format(path=file_path)
    try:
        if os.path.exists(path) and os.path.exists(get_config_path()) and os.path.samefile(path, get_config_path()):
            return TE.WRITE_FILE_CONFIG
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w' if overwrite else 'x', encoding='utf-8') as f:
            f.write(content)
    except FileExistsError:
        return TE.WRITE_FILE_EXISTS.format(path=path)
    except Exception as e:
        return TE.WRITE_FILE_FAILED.format(path=path, error=e)
    return TR.FILE_WRITTEN.format(count=len(content), path=path)

@tool
@track_tool_call("download_file")
@log_tool_call(S.DOWNLOAD_FILE_CALLED)
def download_file(url: str, file_name: str) -> str:
    """Download a binary file from a URL and save it to the files directory.

    Use this before calling read_file, parse_audio_file, or analyze_image on files
    fetched from an API (e.g. GET /files/{task_id} from a HuggingFace evaluation API).
    After downloading, call the appropriate tool with the same file_name.

    Args:
        url (str): The full HTTPS URL of the file to download.
        file_name (str): Local file name to save as (e.g. 'data.xlsx', 'audio.mp3').
                         Must not contain path separators or '..'.

    Returns:
        str: Confirmation with the saved path, or an error string.
    """
    if "/" in file_name or "\\" in file_name or ".." in file_name:
        return TE.DOWNLOAD_FILE_TRAVERSAL

    try:
        r = requests.get(url, headers={"User-Agent": _user_agent_for(url)}, timeout=60)
        r.raise_for_status()
    except Exception as e:
        return TE.DOWNLOAD_FILE_FAILED.format(url=url, error=e)

    os.makedirs(config.FILES_DIR, exist_ok=True)
    dest = os.path.join(config.FILES_DIR, file_name)
    try:
        with open(dest, "wb") as f:
            f.write(r.content)
        return f"Downloaded {len(r.content)} bytes → {dest}"
    except Exception as e:
        return TE.DOWNLOAD_FILE_FAILED.format(url=url, error=e)


# ============================================================================
# Tools List
# ============================================================================


def get_custom_tools_list() -> list:
    """Get list of all custom tools for the agent.

    Returns:
        list: List of tool functions
    """
    tools = [
        calculate,
        string_reverse,
        get_current_time_in_timezone,
        websearch,
        wiki_search,
        arvix_search,
        youtube_tool,
        get_webpage_content,
        read_file,
        write_text_file,
        parse_audio_file,
        analyze_image,
        execute_python,
        wait_seconds,
        classical_cipher,
        ask_advisor,
        http_request,
        download_file,
        read_write_home_file,
    ]
    return tools
