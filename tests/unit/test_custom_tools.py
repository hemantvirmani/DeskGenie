"""Unit tests for tools/custom_tools.py — pure logic and network-free branches only.

Covered:
  - _sanitize_file_path       (private helper, no decorators)
  - _get_mime_type             (private helper, no decorators)
  - calculate                  (all 6 ops + divide-by-zero + unknown)
  - string_reverse             (pure string)
  - get_current_time_in_timezone (pytz, valid + invalid)
  - classical_cipher           (unsupported args, playfair roundtrip, bifid roundtrip)
  - execute_python             (happy path, syntax error, timeout)
  - wait_seconds               (clamping logic, valid value)
  - http_request               (bad JSON, unsupported method — no network)
  - read_write_home_file       (traversal guard, unknown action — no filesystem)

Not covered here (require real LLM / network):
  websearch, wiki_search, arvix_search, youtube_tool, get_webpage_content,
  analyze_image, ask_advisor, read_file, parse_audio_file.
"""

import concurrent.futures
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

# Patch get_global_logger before importing so log_tool_call doesn't call ConsoleLogger.
_mock_logger = MagicMock()


@pytest.fixture(autouse=True)
def _mock_global_logger():
    """Redirect all get_global_logger() calls to a silent mock."""
    with patch("tools.custom_tools.get_global_logger", return_value=_mock_logger):
        yield


# ---------------------------------------------------------------------------
# Private helpers (no decorators — import and call directly)
# ---------------------------------------------------------------------------

from tools.custom_tools import _sanitize_file_path, _get_file_content, _get_mime_type


class TestSanitizeFilePath:
    def test_valid_simple_filename(self):
        ok, result = _sanitize_file_path("report.pdf")
        assert ok is True
        assert "report" in result

    def test_dotdot_rejected(self):
        ok, msg = _sanitize_file_path("../secret.txt")
        assert ok is False
        assert "traversal" in msg.lower() or "invalid" in msg.lower()

    def test_leading_slash_rejected(self):
        ok, msg = _sanitize_file_path("/etc/passwd")
        assert ok is False

    def test_leading_backslash_rejected(self):
        ok, msg = _sanitize_file_path("\\windows\\system32\\cmd.exe")
        assert ok is False

    def test_subdirectory_allowed(self):
        ok, result = _sanitize_file_path("subdir/file.txt")
        assert ok is True


class TestGetMimeType:
    def test_png(self):
        assert _get_mime_type("photo.png") == "image/png"

    def test_jpg(self):
        assert _get_mime_type("photo.jpg") == "image/jpeg"

    def test_jpeg(self):
        assert _get_mime_type("photo.jpeg") == "image/jpeg"

    def test_webp(self):
        assert _get_mime_type("photo.webp") == "image/webp"

    def test_gif(self):
        assert _get_mime_type("anim.gif") == "image/gif"

    def test_unknown_defaults_to_png(self):
        assert _get_mime_type("file.bmp2") == "image/png"

    def test_uppercase_extension(self):
        # split on '.' then lower — works correctly
        assert _get_mime_type("PHOTO.PNG") == "image/png"


# ---------------------------------------------------------------------------
# calculate — all branches
# ---------------------------------------------------------------------------

