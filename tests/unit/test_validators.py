"""Unit tests for utils/validators.py — pure logic, no I/O."""

import pytest
from utils.validators import InputValidator, ValidationError


class TestValidateUsername:
    def test_valid_username(self):
        assert InputValidator.validate_username("hemant") == "hemant"

    def test_strips_whitespace(self):
        assert InputValidator.validate_username("  alice  ") == "alice"

    def test_empty_raises(self):
        with pytest.raises(ValidationError, match="empty"):
            InputValidator.validate_username("")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValidationError, match="empty"):
            InputValidator.validate_username("   ")

    def test_too_short_raises(self):
        with pytest.raises(ValidationError, match="3 characters"):
            InputValidator.validate_username("ab")

    def test_exactly_min_length_ok(self):
        assert InputValidator.validate_username("abc") == "abc"

    def test_too_long_raises(self):
        with pytest.raises(ValidationError, match="50 characters"):
            InputValidator.validate_username("a" * 51)

    def test_exactly_max_length_ok(self):
        name = "a" * 50
        assert InputValidator.validate_username(name) == name

    def test_invalid_chars_raises(self):
        with pytest.raises(ValidationError, match="letters, numbers"):
            InputValidator.validate_username("hello world")

    def test_special_chars_raises(self):
        with pytest.raises(ValidationError):
            InputValidator.validate_username("user@name")

    def test_underscore_allowed(self):
        assert InputValidator.validate_username("user_name") == "user_name"

    def test_hyphen_allowed(self):
        assert InputValidator.validate_username("user-name") == "user-name"

    def test_mixed_alphanumeric(self):
        assert InputValidator.validate_username("User123") == "User123"


class TestValidateFilterIndices:
    def test_none_returns_none(self):
        assert InputValidator.validate_filter_indices(None, 10) is None

    def test_valid_indices(self):
        result = InputValidator.validate_filter_indices((0, 2, 4), 10)
        assert result == [0, 2, 4]

    def test_list_input_accepted(self):
        result = InputValidator.validate_filter_indices([1, 3], 5)
        assert result == [1, 3]

    def test_empty_tuple_raises(self):
        with pytest.raises(ValidationError, match="empty"):
            InputValidator.validate_filter_indices((), 10)

    def test_negative_index_raises(self):
        with pytest.raises(ValidationError, match="negative"):
            InputValidator.validate_filter_indices((-1,), 5)

    def test_out_of_range_raises(self):
        with pytest.raises(ValidationError, match="out of range"):
            InputValidator.validate_filter_indices((5,), 5)

    def test_boundary_index_raises(self):
        # max_index=5 means valid indices are 0–4
        with pytest.raises(ValidationError):
            InputValidator.validate_filter_indices((5,), 5)

    def test_last_valid_index_ok(self):
        result = InputValidator.validate_filter_indices((4,), 5)
        assert result == [4]

    def test_non_int_index_raises(self):
        with pytest.raises(ValidationError, match="integer"):
            InputValidator.validate_filter_indices(("0",), 5)

    def test_non_list_raises(self):
        with pytest.raises(ValidationError, match="list or tuple"):
            InputValidator.validate_filter_indices("0,1", 5)


class TestValidateQuestionsData:
    def test_valid_data(self):
        data = [{"task_id": "t1", "question": "Q1"}]
        assert InputValidator.validate_questions_data(data) == data

    def test_multiple_items(self):
        data = [
            {"task_id": "t1", "question": "Q1", "extra": "ignored"},
            {"task_id": "t2", "question": "Q2"},
        ]
        result = InputValidator.validate_questions_data(data)
        assert len(result) == 2

    def test_not_list_raises(self):
        with pytest.raises(ValidationError, match="list"):
            InputValidator.validate_questions_data({"task_id": "t1", "question": "Q"})

    def test_empty_list_raises(self):
        with pytest.raises(ValidationError, match="empty"):
            InputValidator.validate_questions_data([])

    def test_missing_task_id_raises(self):
        with pytest.raises(ValidationError, match="task_id"):
            InputValidator.validate_questions_data([{"question": "Q"}])

    def test_missing_question_raises(self):
        with pytest.raises(ValidationError, match="question"):
            InputValidator.validate_questions_data([{"task_id": "t1"}])

    def test_non_dict_item_raises(self):
        with pytest.raises(ValidationError, match="dict"):
            InputValidator.validate_questions_data(["not-a-dict"])
