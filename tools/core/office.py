"""Creates Word and Excel files. Like the rest of this package, it does not depend on the agent."""

import datetime
import re
from typing import Any, Dict, List, Optional, Union

import docx
import openpyxl
from docx.document import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from markdown_it import MarkdownIt
from markdown_it.token import Token
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

Cell = Union[str, int, float, bool, None]

_MAX_LIST_DEPTH = 3  # Word has styles for three
_MAX_COLUMN_WIDTH = 60
_NEW_PAGE = "\\newpage"
_FORMULA = re.compile(r"=[\w(+\-'\"$@]")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_NOT_IN_SHEET_NAMES = re.compile(r"[\[\]:*?/\\]")


class _WordWriter:
    """Adds parsed Markdown to a Word document."""

    def __init__(self, document: Document) -> None:
        self._document = document
        self._lists: List[Optional[Any]] = []  # one per open list: its numbering, or None for bullets
        self._new_item = False
        self._quoted = False

    def _add_text(self, paragraph: Paragraph, inline: Token, bold: bool = False) -> None:
        """Add text with its bold, italic, code and links."""
        italic = struck = False
        link = ""
        for token in inline.children or []:
            if token.type in ("strong_open", "strong_close"):
                bold = token.type == "strong_open"
            elif token.type in ("em_open", "em_close"):
                italic = token.type == "em_open"
            elif token.type in ("s_open", "s_close"):
                struck = token.type == "s_open"
            elif token.type == "link_open":
                link = str(token.attrs["href"])
            elif token.type == "link_close":
                if paragraph.runs and link not in (paragraph.runs[-1].text, f"mailto:{paragraph.runs[-1].text}"):
                    paragraph.add_run(f" ({link})")
                link = ""
            elif token.type in ("softbreak", "hardbreak"):
                paragraph.add_run().add_break()
            elif token.content:
                run = paragraph.add_run(token.content)
                run.bold, run.italic, run.font.strike = bold or None, italic or None, struck or None
                if token.type == "code_inline":
                    run.font.name = "Consolas"

    def _start_numbering(self) -> Any:
        """Return numbering that starts at 1. Word would otherwise carry on from the previous list."""
        numbering = self._document.part.numbering_part.element
        style = self._document.styles[f"List Number{self._depth_suffix(len(self._lists) + 1)}"].element
        used = style.find(".//" + qn("w:numId")).get(qn("w:val"))
        abstract = numbering.num_having_numId(int(used)).abstractNumId.val
        number = numbering.add_num(abstract)
        number.add_lvlOverride(ilvl=0).add_startOverride(1)
        return number.numId

    @staticmethod
    def _depth_suffix(depth: int) -> str:
        """Return how Word's list styles end for lists inside lists: nothing, ' 2' or ' 3'."""
        return f" {min(depth, _MAX_LIST_DEPTH)}" if depth > 1 else ""

    def _paragraph(self) -> Paragraph:
        """Add an empty paragraph in the style for the current place."""
        if not self._lists:
            return self._document.add_paragraph(style="Quote" if self._quoted else None)
        suffix = self._depth_suffix(len(self._lists))
        if not self._new_item:  # a second paragraph in the same item
            return self._document.add_paragraph(style=f"List Continue{suffix}")
        self._new_item = False
        number = self._lists[-1]
        if number is None:
            return self._document.add_paragraph(style=f"List Bullet{suffix}")
        paragraph = self._document.add_paragraph(style=f"List Number{suffix}")
        properties = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        properties.get_or_add_ilvl().val = 0
        properties.get_or_add_numId().val = number
        return paragraph

    def _add_table(self, tokens: List[Token]) -> None:
        """Add a table with a bold first row."""
        rows: List[List[Token]] = []
        for token in tokens:
            if token.type == "tr_open":
                rows.append([])
            elif token.type == "inline":
                rows[-1].append(token)
        table = self._document.add_table(len(rows), len(rows[0]), style="Light Grid Accent 1")
        for number, row in enumerate(rows):
            for cell, text in zip(table.rows[number].cells, row):
                self._add_text(cell.paragraphs[0], text, bold=number == 0)
        self._document.add_paragraph()

    def write(self, tokens: List[Token]) -> None:
        """Add everything to the document."""
        heading = 0
        table_start = None
        for position, token in enumerate(tokens):
            if table_start is not None:
                if token.type == "table_close":
                    self._add_table(tokens[table_start:position])
                    table_start = None
            elif token.type == "table_open":
                table_start = position
            elif token.type == "heading_open":
                heading = int(token.tag[1])
            elif token.type == "inline" and token.content == _NEW_PAGE:
                self._document.add_page_break()
            elif token.type == "inline":
                self._add_text(self._document.add_heading(level=heading) if heading else self._paragraph(), token)
                heading = 0
            elif token.type in ("bullet_list_open", "ordered_list_open"):
                self._lists.append(self._start_numbering() if token.type == "ordered_list_open" else None)
            elif token.type in ("bullet_list_close", "ordered_list_close"):
                self._lists.pop()
            elif token.type == "list_item_open":
                self._new_item = True
            elif token.type in ("blockquote_open", "blockquote_close"):
                self._quoted = token.type == "blockquote_open"
            elif token.type in ("fence", "code_block"):
                self._document.add_paragraph().add_run(token.content.rstrip("\n")).font.name = "Consolas"


def create_word(path: str, markdown: str) -> None:
    """Create a Word document from Markdown.

    Args:
        path: Full path of the .docx file.
        markdown: Headings, lists, tables, quotes, bold, italic and links.
            A line with only ``\\newpage`` starts a new page.
    """
    document = docx.Document()
    _WordWriter(document).write(MarkdownIt("commonmark").enable(["table", "strikethrough"]).parse(markdown))
    document.save(path)


def _to_cell(value: Cell) -> Any:
    """Turn a date written as text into a real date, so that Excel can sort and calculate with it."""
    if isinstance(value, str) and _DATE.fullmatch(value):
        try:
            return datetime.date.fromisoformat(value)
        except ValueError:
            pass
    return value


def create_excel(path: str, sheets: Dict[str, List[List[Cell]]]) -> None:
    """Create an Excel workbook. The first row of each sheet becomes a header that stays in view.

    Args:
        path: Full path of the .xlsx file.
        sheets: Rows of cells for each sheet name. Text that starts with ``=`` is a formula.
    """
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(_NOT_IN_SHEET_NAMES.sub(" ", name)[:31])
        for row in rows:
            sheet.append([_to_cell(value) for value in row])
            for cell in sheet[sheet.max_row]:
                if cell.data_type == "f" and not _FORMULA.match(cell.value):
                    cell.data_type = "s"  # Excel calls a file damaged if text such as "=> note" is a formula
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        sheet.freeze_panes = "A2"
        for number, column in enumerate(sheet.iter_cols(), start=1):
            texts = [str(cell.value) for cell in column if cell.value is not None and cell.data_type != "f"]
            width = max(map(len, texts), default=0) + 3
            sheet.column_dimensions[get_column_letter(number)].width = max(10, min(width, _MAX_COLUMN_WIDTH))
            if width > _MAX_COLUMN_WIDTH:
                for cell in column:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
    workbook.save(path)
