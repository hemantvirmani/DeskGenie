"""Unit tests for utils/utils.py — pure logic, no external calls."""

from unittest.mock import MagicMock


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
# retry_with_backoff
# ---------------------------------------------------------------------------