class TestGetFileContent:
    def test_invalid_file_name_returns_error(self):
        ok, result = _get_file_content("../secret.txt")
        assert ok is False
        assert "Invalid" in result

    def test_missing_file_returns_not_found(self):
        with patch("tools.custom_tools.os.path.exists", return_value=False):
            ok, result = _get_file_content("missing.txt")
        assert ok is False
        assert "File not found" in result

    def test_reads_binary_file(self, tmp_path, monkeypatch):
        files_dir = tmp_path / "files"
        files_dir.mkdir()
        (files_dir / "sample.bin").write_bytes(b"abc")
        monkeypatch.chdir(tmp_path)
        ok, data = _get_file_content("sample.bin", mode="binary")
        assert ok is True
        assert data == b"abc"

    def test_reads_text_file(self, tmp_path, monkeypatch):
        files_dir = tmp_path / "files"
        files_dir.mkdir()
        (files_dir / "sample.py").write_text("print('hi')", encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        ok, data = _get_file_content("sample.py", mode="text")
        assert ok is True
        assert data == "print('hi')"


from tools.custom_tools import calculate


class TestCalculate:
    def _call(self, operation, a, b):
        return calculate.invoke({"operation": operation, "a": a, "b": b})

    def test_add(self):
        assert self._call("add", 3.0, 2.0) == "5.0"

    def test_subtract(self):
        assert self._call("subtract", 10.0, 4.0) == "6.0"

    def test_multiply(self):
        assert self._call("multiply", 3.0, 4.0) == "12.0"

    def test_divide(self):
        assert self._call("divide", 10.0, 4.0) == "2.5"

    def test_divide_by_zero_returns_error(self):
        result = self._call("divide", 5.0, 0.0)
        assert "zero" in result.lower() or "divide" in result.lower()

    def test_power(self):
        assert self._call("power", 2.0, 10.0) == "1024.0"

    def test_modulus(self):
        assert self._call("modulus", 10.0, 3.0) == "1"

    def test_unknown_operation(self):
        result = self._call("sqrt", 9.0, 0.0)
        assert "unknown" in result.lower()


# ---------------------------------------------------------------------------
# string_reverse
# ---------------------------------------------------------------------------

from tools.custom_tools import string_reverse


class TestStringReverse:
    def test_simple_string(self):
        assert string_reverse.invoke({"input_string": "hello"}) == "olleh"

    def test_palindrome(self):
        assert string_reverse.invoke({"input_string": "racecar"}) == "racecar"

    def test_empty_string(self):
        assert string_reverse.invoke({"input_string": ""}) == ""

    def test_with_spaces(self):
        assert string_reverse.invoke({"input_string": "ab cd"}) == "dc ba"


# ---------------------------------------------------------------------------
# get_current_time_in_timezone
# ---------------------------------------------------------------------------

from tools.custom_tools import get_current_time_in_timezone


class TestGetCurrentTimeInTimezone:
    def test_valid_timezone_returns_time_string(self):
        result = get_current_time_in_timezone.invoke({"timezone": "UTC"})
        assert "UTC" in result
        # Format: YYYY-MM-DD HH:MM:SS
        import re
        assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", result)

    def test_valid_us_eastern(self):
        result = get_current_time_in_timezone.invoke({"timezone": "America/New_York"})
        assert "America/New_York" in result

    def test_invalid_timezone_returns_error(self):
        result = get_current_time_in_timezone.invoke({"timezone": "Not/A/Timezone"})
        assert "error" in result.lower() or "invalid" in result.lower() or "Not/A/Timezone" in result


# ---------------------------------------------------------------------------
# classical_cipher — validation + roundtrip
# ---------------------------------------------------------------------------

class TestSearchTools:
    def test_websearch_formats_results(self):
        from tools.custom_tools import websearch
        ddgs_context = MagicMock()
        ddgs_context.__enter__.return_value.text.return_value = [
            {"title": "DeskGenie", "href": "https://example.test", "body": "Snippet"}
        ]
        with patch("tools.custom_tools.DDGS", return_value=ddgs_context), \
             patch("utils.user_config.get_search_config", return_value={"webMaxResults": 1}):
            result = websearch.invoke({"query": "deskgenie"})
        assert "Title: DeskGenie" in result
        assert "https://example.test" in result

    def test_websearch_no_results(self):
        from tools.custom_tools import websearch
        ddgs_context = MagicMock()
        ddgs_context.__enter__.return_value.text.return_value = []
        with patch("tools.custom_tools.DDGS", return_value=ddgs_context), \
             patch("utils.user_config.get_search_config", return_value={"webMaxResults": 1}):
            result = websearch.invoke({"query": "nothing"})
        assert "no" in result.lower()

    def test_websearch_exception_returns_error(self):
        from tools.custom_tools import websearch
        with patch("tools.custom_tools.DDGS", side_effect=RuntimeError("offline")):
            result = websearch.invoke({"query": "deskgenie"})
        assert "offline" in result

    def test_wiki_search_formats_documents(self):
        from tools.custom_tools import wiki_search
        page = SimpleNamespace(url="https://en.wikipedia.org/wiki/Python", content="Python content")
        with patch("tools.custom_tools.wikipedia.search", return_value=["Python"]) as search, \
             patch("tools.custom_tools.wikipedia.page", return_value=page), \
             patch("utils.user_config.get_search_config", return_value={"wikiMaxDocs": 1}):
            result = wiki_search.invoke({"query": "Python"})
        search.assert_called_once_with("Python", results=1)
        assert "Python content" in result["wiki_results"]
        assert "https://en.wikipedia.org/wiki/Python" in result["wiki_results"]

    def test_wiki_search_skips_missing_page(self):
        from tools.custom_tools import wiki_search, wikipedia
        page = SimpleNamespace(url="https://en.wikipedia.org/wiki/Good", content="Good content")
        with patch("tools.custom_tools.wikipedia.search", return_value=["Bad", "Good"]), \
             patch("tools.custom_tools.wikipedia.page",
                   side_effect=[wikipedia.exceptions.PageError("Bad"), page]):
            result = wiki_search.invoke({"query": "x"})
        assert result["wiki_results"].count("<Document") == 1
        assert "Good content" in result["wiki_results"]

    def test_wiki_search_exception_returns_error(self):
        from tools.custom_tools import wiki_search
        with patch("tools.custom_tools.wikipedia.search", side_effect=RuntimeError("wiki down")):
            result = wiki_search.invoke({"query": "Python"})
        assert "wiki down" in result

    def test_arxiv_search_formats_documents(self):
        from tools.custom_tools import arvix_search, arxiv
        # Real arxiv classes, network patched below them: a removed arxiv method fails this test.
        paper = arxiv.Result(
            entry_id="http://arxiv.org/abs/1234.56789v1", title="Agents", summary="An abstract",
            authors=[arxiv.Result.Author("Ada"), arxiv.Result.Author("Bob")],
        )
        with patch.object(arxiv.Client, "_results", return_value=iter([paper])), \
             patch("utils.user_config.get_search_config", return_value={"arxivMaxDocs": 1}):
            result = arvix_search.invoke({"query": "agents"})
        text = result["arvix_results"]
        for expected in ("http://arxiv.org/abs/1234.56789v1", "Agents", "Ada, Bob", "An abstract"):
            assert expected in text

    @pytest.mark.parametrize("query", ["1706.03762", "1706.03762v5", "hep-th/9901001", "1706.03762 1810.04805"])
    def test_arxiv_ids_are_looked_up_directly(self, query):
        from tools.custom_tools import _build_arxiv_search
        search = _build_arxiv_search(query, 3)
        assert search.id_list == query.split()
        assert search.query == ""

    @pytest.mark.parametrize("query, expected", [("multi-agent: planning", "multiagent planning"), ("", "")])
    def test_arxiv_text_query_strips_operators(self, query, expected):
        from tools.custom_tools import _build_arxiv_search
        search = _build_arxiv_search(query, 3)
        assert search.id_list == []
        assert search.query == expected

    def test_arxiv_timeout_returns_error(self):
        from tools.custom_tools import arvix_search

        class _Future:
            def result(self, timeout):
                raise concurrent.futures.TimeoutError()

        class _Executor:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def submit(self, func):
                return _Future()

        with patch("tools.custom_tools.concurrent.futures.ThreadPoolExecutor", _Executor):
            result = arvix_search.invoke({"query": "agents"})
        assert "timed out" in result.lower()

    def test_youtube_transcript_returns_joined_snippets(self):
        from tools.custom_tools import youtube_tool
        transcript = SimpleNamespace(snippets=[SimpleNamespace(text="hello"), SimpleNamespace(text="world")])
        ytt_api = MagicMock()
        ytt_api.fetch.return_value = transcript
        with patch("tools.custom_tools.extract.video_id", return_value="video-id"), \
             patch("tools.custom_tools.YouTubeTranscriptApi", return_value=ytt_api):
            result = youtube_tool.invoke({"youtube_url": "https://youtube.test/watch?v=abc", "question": ""})
        assert result == "hello\nworld"

    def test_youtube_visual_without_api_key_returns_error(self):
        from tools.custom_tools import youtube_tool
        with patch("utils.user_config.get_provider_config", return_value={"apiKey": ""}):
            result = youtube_tool.invoke({"youtube_url": "https://youtube.test/watch?v=abc", "question": "What is shown?"})
        assert "API" in result or "key" in result.lower()

    def test_youtube_visual_success_uses_gemini_client(self):
        from tools.custom_tools import youtube_tool
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value.text = "visual answer"
        fake_types = SimpleNamespace(
            Content=lambda **kwargs: kwargs,
            Part=lambda **kwargs: kwargs,
            FileData=lambda **kwargs: kwargs,
            GenerateContentConfig=lambda **kwargs: kwargs,
        )
        cfg = {"apiKey": "key", "visionModel": "vision", "visionTemperature": 0, "maxOutputTokens": 10}
        with patch("utils.user_config.get_provider_config", return_value=cfg), \
             patch("tools.custom_tools.genai.Client", return_value=fake_client), \
             patch("tools.custom_tools.types", fake_types):
            result = youtube_tool.invoke({"youtube_url": "https://youtube.test/watch?v=abc", "question": "What is shown?"})
        assert result == "visual answer"


from tools.custom_tools import classical_cipher


class TestClassicalCipher:
    def _call(self, **kwargs):
        return classical_cipher.invoke(kwargs)

    # --- validation ---

    def test_unsupported_cipher_type(self):
        result = self._call(cipher_type="vigenere", mode="encrypt", text="hello", keyword="key")
        assert "unsupported" in result.lower()

    def test_unsupported_mode(self):
        result = self._call(cipher_type="playfair", mode="scramble", text="hello", keyword="key")
        assert "unsupported" in result.lower()

    def test_invalid_period_zero(self):
        result = self._call(cipher_type="bifid", mode="encrypt", text="hello", keyword="key", period=0)
        assert "invalid" in result.lower()

    def test_empty_text_returns_empty(self):
        result = self._call(cipher_type="playfair", mode="encrypt", text="", keyword="key")
        assert result == ""

    # --- Playfair roundtrip ---

    def test_playfair_encrypt_decrypt_roundtrip(self):
        plain = "hello"
        encrypted = self._call(cipher_type="playfair", mode="encrypt", text=plain, keyword="secret")
        decrypted = self._call(cipher_type="playfair", mode="decrypt", text=encrypted, keyword="secret")
        # j→i mapping and padding may change the exact string; just verify not equal to cipher
        assert encrypted != plain
        # decrypted should contain the original letters (after stripping j→i mapping)
        assert "hello" in decrypted or "hellox" in decrypted

    def test_playfair_deterministic(self):
        e1 = self._call(cipher_type="playfair", mode="encrypt", text="test", keyword="key")
        e2 = self._call(cipher_type="playfair", mode="encrypt", text="test", keyword="key")
        assert e1 == e2

    # --- Bifid roundtrip ---

    def test_bifid_encrypt_decrypt_roundtrip(self):
        plain = "hello"
        encrypted = self._call(cipher_type="bifid", mode="encrypt", text=plain, keyword="secret", period=5)
        decrypted = self._call(cipher_type="bifid", mode="decrypt", text=encrypted, keyword="secret", period=5)
        assert decrypted == "hello"

    def test_bifid_different_period_gives_different_result(self):
        e5 = self._call(cipher_type="bifid", mode="encrypt", text="testing", keyword="key", period=5)
        e3 = self._call(cipher_type="bifid", mode="encrypt", text="testing", keyword="key", period=3)
        assert e5 != e3


# ---------------------------------------------------------------------------
# execute_python
# ---------------------------------------------------------------------------

from tools.custom_tools import execute_python


class TestExecutePython:
    def test_simple_print(self):
        result = execute_python.invoke({"code": "print('hello world')"})
        assert result == "hello world"

    def test_arithmetic_output(self):
        result = execute_python.invoke({"code": "print(2 + 2)"})
        assert result == "4"

    def test_no_output_returns_no_output_marker(self):
        result = execute_python.invoke({"code": "x = 1"})
        assert result == "(no output)"

    def test_syntax_error_returns_exit_code(self):
        result = execute_python.invoke({"code": "def :"})
        assert "Exit" in result or "error" in result.lower() or "SyntaxError" in result

    def test_runtime_error_returns_error(self):
        result = execute_python.invoke({"code": "raise ValueError('boom')"})
        assert "ValueError" in result or "Exit" in result

    def test_timeout_returns_timeout_message(self):
        with patch("tools.custom_tools.subprocess.run", side_effect=__import__("subprocess").TimeoutExpired("py", 30)):
            result = execute_python.invoke({"code": "import time; time.sleep(999)"})
        assert "timeout" in result.lower() or "30" in result


# ---------------------------------------------------------------------------
# wait_seconds — clamping
# ---------------------------------------------------------------------------

from tools.custom_tools import wait_seconds


class TestWaitSeconds:
    def test_valid_value_waits_and_returns_message(self):
        with patch("tools.custom_tools.time.sleep") as mock_sleep:
            result = wait_seconds.invoke({"seconds": 5})
        mock_sleep.assert_called_once_with(5)
        assert "5" in result

    def test_below_minimum_clamped_to_1(self):
        with patch("tools.custom_tools.time.sleep") as mock_sleep:
            result = wait_seconds.invoke({"seconds": 0})
        mock_sleep.assert_called_once_with(1)
        assert "1" in result

    def test_above_maximum_clamped_to_60(self):
        with patch("tools.custom_tools.time.sleep") as mock_sleep:
            result = wait_seconds.invoke({"seconds": 999})
        mock_sleep.assert_called_once_with(60)
        assert "60" in result


# ---------------------------------------------------------------------------
# http_request — JSON validation and method guard (no network)
# ---------------------------------------------------------------------------

from tools.custom_tools import http_request


class TestHttpRequest:
    def test_bad_headers_json_returns_error(self):
        result = http_request.invoke({
            "method": "GET",
            "url": "https://example.com",
            "headers_json": "not json",
            "body_json": "{}",
        })
        assert "headers_json" in result or "json" in result.lower()

    def test_bad_body_json_returns_error(self):
        result = http_request.invoke({
            "method": "POST",
            "url": "https://example.com",
            "headers_json": "{}",
            "body_json": "invalid",
        })
        assert "body_json" in result or "json" in result.lower()

    def test_unsupported_method_returns_error(self):
        with patch("tools.custom_tools.requests.get", side_effect=Exception("should not call")), \
             patch("tools.custom_tools.requests.post", side_effect=Exception("should not call")):
            result = http_request.invoke({
                "method": "PATCH",
                "url": "https://example.com",
                "headers_json": "{}",
                "body_json": "{}",
            })
        assert "PATCH" in result or "unsupported" in result.lower()

    def test_get_json_response(self):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"message": "hello"}
        with patch("tools.custom_tools.requests.get", return_value=response):
            result = http_request.invoke({
                "method": "GET",
                "url": "https://example.test",
                "headers_json": "{}",
                "body_json": "{}",
            })
        assert "HTTP 200" in result
        assert '"message": "hello"' in result

    def test_post_logs_notable_body_fields(self):
        logger = MagicMock()
        response = MagicMock()
        response.status_code = 201
        response.json.side_effect = ValueError("not json")
        response.text = "created"
        with patch("tools.custom_tools.get_global_logger", return_value=logger), \
             patch("tools.custom_tools.requests.post", return_value=response):
            result = http_request.invoke({
                "method": "POST",
                "url": "https://example.test",
                "headers_json": "{}",
                "body_json": '{"name": "agent-a"}',
            })
        logger.info.assert_called_once_with("  name: agent-a")
        assert "HTTP 201" in result
        assert "created" in result

    def test_delete_request(self):
        response = MagicMock()
        response.status_code = 204
        response.json.side_effect = ValueError("empty")
        response.text = ""
        with patch("tools.custom_tools.requests.delete", return_value=response):
            result = http_request.invoke({
                "method": "DELETE",
                "url": "https://example.test/item/1",
                "headers_json": "{}",
                "body_json": "{}",
            })
        assert "HTTP 204" in result

    def test_request_exception_returns_error(self):
        with patch("tools.custom_tools.requests.get", side_effect=RuntimeError("network blocked")):
            result = http_request.invoke({
                "method": "GET",
                "url": "https://example.test",
                "headers_json": "{}",
                "body_json": "{}",
            })
        assert "network blocked" in result


