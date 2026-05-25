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

import pytest
from unittest.mock import patch, MagicMock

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

from tools.custom_tools import _sanitize_file_path, _get_mime_type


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
