"""Unit tests for tools/core/office.py and the tools that create Word and Excel files."""

import datetime

import docx
import openpyxl
import pytest

from tools.core import office
from tools.desktop_tools import create_excel_workbook, create_word_document
from utils.confirmation import set_asker


@pytest.fixture
def word(tmp_path):
    """Create a Word file from Markdown and open it."""
    def make(markdown):
        office.create_word(str(tmp_path / "a.docx"), markdown)
        return docx.Document(str(tmp_path / "a.docx"))
    return make


@pytest.fixture
def excel(tmp_path):
    """Create an Excel file and open it."""
    def make(sheets):
        office.create_excel(str(tmp_path / "a.xlsx"), sheets)
        return openpyxl.load_workbook(tmp_path / "a.xlsx")
    return make


def _lines(document):
    return [(p.style.name, p.text) for p in document.paragraphs]


def _number(paragraph):
    return paragraph._p.pPr.numPr.numId.val


class TestWord:
    def test_headings_text_and_quotes(self, word):
        assert _lines(word("# One\n\n### Three\n\nHello नमस्ते 🎉\n\n> Quoted\n\n---\n\nEnd")) == [
            ("Heading 1", "One"), ("Heading 3", "Three"), ("Normal", "Hello नमस्ते 🎉"), ("Quote", "Quoted"), ("Normal", "End")]

    def test_bold_italic_and_links(self, word):
        [paragraph] = word("**bold** *it* [site](https://a.com) <https://b.com> <c@d.com>").paragraphs
        assert paragraph.text == "bold it site (https://a.com) https://b.com c@d.com"
        assert [r.text for r in paragraph.runs if r.bold] == ["bold"] and [r.text for r in paragraph.runs if r.italic] == ["it"]

    def test_lists_inside_lists(self, word):
        assert _lines(word("- a\n  - b\n    - c\n      - d\n\n  more a\n- e")) == [
            ("List Bullet", "a"), ("List Bullet 2", "b"), ("List Bullet 3", "c"), ("List Bullet 3", "d"),
            ("List Continue", "more a"), ("List Bullet", "e")]

    def test_each_numbered_list_starts_at_one(self, word):
        one, two, _, three, inner, four, inner2 = word("1. a\n2. b\n\ntext\n\n1. c\n   1. x\n2. d\n   1. y").paragraphs
        assert _number(one) == _number(two) != _number(three) == _number(four)
        assert len({_number(p) for p in (one, three, inner, inner2)}) == 4

    def test_table(self, word):
        [table] = word("| Item | Cost |\n|---|---|\n| **Tent** | |\n| a \\| b | 5 |").tables
        assert [[c.text for c in row.cells] for row in table.rows] == [["Item", "Cost"], ["Tent", ""], ["a | b", "5"]]
        assert table.rows[0].cells[1].paragraphs[0].runs[0].bold

    def test_code_and_page_break(self, word):
        document = word("```\na  b\n  c\n```\n\n\\newpage\n\nnext")
        assert document.paragraphs[0].text == "a  b\n  c"
        assert 'w:type="page"' in document.element.xml and "newpage" not in document.element.xml

    @pytest.mark.parametrize("markdown", ["", "[](https://a.com)", "| a |\n|---|", "1.\n2.", "<b>html</b>", "![x](y.png)"])
    def test_odd_input_still_makes_a_file(self, word, markdown):
        word(markdown)


class TestExcel:
    def test_values_keep_their_type(self, excel):
        sheet = excel({"Costs": [["Item", "Cost", "Due", "Paid"], ["Hotel", 1200.5, "2027-03-01", True], ["007", 3, "2027-13-45", None]]})["Costs"]
        assert [c.value for c in sheet[2]] == ["Hotel", 1200.5, datetime.datetime(2027, 3, 1), True]
        assert [c.value for c in sheet[3]] == ["007", 3, "2027-13-45", None]
        assert sheet["A1"].font.bold and not sheet["A2"].font.bold and sheet.freeze_panes == "A2"

    def test_formulas_and_text_that_only_looks_like_one(self, excel):
        sheet = excel({"S": [["x"], ["=SUM(A3:A4)"], ["=-A3"], ["=> note"], ["== heading =="], ["="]]})["S"]
        assert [sheet.cell(n, 1).data_type for n in range(2, 7)] == ["f", "f", "s", "s", "s"]

    def test_sheet_names(self, excel):
        workbook = excel({"Budget/2027": [["a"]], "Budget:2027": [["b"]], "x" * 40: [["c"]], "Empty": []})
        assert workbook.sheetnames[0] == "Budget 2027" and len(set(workbook.sheetnames)) == 4
        assert max(map(len, workbook.sheetnames)) <= 31

    def test_wide_text_wraps(self, excel):
        sheet = excel({"S": [["a", "b"], ["x" * 200, 1]]})["S"]
        assert sheet.column_dimensions["A"].width == 60 and sheet["A2"].alignment.wrap_text


TOOLS = [(create_word_document, {"markdown": "# Hi"}, ".docx"), (create_excel_workbook, {"sheets": {"S": [["a", 1]]}}, ".xlsx")]


@pytest.mark.parametrize("tool, content, extension", TOOLS)
class TestTools:
    def test_creates_folders_and_adds_the_extension(self, tmp_path, tool, content, extension):
        assert tool.invoke({"file_path": str(tmp_path / "new" / "my.file"), **content}).startswith("Created")
        assert [p.name for p in (tmp_path / "new").iterdir()] == ["my.file" + extension]

    @pytest.mark.parametrize("answer", [True, False, None])
    def test_asks_before_replacing(self, tmp_path, tool, content, extension, answer):
        path = tmp_path / ("a" + extension)
        path.write_text("old")
        set_asker(None if answer is None else lambda question: answer)
        try:
            tool.invoke({"file_path": str(path), **content})
        finally:
            set_asker(None)
        assert (path.read_bytes() == b"old") == (not answer)

    def test_needs_a_full_path(self, tool, content, extension):
        assert "not a full path" in tool.invoke({"file_path": "a" + extension, **content})


def test_problems_are_reported(tmp_path):
    assert "at least one sheet" in create_excel_workbook.invoke({"file_path": str(tmp_path / "a.xlsx"), "sheets": {}})
    assert "Could not create" in create_excel_workbook.invoke({"file_path": str(tmp_path / "a.xlsx"), "sheets": {"S": [["\x01"]]}})
    assert "Could not create" in create_word_document.invoke({"file_path": str(tmp_path / "a.docx"), "markdown": "bad \x01"})