# ---------------------------------------------------------------------------
# read_write_home_file — traversal guard and unknown action
# ---------------------------------------------------------------------------

from tools.custom_tools import read_write_home_file


class TestReadWriteHomeFile:
    def test_path_traversal_with_dotdot_rejected(self):
        result = read_write_home_file.invoke({"action": "read", "filename": "../passwd"})
        assert "traversal" in result.lower() or "invalid" in result.lower() or "not allowed" in result.lower()

    def test_path_traversal_with_slash_rejected(self):
        result = read_write_home_file.invoke({"action": "read", "filename": "sub/file"})
        assert "traversal" in result.lower() or "invalid" in result.lower() or "not allowed" in result.lower()

    def test_path_traversal_with_backslash_rejected(self):
        result = read_write_home_file.invoke({"action": "write", "filename": "sub\\file", "content": "x"})
        assert "traversal" in result.lower() or "invalid" in result.lower() or "not allowed" in result.lower()

    def test_unknown_action_returns_error(self):
        result = read_write_home_file.invoke({"action": "delete", "filename": "safe.txt"})
        assert "unknown" in result.lower() or "delete" in result.lower()

    def test_read_nonexistent_file_returns_not_found(self):
        result = read_write_home_file.invoke({"action": "read", "filename": ".deskgenie-test-nonexistent-file"})
        assert "not found" in result.lower() or "error" in result.lower()

    def test_write_and_read_home_file(self, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        with patch("tools.custom_tools.os.path.expanduser", return_value=str(home)):
            written = read_write_home_file.invoke({"action": "write", "filename": ".deskgenie-unit", "content": "secret"})
            read_back = read_write_home_file.invoke({"action": "read", "filename": ".deskgenie-unit"})
        assert "Written" in written
        assert read_back == "secret"


class TestWebpageContent:
    def test_html_body_converted_to_markdown(self):
        from tools.custom_tools import get_webpage_content
        response = MagicMock()
        response.headers = {"Content-Type": "text/html"}
        response.text = "<html><body><h1>Hello</h1><p>World</p></body></html>"
        response.raise_for_status.return_value = None
        with patch("tools.custom_tools.requests.get", return_value=response):
            result = get_webpage_content.invoke({"page_url": "https://example.test"})
        assert "Hello" in result
        assert "World" in result

    def test_page_without_body_returns_raw_text(self):
        from tools.custom_tools import get_webpage_content
        response = MagicMock()
        response.headers = {"Content-Type": "text/plain"}
        response.text = "raw content"
        response.raise_for_status.return_value = None
        with patch("tools.custom_tools.requests.get", return_value=response):
            result = get_webpage_content.invoke({"page_url": "https://example.test"})
        assert result == "raw content"

    def test_request_error_returns_message(self):
        from tools.custom_tools import get_webpage_content
        with patch("tools.custom_tools.requests.get", side_effect=RuntimeError("offline")):
            result = get_webpage_content.invoke({"page_url": "https://example.test"})
        assert "offline" in result


class TestReadFile:
    def test_read_python_file_success(self):
        from tools.custom_tools import read_file
        with patch("tools.custom_tools._get_file_content", return_value=(True, "print('hi')")):
            result = read_file.invoke({"file_name": "script.py"})
        assert result == "print('hi')"

    def test_read_python_file_error(self):
        from tools.custom_tools import read_file
        with patch("tools.custom_tools._get_file_content", return_value=(False, "missing")):
            result = read_file.invoke({"file_name": "script.py"})
        assert "missing" in result

    def test_read_excel_success(self):
        from tools.custom_tools import read_file
        fake_df = MagicMock()
        fake_df.to_markdown.return_value = "| A |\n| - |\n| 1 |"
        with patch("tools.custom_tools._get_file_content", return_value=(True, b"xlsx")), \
             patch("tools.custom_tools.pd.read_excel", return_value=fake_df):
            result = read_file.invoke({"file_name": "data.xlsx"})
        assert "A" in result
        assert "1" in result

    def test_unsupported_file_type(self):
        from tools.custom_tools import read_file
        result = read_file.invoke({"file_name": "notes.docx"})
        assert "Unsupported file type" in result


class TestParseAudioFile:
    def test_file_read_error_returns_message(self):
        from tools.custom_tools import parse_audio_file
        with patch("tools.custom_tools._get_file_content", return_value=(False, "missing")):
            result = parse_audio_file.invoke({"file_name": "audio.mp3"})
        assert "missing" in result

    def test_successful_transcription(self):
        from tools.custom_tools import parse_audio_file
        fake_audio = MagicMock()
        recognizer = MagicMock()
        recognizer.record.return_value = "audio-data"
        recognizer.recognize_google.return_value = "transcript"
        audio_file = MagicMock()
        audio_file.__enter__.return_value = "source"
        with patch("tools.custom_tools._get_file_content", return_value=(True, b"mp3")), \
             patch("tools.custom_tools.AudioSegment.from_file", return_value=fake_audio), \
             patch("tools.custom_tools.sr.Recognizer", return_value=recognizer), \
             patch("tools.custom_tools.sr.AudioFile", return_value=audio_file):
            result = parse_audio_file.invoke({"file_name": "audio.mp3"})
        fake_audio.export.assert_called_once()
        assert result == "transcript"

    def test_speech_api_error(self):
        from tools.custom_tools import parse_audio_file, sr
        fake_audio = MagicMock()
        recognizer = MagicMock()
        recognizer.record.return_value = "audio-data"
        recognizer.recognize_google.side_effect = sr.RequestError("api down")
        audio_file = MagicMock()
        audio_file.__enter__.return_value = "source"
        with patch("tools.custom_tools._get_file_content", return_value=(True, b"mp3")), \
             patch("tools.custom_tools.AudioSegment.from_file", return_value=fake_audio), \
             patch("tools.custom_tools.sr.Recognizer", return_value=recognizer), \
             patch("tools.custom_tools.sr.AudioFile", return_value=audio_file):
            result = parse_audio_file.invoke({"file_name": "audio.mp3"})
        assert "api down" in result

    def test_ffmpeg_error_gets_specific_message(self):
        from tools.custom_tools import parse_audio_file
        with patch("tools.custom_tools._get_file_content", return_value=(True, b"mp3")), \
             patch("tools.custom_tools.AudioSegment.from_file", side_effect=RuntimeError("ffmpeg missing")):
            result = parse_audio_file.invoke({"file_name": "audio.mp3"})
        assert "ffmpeg" in result.lower()


class TestAnalyzeImage:
    def test_no_api_key_returns_error(self):
        from tools.custom_tools import analyze_image
        with patch("utils.user_config.get_provider_config", return_value={"apiKey": ""}):
            result = analyze_image.invoke({"question": "what?", "file_name": "image.png"})
        assert "API" in result or "key" in result.lower()

    def test_image_read_error_returns_message(self):
        from tools.custom_tools import analyze_image
        with patch("utils.user_config.get_provider_config", return_value={"apiKey": "key"}), \
             patch("tools.custom_tools._get_file_content", return_value=(False, "missing")):
            result = analyze_image.invoke({"question": "what?", "file_name": "image.png"})
        assert "missing" in result

    def test_successful_image_analysis(self):
        from tools.custom_tools import analyze_image
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value.text = "image answer"
        fake_types = SimpleNamespace(
            Content=lambda **kwargs: kwargs,
            Part=lambda **kwargs: kwargs,
            Blob=lambda **kwargs: kwargs,
            GenerateContentConfig=lambda **kwargs: kwargs,
        )
        cfg = {"apiKey": "key", "visionModel": "vision", "visionTemperature": 0, "maxOutputTokens": 10}
        with patch("utils.user_config.get_provider_config", return_value=cfg), \
             patch("tools.custom_tools._get_file_content", return_value=(True, b"image-bytes")), \
             patch("tools.custom_tools.genai.Client", return_value=fake_client), \
             patch("tools.custom_tools.types", fake_types):
            result = analyze_image.invoke({"question": "what?", "file_name": "image.png"})
        assert result == "image answer"


class TestAskAdvisor:
    def test_no_api_key_returns_error(self):
        from tools.custom_tools import ask_advisor
        with patch("utils.user_config.get_provider_config", return_value={"apiKey": ""}):
            result = ask_advisor.invoke({"question": "help"})
        assert "API" in result or "key" in result.lower()

    def test_successful_advisor_call(self):
        from tools.custom_tools import ask_advisor
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value.text = "try the next step"
        fake_types = SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs)
        with patch("utils.user_config.get_provider_config", return_value={"apiKey": "key", "advisorModel": "advisor"}), \
             patch("tools.custom_tools.genai.Client", return_value=fake_client), \
             patch("tools.custom_tools.types", fake_types):
            result = ask_advisor.invoke({"question": "help"})
        assert result == "try the next step"

    def test_advisor_exception_returns_unavailable(self):
        from tools.custom_tools import ask_advisor
        with patch("utils.user_config.get_provider_config", return_value={"apiKey": "key"}), \
             patch("tools.custom_tools.genai.Client", side_effect=RuntimeError("offline")):
            result = ask_advisor.invoke({"question": "help"})
        assert "Advisor unavailable" in result


class TestGetCustomToolsList:
    def test_contains_expected_tools(self):
        from tools.custom_tools import get_custom_tools_list
        names = {tool.name for tool in get_custom_tools_list()}
        for expected in ("calculate", "websearch", "read_file", "http_request", "ask_advisor"):
            assert expected in names
