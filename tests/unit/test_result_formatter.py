"""Unit tests for utils/result_formatter.py — pure logic, no I/O."""

import pytest
from utils.result_formatter import ResultFormatter


@pytest.fixture
def results():
    return [
        ("tid-1", "What is 2+2?", "4"),
        ("tid-2", "Capital of France?", "Paris"),
        ("tid-3", "Hamlet author?", "Shakespeare"),
    ]


class TestFormatForApi:
    def test_basic(self, results):
        out = ResultFormatter.format_for_api(results)
        assert out == [
            {"task_id": "tid-1", "submitted_answer": "4"},
            {"task_id": "tid-2", "submitted_answer": "Paris"},
            {"task_id": "tid-3", "submitted_answer": "Shakespeare"},
        ]

    def test_empty_list(self):
        assert ResultFormatter.format_for_api([]) == []

    def test_question_field_excluded(self, results):
        out = ResultFormatter.format_for_api(results)
        for item in out:
            assert "question" not in item

    def test_keys_present(self, results):
        out = ResultFormatter.format_for_api(results)
        for item in out:
            assert set(item.keys()) == {"task_id", "submitted_answer"}


class TestFormatForDisplay:
    def test_basic(self, results):
        out = ResultFormatter.format_for_display(results)
        assert out[0] == {
            "Task ID": "tid-1",
            "Question": "What is 2+2?",
            "Submitted Answer": "4",
        }

    def test_empty_list(self):
        assert ResultFormatter.format_for_display([]) == []

    def test_all_three_fields_present(self, results):
        out = ResultFormatter.format_for_display(results)
        expected_keys = {"Task ID", "Question", "Submitted Answer"}
        for item in out:
            assert set(item.keys()) == expected_keys

    def test_length_matches_input(self, results):
        out = ResultFormatter.format_for_display(results)
        assert len(out) == len(results)


class TestFormatForVerification:
    def test_basic(self, results):
        lines = ResultFormatter.format_for_verification(results)
        combined = "\n".join(lines)
        assert "tid-1" in combined
        assert "What is 2+2?" in combined
        assert "4" in combined

    def test_empty_list(self):
        assert ResultFormatter.format_for_verification([]) == []

    def test_each_result_produces_three_lines(self, results):
        lines = ResultFormatter.format_for_verification(results)
        # Each result produces: blank line + Task ID + Question + Answer = 4 strings per result
        # Actually: "\nTask ID: ...", "Question: ...", "Answer: ..." = 3 lines per result
        assert len(lines) == len(results) * 3

    def test_labels_present(self, results):
        lines = ResultFormatter.format_for_verification(results)
        text = "\n".join(lines)
        assert "Task ID:" in text
        assert "Question:" in text
        assert "Answer:" in text


class TestPrintDataframe:
    def _df(self, value):
        import pandas as pd
        return pd.DataFrame({"col": [value]})

    def test_correct_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("✓ Correct"))

    def test_incorrect_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("✗ Incorrect"))

    def test_header_line_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("=== Summary ==="))

    def test_summary_label_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("SUMMARY of run"))

    def test_error_line_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("ERROR occurred"))

    def test_expected_line_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("Expected: 42"))

    def test_got_line_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("Got: 43"))

    def test_plain_line_does_not_raise(self):
        ResultFormatter.print_dataframe(self._df("plain text"))
