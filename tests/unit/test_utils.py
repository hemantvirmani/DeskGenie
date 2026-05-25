"""Unit tests for utils/utils.py — pure logic, no external calls."""

import pytest
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# extract_text_from_content
# ---------------------------------------------------------------------------

class TestExtractTextFromContent:
    def _x(self, content):
        from utils.utils import extract_text_from_content
        return extract_text_from_content(content)

    def test_string_passthrough(self):
        assert self._x("hello") == "hello"

    def test_dict_with_text_key(self):
        assert self._x({"text": "answer"}) == "answer"

    def test_dict_without_text_key(self):
        result = self._x({"other": "value"})
        assert "other" in result

    def test_list_of_text_blocks(self):
        result = self._x([{"type": "text", "text": "hello"}, {"type": "text", "text": "world"}])
        assert "hello" in result
        assert "world" in result

    def test_list_text_key_no_type(self):
        result = self._x([{"text": "fallback"}])
        assert "fallback" in result

    def test_list_of_strings(self):
        result = self._x(["hello", "world"])
        assert "hello" in result

    def test_list_mixed(self):
        result = self._x(["plain", {"type": "text", "text": "block"}])
        assert "plain" in result
        assert "block" in result

    def test_object_with_content_attribute(self):
        obj = MagicMock(spec=["content"])
        obj.content = "message content"
        assert self._x(obj) == "message content"

    def test_object_with_response_having_content(self):
        response = MagicMock(spec=["content"])
        response.content = "inner"
        obj = MagicMock(spec=["response"])
        obj.response = response
        assert self._x(obj) == "inner"

    def test_int_fallback(self):
        assert self._x(42) == "42"

    def test_none_fallback(self):
        assert self._x(None) == "None"

    def test_list_non_dict_item(self):
        result = self._x([123])
        assert "123" in result


# ---------------------------------------------------------------------------
# cleanup_answer
# ---------------------------------------------------------------------------

class TestCleanupAnswer:
    def _clean(self, answer):
        from utils.utils import cleanup_answer
        return cleanup_answer(answer)

    def test_strips_whitespace(self):
        assert self._clean("  hello  ") == "hello"

    def test_strips_trailing_dot(self):
        assert self._clean("hello.") == "hello"

    def test_number_with_comma_removed(self):
        assert self._clean("1,000") == "1000"

    def test_comma_in_sentence_unchanged(self):
        result = self._clean("hello, world")
        assert "," in result

    def test_converts_int(self):
        assert self._clean(42) == "42"

    def test_empty_string(self):
        assert self._clean("") == ""

    def test_only_whitespace(self):
        assert self._clean("   ") == ""


# ---------------------------------------------------------------------------
# retry_with_backoff
# ---------------------------------------------------------------------------

class TestRetryWithBackoff:
    def test_succeeds_on_first_try(self):
        from utils.utils import retry_with_backoff
        calls = []

        @retry_with_backoff(max_retries=3, initial_delay=0, exceptions=(ValueError,))
        def fn():
            calls.append(1)
            return "ok"

        assert fn() == "ok"
        assert len(calls) == 1

    def test_retries_then_succeeds(self):
        from utils.utils import retry_with_backoff
        calls = []

        @retry_with_backoff(max_retries=3, initial_delay=0, exceptions=(ValueError,))
        def fn():
            calls.append(1)
            if len(calls) < 3:
                raise ValueError("not yet")
            return "done"

        with patch("utils.utils.time.sleep"):
            result = fn()
        assert result == "done"
        assert len(calls) == 3

    def test_raises_after_exhausting_retries(self):
        from utils.utils import retry_with_backoff

        @retry_with_backoff(max_retries=2, initial_delay=0, exceptions=(ValueError,))
        def fn():
            raise ValueError("always")

        with patch("utils.utils.time.sleep"):
            with pytest.raises(ValueError, match="always"):
                fn()

    def test_unspecified_exception_not_caught(self):
        from utils.utils import retry_with_backoff

        @retry_with_backoff(max_retries=2, initial_delay=0, exceptions=(ValueError,))
        def fn():
            raise RuntimeError("unexpected")

        with pytest.raises(RuntimeError):
            fn()

    def test_uses_max_retries_from_config_when_none(self):
        from utils.utils import retry_with_backoff
        calls = []

        @retry_with_backoff(initial_delay=0, exceptions=(ValueError,))
        def fn():
            calls.append(1)
            raise ValueError("fail")

        with patch("utils.utils.time.sleep"):
            with patch("utils.user_config.get_agent_config", return_value={"maxRetries": 1}):
                with pytest.raises(ValueError):
                    fn()
        assert len(calls) == 2  # 1 attempt + 1 retry
