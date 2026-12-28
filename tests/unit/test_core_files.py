"""Unit tests for tools/core/files.py and tools/desktop_tools.py."""

import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp(tmp_path):
    return tmp_path


def _make_pdf(path: Path, n_pages: int = 3) -> Path:
    """Create a minimal multi-page PDF using blank pages."""
    writer = PdfWriter()
    for _ in range(n_pages):
        writer.add_blank_page(width=72, height=72)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def _make_image(path: Path, size=(100, 100), color="red", mode="RGB") -> Path:
    Image.new(mode, size, color=color).save(path)
    return path


# ---------------------------------------------------------------------------
# _parse_page_range  (pure logic, no I/O)
# ---------------------------------------------------------------------------

class TestParsePageRange:
    def _parse(self, s, total):
        from tools.core.files import _parse_page_range
        return _parse_page_range(s, total)

    def test_range(self):
        assert self._parse("1-3", 5) == [0, 1, 2]

    def test_single_page(self):
        assert self._parse("2", 5) == [1]

    def test_comma_list(self):
        assert self._parse("1,3,5", 5) == [0, 2, 4]

    def test_last_n(self):
        assert self._parse("last2", 5) == [3, 4]

    def test_first_n(self):
        assert self._parse("first3", 5) == [0, 1, 2]

    def test_out_of_bounds_clamped(self):
        assert self._parse("1-10", 3) == [0, 1, 2]

    def test_invalid_returns_empty(self):
        assert self._parse("abc", 5) == []

    def test_page_zero_skipped(self):
        assert self._parse("0", 5) == []

    def test_deduplicated_and_sorted(self):
        assert self._parse("3,1,2,1", 5) == [0, 1, 2]


# ---------------------------------------------------------------------------
# pdf_extract_pages
# ---------------------------------------------------------------------------

class TestPdfExtractPages:
    def test_extracts_correct_page_count(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 5)
        out = tmp / "out.pdf"
        from tools.core.files import pdf_extract_pages
        result = pdf_extract_pages(str(src), str(out), "1-3")
        assert "Successfully" in result
        assert PdfReader(str(out)).get_num_pages() == 3

    def test_last_pages(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 5)
        out = tmp / "out.pdf"
        from tools.core.files import pdf_extract_pages
        pdf_extract_pages(str(src), str(out), "last2")
        assert PdfReader(str(out)).get_num_pages() == 2

    def test_invalid_range_returns_error(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 3)
        from tools.core.files import pdf_extract_pages
        result = pdf_extract_pages(str(src), str(tmp / "out.pdf"), "invalid")
        assert "Error" in result


# ---------------------------------------------------------------------------
# pdf_delete_pages
# ---------------------------------------------------------------------------

class TestPdfDeletePages:
    def test_deletes_correct_pages(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 5)
        out = tmp / "out.pdf"
        from tools.core.files import pdf_delete_pages
        result = pdf_delete_pages(str(src), str(out), "1-2")
        assert "Successfully" in result
        assert PdfReader(str(out)).get_num_pages() == 3

    def test_cannot_delete_all_pages(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 2)
        from tools.core.files import pdf_delete_pages
        result = pdf_delete_pages(str(src), str(tmp / "out.pdf"), "1-2")
        assert "Error" in result


# ---------------------------------------------------------------------------
# pdf_merge
# ---------------------------------------------------------------------------

class TestPdfMerge:
    def test_merges_two_pdfs(self, tmp):
        a = _make_pdf(tmp / "a.pdf", 2)
        b = _make_pdf(tmp / "b.pdf", 3)
        out = tmp / "merged.pdf"
        from tools.core.files import pdf_merge
        result = pdf_merge(f"{a},{b}", str(out))
        assert "Successfully" in result
        assert PdfReader(str(out)).get_num_pages() == 5

    def test_missing_file_returns_error(self, tmp):
        from tools.core.files import pdf_merge
        result = pdf_merge(str(tmp / "nope.pdf"), str(tmp / "out.pdf"))
        assert "Error" in result


# ---------------------------------------------------------------------------
# pdf_split
# ---------------------------------------------------------------------------

class TestPdfSplit:
    def test_splits_into_correct_number_of_files(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 4)
        out_dir = tmp / "split"
        from tools.core.files import pdf_split
        result = pdf_split(str(src), str(out_dir), pages_per_split=2)
        assert "Successfully" in result
        assert len(list(out_dir.glob("*.pdf"))) == 2


# ---------------------------------------------------------------------------
# extract_text_from_pdf
# ---------------------------------------------------------------------------

class TestExtractTextFromPdf:
    def test_returns_string(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 1)
        from tools.core.files import extract_text_from_pdf
        result = extract_text_from_pdf(str(src))
        assert isinstance(result, str)

    def test_saves_to_file_when_output_given(self, tmp):
        src = _make_pdf(tmp / "src.pdf", 1)
        out = tmp / "text.txt"
        from tools.core.files import extract_text_from_pdf
        result = extract_text_from_pdf(str(src), str(out))
        assert "Successfully" in result
        assert out.exists()


# ---------------------------------------------------------------------------
# process_image
# ---------------------------------------------------------------------------

class TestProcessImage:
    def test_convert_png_to_jpg(self, tmp):
        src = _make_image(tmp / "img.png")
        out = tmp / "img.jpg"
        from tools.core.files import process_image
        result = process_image("convert", str(src), str(out))
        assert "Successfully" in result
        assert out.exists()

    def test_resize_by_width(self, tmp):
        src = _make_image(tmp / "img.png", size=(200, 100))
        out = tmp / "resized.png"
        from tools.core.files import process_image
        result = process_image("resize", str(src), str(out), width=50)
        assert "Successfully" in result
        resized = Image.open(str(out))
        assert resized.size[0] == 50

    def test_resize_requires_dimension(self, tmp):
        src = _make_image(tmp / "img.png")
        from tools.core.files import process_image
        result = process_image("resize", str(src), str(tmp / "out.png"))
        assert "Error" in result

    def test_compress_produces_jpg(self, tmp):
        src = _make_image(tmp / "img.png", size=(500, 500))
        out = tmp / "compressed.jpg"
        from tools.core.files import process_image
        result = process_image("compress", str(src), str(out), target_size_kb=50)
        assert out.exists()
        assert "Compressed" in result

    def test_unknown_operation(self, tmp):
        src = _make_image(tmp / "img.png")
        from tools.core.files import process_image
        result = process_image("flip", str(src), str(tmp / "out.png"))
        assert "Unknown" in result

    def test_convert_rgba_to_jpg_strips_alpha(self, tmp):
        src = _make_image(tmp / "img.png", mode="RGBA", color=(255, 0, 0, 128))
        out = tmp / "out.jpg"
        from tools.core.files import process_image
        result = process_image("convert", str(src), str(out))
        assert "Successfully" in result
        assert out.exists()


# ---------------------------------------------------------------------------
# images_to_pdf
# ---------------------------------------------------------------------------

class TestImagesToPdf:
    def test_single_image(self, tmp):
        img = _make_image(tmp / "img.png")
        out = tmp / "out.pdf"
        from tools.core.files import images_to_pdf
        result = images_to_pdf(str(img), str(out))
        assert "Successfully" in result
        assert out.exists()

    def test_multiple_images(self, tmp):
        imgs = [_make_image(tmp / f"img{i}.png", color=c) for i, c in enumerate(["red", "blue", "green"])]
        out = tmp / "out.pdf"
        from tools.core.files import images_to_pdf
        result = images_to_pdf(",".join(str(p) for p in imgs), str(out))
        assert "3 image" in result

    def test_missing_image_returns_error(self, tmp):
        from tools.core.files import images_to_pdf
        result = images_to_pdf(str(tmp / "nope.png"), str(tmp / "out.pdf"))
        assert "not found" in result


# ---------------------------------------------------------------------------
# batch_convert_images
# ---------------------------------------------------------------------------

class TestBatchConvertImages:
    def test_converts_images_in_dir(self, tmp):
        src = tmp / "src"
        src.mkdir()
        out = tmp / "out"
        for i in range(3):
            _make_image(src / f"img{i}.png")
        from tools.core.files import batch_convert_images
        result = batch_convert_images(str(src), str(out), output_format="jpg")
        assert "3 images converted" in result
        assert len(list(out.glob("*.jpg"))) == 3


class TestBatchConvertKeepsFiles:
    def test_existing_images_are_not_replaced(self, tmp):
        _make_image(tmp / "a.png")
        _make_image(tmp / "c.png")
        (tmp / "a.jpg").write_bytes(b"another picture")
        from tools.core.files import batch_convert_images
        result = batch_convert_images(str(tmp), str(tmp), "jpg")
        assert (tmp / "a.jpg").read_bytes() == b"another picture"
        assert (tmp / "c.jpg").exists()
        assert "1 images converted" in result and "2 skipped" in result


# ---------------------------------------------------------------------------
# batch_rename_files
# ---------------------------------------------------------------------------

class TestBatchRenameFiles:
    def test_preview_does_not_rename(self, tmp):
        (tmp / "file_a.txt").write_text("x")
        (tmp / "file_b.txt").write_text("x")
        from tools.core.files import batch_rename_files
        batch_rename_files(str(tmp), "file", "item_{n}", preview_only=True)
        assert (tmp / "file_a.txt").exists()

    def test_actual_rename(self, tmp):
        (tmp / "img_1.jpg").write_text("x")
        (tmp / "img_2.jpg").write_text("x")
        from tools.core.files import batch_rename_files
        result = batch_rename_files(str(tmp), "img", "photo_{n}", preview_only=False)
        assert "Renamed" in result
        assert (tmp / "photo_001.jpg").exists()

    def test_no_match_returns_message(self, tmp):
        (tmp / "hello.txt").write_text("x")
        from tools.core.files import batch_rename_files
        result = batch_rename_files(str(tmp), "zzz", "new_{n}", preview_only=True)
        assert "No files matched" in result

    def test_date_substitution(self, tmp):
        (tmp / "report_old.txt").write_text("x")
        from tools.core.files import batch_rename_files
        result = batch_rename_files(str(tmp), "report", "{date}_report", preview_only=True)
        assert "Would rename" in result

    @pytest.mark.parametrize("preview_only", [True, False])
    def test_two_files_with_the_same_new_name_change_nothing(self, tmp, preview_only):
        (tmp / "img_1.jpg").write_text("1")
        (tmp / "img_2.jpg").write_text("2")
        from tools.core.files import batch_rename_files
        assert batch_rename_files(str(tmp), "img", "trip", preview_only).startswith("Error")
        assert sorted(p.name for p in tmp.iterdir()) == ["img_1.jpg", "img_2.jpg"]

    def test_name_of_another_file_is_not_taken(self, tmp):
        (tmp / "img_1.jpg").write_text("1")
        (tmp / "trip.jpg").write_text("keep")
        from tools.core.files import batch_rename_files
        assert batch_rename_files(str(tmp), "img", "trip", False).startswith("Error")
        assert (tmp / "trip.jpg").read_text() == "keep"

    def test_renumbering_can_reuse_freed_names(self, tmp):
        (tmp / "img_002.jpg").write_text("2")
        (tmp / "img_003.jpg").write_text("3")
        from tools.core.files import batch_rename_files
        assert "Renamed 2" in batch_rename_files(str(tmp), "img", "img_{n}", False)
        assert [(tmp / f"img_00{i}.jpg").read_text() for i in (1, 2)] == ["2", "3"]


# ---------------------------------------------------------------------------
# move_or_copy_files and delete_files
# ---------------------------------------------------------------------------

@pytest.fixture
def files(tmp):
    """Three files and a folder, with DeskGenie's config somewhere else."""
    for name in ("a.csv", "b.csv", "notes.txt", "old/x.txt"):
        (tmp / name).parent.mkdir(exist_ok=True)
        (tmp / name).write_text(name)
    with patch("tools.desktop_tools.get_config_path", return_value=tmp / "app" / "config.json"):
        yield tmp


def _tree(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


class TestFindFiles:
    """The find_files tool on real files of each type."""

    @pytest.fixture
    def docs(self, tmp):
        import docx
        import openpyxl
        import pymupdf
        (tmp / "bills" / "old").mkdir(parents=True)
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72, 72), "City Power Company\nElectricity charges: 1,240")
            pdf.save(tmp / "bills" / "scan_0031.pdf")
        word = docx.Document()
        word.add_paragraph("Electricity plan comparison")
        word.save(tmp / "bills" / "Plans.docx")
        book = openpyxl.Workbook()
        book.active.append(["electricity", 1240])
        book.save(tmp / "budget.xlsx")
        (tmp / "bills" / "old" / "Electricity Bill 2024.txt").write_text("paid", encoding="utf-8")
        (tmp / "node_modules").mkdir()
        (tmp / "node_modules" / "electricity.txt").write_text("electricity")
        days = {"bills/scan_0031.pdf": "2026-03-31", "bills/Plans.docx": "2026-03-01", "budget.xlsx": "2026-04-01",
                "bills/old/Electricity Bill 2024.txt": "2024-03-05"}
        for name, day in days.items():
            modified = datetime.strptime(day + " 18:00", "%Y-%m-%d %H:%M").timestamp()
            os.utime(tmp / name, (modified, modified))
        return tmp

    def _find(self, folder, **conditions):
        """Return the result and the names of the files in it."""
        from tools.desktop_tools import find_files
        result = find_files.invoke({"folder": str(folder), **conditions})
        return result, [Path(line.rsplit(" (", 1)[0]).name for line in result.splitlines() if line.startswith(str(folder))]

    @pytest.mark.parametrize("conditions, names", [
        ({"name": "bill electricity"}, ["Electricity Bill 2024.txt"]),
        ({"name": "*.DOCX"}, ["Plans.docx"]),
        ({"extensions": "pdf, .xlsx"}, ["budget.xlsx", "scan_0031.pdf"]),
        ({"text": "electricity"}, ["budget.xlsx", "scan_0031.pdf", "Plans.docx"]),
        ({"text": "ELECTRICITY company"}, ["scan_0031.pdf"]),
        ({"modified_from": "2026-03-01", "modified_to": "2026-03-31"}, ["scan_0031.pdf", "Plans.docx"]),
        ({"text": "electricity", "extensions": "pdf", "modified_from": "2026-04-01"}, []),
    ])
    def test_conditions(self, docs, conditions, names):
        assert self._find(docs, **conditions)[1] == names

    def test_code_is_searched_only_when_asked_for(self, docs):
        (docs / "bill.py").write_text("electricity = 1")
        assert "bill.py" not in self._find(docs, text="electricity")[1]
        assert self._find(docs, text="electricity", extensions="py")[1] == ["bill.py"]

    def test_shows_the_matching_text(self, docs):
        assert "Electricity charges: 1,240" in self._find(docs, text="charges")[0]

    @pytest.mark.parametrize("conditions", [{}, {"name": "a", "modified_from": "March"}])
    def test_bad_requests(self, docs, conditions):
        assert self._find(docs, **conditions)[0].startswith("Error")

    def test_folder_must_exist(self, docs):
        assert self._find(docs / "gone", name="a")[0].startswith("Error")
        assert "not a full path" in self._find("some folder", name="a")[0]

    def test_unreadable_files_are_counted(self, docs):
        (docs / "locked.pdf").write_text("not a pdf")
        assert "1 files that are too large, locked" in self._find(docs, text="electricity")[0]

    @pytest.mark.skipif(os.name != "nt", reason="Windows only")
    def test_cloud_only_files_are_not_downloaded(self, docs):
        from tools.core import files as core
        with patch.object(core, "_ONLINE_ONLY", 0xFFFFFFFF), patch.object(core, "_searchable_text") as read:
            result = core.find_files(str(docs), text="electricity", extensions="pdf")
        read.assert_not_called()
        assert "only in the cloud" in result

    @pytest.mark.skipif(os.name != "nt", reason="Windows only")
    def test_folder_links_are_not_followed(self, docs):
        import _winapi
        _winapi.CreateJunction(str(docs), str(docs / "loop"))
        assert self._find(docs, name="*.docx")[1] == ["Plans.docx"]

    def test_limits_are_reported(self, docs):
        from tools.core.files import find_files
        assert "and 3 more" in find_files(str(docs), modified_from="2020-01-01", max_results=1)
        assert "Stopped at 1 files" in find_files(str(docs), text="electricity", max_results=1)
        assert "Not finished" in find_files(str(docs), text="electricity", max_seconds=-1)


class TestMoveOrCopyFiles:
    def _run(self, operation, paths, folder, new_name=""):
        from tools.desktop_tools import move_or_copy_files
        return move_or_copy_files.invoke({"operation": operation, "paths": [str(p) for p in paths],
                                          "destination_folder": str(folder), "new_name": new_name})

    def test_move_with_a_wildcard(self, files):
        assert self._run("move", [files / "*.csv"], files / "data").startswith("Moved 2")
        assert _tree(files) == ["data/a.csv", "data/b.csv", "notes.txt", "old/x.txt"]

    def test_copy_a_file_and_a_folder(self, files):
        assert self._run("copy", [files / "a.csv", files / "old"], files / "backup").startswith("Copied 2")
        assert _tree(files) == ["a.csv", "b.csv", "backup/a.csv", "backup/old/x.txt", "notes.txt", "old/x.txt"]

    def test_rename_keeps_the_extension(self, files):
        self._run("move", [files / "a.csv"], files, "sales")
        assert (files / "sales.csv").read_text() == "a.csv"

    @pytest.mark.parametrize("operation", ["move", "copy"])
    def test_existing_file_is_never_replaced(self, files, operation):
        (files / "old" / "b.csv").write_text("keep")
        before = _tree(files)
        assert "already exists" in self._run(operation, [files / "*.csv"], files / "old")
        assert _tree(files) == before
        assert (files / "old" / "b.csv").read_text() == "keep"

    def test_two_items_with_the_same_name(self, files):
        (files / "a.csv").replace(files / "old" / "b.csv")
        assert "already exists" in self._run("move", [files / "b.csv", files / "old" / "b.csv"], files / "new")
        assert not (files / "new").exists()

    @pytest.mark.parametrize("operation", ["move", "copy"])
    def test_folder_cannot_go_inside_itself(self, files, operation):
        assert "inside itself" in self._run(operation, [files / "old"], files / "old" / "sub")
        assert _tree(files / "old") == ["x.txt"]

    @pytest.mark.parametrize("operation, paths, folder, new_name", [
        ("delete", ["a.csv"], "new", ""),
        ("move", ["gone.csv"], "new", ""),
        ("move", ["a.csv", "b.csv"], "new", "one"),
        ("move", ["a.csv"], "new", "../up.csv"),
        ("move", ["a.csv"], "notes.txt", ""),
    ])
    def test_bad_requests_change_nothing(self, files, operation, paths, folder, new_name):
        before = _tree(files)
        assert self._run(operation, [files / p for p in paths], files / folder, new_name).startswith("Error")
        assert _tree(files) == before

    def test_relative_path_is_refused(self, files):
        assert "not a full path" in self._run("move", ["a.csv"], files / "new")

    def test_folder_aliases(self, files):
        with patch("tools.desktop_tools.resolve_path_alias", side_effect=lambda a: files if a == "work" else None):
            self._run("move", ["work/a.csv"], "work/data")
        assert (files / "data" / "a.csv").exists()

    def test_own_config_cannot_be_copied_or_moved(self, files):
        (files / "app").mkdir()
        (files / "app" / "config.json").write_text("secret")
        for path in (files / "app" / "config.json", files / "app", files):
            assert "own settings" in self._run("copy", [path], files.parent / "elsewhere")

    def test_failure_partway_says_what_was_done(self, files):
        with patch("tools.core.files.shutil.move", side_effect=[None, PermissionError("in use")]):
            result = self._run("move", [files / "*.csv"], files / "data")
        assert "Stopped after 1 of 2" in result and "in use" in result and "a.csv ->" in result


class TestDeleteFiles:
    def _run(self, paths, answer):
        """Delete with the user's answer. Returns the result, the question shown and what was recycled."""
        from tools import desktop_tools as dt
        questions, recycled = [], []

        def ask(question):
            questions.append(question)
            return answer
        with patch.object(dt, "ask_user", ask), patch.object(dt, "recycle", recycled.append):
            result = dt.delete_files.invoke({"paths": [str(p) for p in paths]})
        return result, questions, recycled

    def test_yes_recycles_what_was_shown(self, files):
        result, questions, recycled = self._run([files / "*.csv", files / "old"], True)
        assert [Path(p).name for p in recycled] == ["a.csv", "b.csv", "old"]
        assert "3 items" in questions[0] and "a.csv" in questions[0] and "folder with 1 files" in questions[0]
        assert "Recycle Bin" in result

    @pytest.mark.parametrize("answer", [False, None])
    def test_without_a_yes_nothing_is_deleted(self, files, answer):
        result, _, recycled = self._run([files / "a.csv"], answer)
        assert recycled == [] and "othing was deleted" in result

    def test_long_list_shows_how_many_are_hidden(self, files):
        for i in range(25):
            (files / f"{i}.tmp").write_text("x")
        _, questions, recycled = self._run([files / "*.tmp"], True)
        assert len(recycled) == 25
        assert "25 items" in questions[0] and "and 5 more" in questions[0]

    def test_file_inside_a_listed_folder_is_not_deleted_twice(self, files):
        assert len(self._run([files / "old" / "x.txt", files / "old"], True)[2]) == 1

    def test_one_failure_does_not_hide_the_rest(self, files):
        from tools import desktop_tools as dt
        with patch.object(dt, "ask_user", return_value=True), \
             patch.object(dt, "recycle", side_effect=[OSError("in use"), None]):
            result = dt.delete_files.invoke({"paths": [str(files / "*.csv")]})
        assert "Could not move 1 item" in result and "a.csv: in use" in result and "b.csv" in result

    def test_missing_config_or_drive_never_reaches_the_user(self, files):
        for path in (files / "gone.txt", files, Path(files.resolve().anchor)):
            result, questions, recycled = self._run([path], True)
            assert result.startswith("Error") and not questions and not recycled


class TestAskBeforeReplacing:
    """Every tool that saves to a named file asks first if that would replace something."""

    def _run(self, tool, args, answer):
        """Run a tool with the user's answer. Returns the result and the questions shown."""
        questions = []

        def ask(question):
            questions.append(question)
            return answer
        with patch("utils.confirmation.ask_user", ask):
            return tool.invoke(args), questions

    @pytest.mark.parametrize("name, args", [
        ("pdf_edit_pages", {"operation": "extract", "input_pdf": "in", "output_pdf": "OUT", "page_range": "1"}),
        ("pdf_edit_pages", {"operation": "delete", "input_pdf": "in", "output_pdf": "OUT", "page_range": "1"}),
        ("pdf_merge", {"pdf_files": "in", "output_pdf": "OUT"}),
        ("process_image", {"operation": "convert", "input_image": "in", "output_image": "OUT"}),
        ("process_image", {"operation": "resize", "input_image": "in", "output_image": "OUT", "width": 5}),
        ("process_image", {"operation": "compress", "input_image": "in", "output_image": "OUT"}),
        ("images_to_pdf", {"image_files": "in", "output_pdf": "OUT"}),
        ("word_to_pdf", {"input_docx": "in", "output_pdf": "OUT"}),
        ("ocr_image", {"input_image": "in", "output_txt": "OUT"}),
        ("video_to_audio", {"input_video": "in", "output_audio": "OUT"}),
        ("compress_video", {"input_video": "in", "output_video": "OUT"}),
    ])
    def test_core_runs_only_after_a_yes(self, tmp, name, args):
        from tools import desktop_tools as dt
        out = tmp / "out.file"
        out.write_text("old")
        args = {key: str(out) if value == "OUT" else value for key, value in args.items()}
        for answer, runs in ((True, True), (False, False), (None, False)):
            with patch.object(dt, "_core") as core:
                _, questions = self._run(getattr(dt, name), args, answer)
            assert bool(core.method_calls) is runs
            assert len(questions) == 1 and "Replace this file?" in questions[0] and str(out) in questions[0]

    def test_yes_replaces_and_no_keeps(self, tmp):
        from tools.desktop_tools import pdf_merge
        args = {"pdf_files": str(_make_pdf(tmp / "in.pdf", 2)), "output_pdf": str(_make_pdf(tmp / "out.pdf", 1))}
        assert "did not approve" in self._run(pdf_merge, args, False)[0]
        assert len(PdfReader(tmp / "out.pdf").pages) == 1
        assert "Successfully" in self._run(pdf_merge, args, True)[0]
        assert len(PdfReader(tmp / "out.pdf").pages) == 2

    def test_new_file_asks_nothing(self, tmp):
        from tools.desktop_tools import pdf_merge
        args = {"pdf_files": str(_make_pdf(tmp / "in.pdf")), "output_pdf": str(tmp / "out.pdf")}
        result, questions = self._run(pdf_merge, args, None)
        assert "Successfully" in result and questions == []

    @pytest.mark.parametrize("name, made", [("pdf_split", "in_part{}.pdf"), ("pdf_to_images", "in_page{}.png")])
    def test_many_files_are_one_question(self, tmp, name, made):
        from tools import desktop_tools as dt
        kept = [tmp / made.format(n) for n in (1, 3, 9)]  # 9 is beyond the last page
        for path in kept:
            path.write_text("old")
        args = {"input_pdf": str(_make_pdf(tmp / "in.pdf", 3)), "output_dir": str(tmp)}
        _, questions = self._run(getattr(dt, name), args, False)
        assert len(questions) == 1 and "Replace these 2 files?" in questions[0]
        assert all(path.read_text() == "old" for path in kept) and not (tmp / made.format(2)).exists()
        assert "Successfully" in self._run(getattr(dt, name), args, True)[0]
        assert kept[0].read_bytes() != b"old" and kept[2].read_text() == "old"

    @pytest.mark.parametrize("source", ["a.docx", "."])
    def test_word_to_pdf_into_a_folder(self, tmp, source):
        from tools import desktop_tools as dt
        for name in ("a.docx", "a.pdf", "other.pdf"):
            (tmp / name).write_text("old")
        with patch.object(dt, "_core") as core:
            _, questions = self._run(dt.word_to_pdf, {"input_docx": str(tmp / source), "output_pdf": str(tmp)}, False)
        assert not core.method_calls
        assert len(questions) == 1 and "a.pdf" in questions[0] and "other.pdf" not in questions[0]


# ---------------------------------------------------------------------------
# organize_files_by_type
# ---------------------------------------------------------------------------

class TestOrganizeFilesByType:
    def test_organize_by_extension(self, tmp):
        (tmp / "a.txt").write_text("x")
        (tmp / "b.txt").write_text("x")
        (tmp / "c.py").write_text("x")
        from tools.core.files import organize_files_by_type
        result = organize_files_by_type(str(tmp), organize_by="extension")
        assert "Organization complete" in result
        assert (tmp / "TXT" / "a.txt").exists()
        assert (tmp / "PY" / "c.py").exists()

    def test_organize_by_type(self, tmp):
        _make_image(tmp / "photo.png")
        (tmp / "doc.pdf").write_bytes(b"%PDF-1.0\n")
        from tools.core.files import organize_files_by_type
        organize_files_by_type(str(tmp), organize_by="type")
        assert (tmp / "Images" / "photo.png").exists()
        assert (tmp / "Documents" / "doc.pdf").exists()

    def test_existing_file_is_never_overwritten(self, tmp):
        (tmp / "TXT").mkdir()
        (tmp / "TXT" / "a.txt").write_text("old")
        (tmp / "a.txt").write_text("new")
        (tmp / "b.txt").write_text("b")
        from tools.core.files import organize_files_by_type
        result = organize_files_by_type(str(tmp))
        assert (tmp / "TXT" / "a.txt").read_text() == "old"
        assert (tmp / "a.txt").read_text() == "new"
        assert (tmp / "TXT" / "b.txt").exists()
        assert "Not moved" in result and "TXT/a.txt" in result


# ---------------------------------------------------------------------------
# find_duplicate_files
# ---------------------------------------------------------------------------

class TestFindDuplicateFiles:
    def test_finds_same_size_files(self, tmp):
        (tmp / "a.txt").write_text("hello")
        (tmp / "b.txt").write_text("world")
        from tools.core.files import find_duplicate_files
        result = find_duplicate_files(str(tmp), by_content=False)
        assert "Group" in result

    def test_finds_identical_content(self, tmp):
        content = b"identical content"
        (tmp / "a.bin").write_bytes(content)
        (tmp / "b.bin").write_bytes(content)
        from tools.core.files import find_duplicate_files
        result = find_duplicate_files(str(tmp), by_content=True)
        assert "Group" in result

    def test_no_duplicates(self, tmp):
        (tmp / "a.txt").write_text("aaa")
        (tmp / "b.txt").write_text("bb")
        from tools.core.files import find_duplicate_files
        result = find_duplicate_files(str(tmp), by_content=True)
        assert "No duplicate" in result


# ---------------------------------------------------------------------------
# list_directory
# ---------------------------------------------------------------------------

class TestListDirectory:
    def test_lists_files_and_dirs(self, tmp):
        (tmp / "file.txt").write_text("x")
        (tmp / "subdir").mkdir()
        from tools.core.files import list_directory
        result = list_directory(str(tmp))
        assert "file.txt" in result
        assert "subdir" in result

    def test_recursive(self, tmp):
        sub = tmp / "sub"
        sub.mkdir()
        (sub / "nested.txt").write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(tmp), recursive=True)
        assert "nested.txt" in result

    def test_nonexistent_returns_error(self, tmp):
        from tools.core.files import list_directory
        result = list_directory(str(tmp / "nope"))
        assert "does not exist" in result

    def test_not_a_directory(self, tmp):
        f = tmp / "file.txt"
        f.write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(f))
        assert "Not a directory" in result

    def test_empty_directory(self, tmp):
        empty = tmp / "empty"
        empty.mkdir()
        from tools.core.files import list_directory
        result = list_directory(str(empty))
        assert "empty" in result.lower()

    def test_non_recursive_hides_dotfiles_by_default(self, tmp):
        (tmp / ".secret").write_text("x")
        (tmp / "visible.txt").write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(tmp))
        assert "visible.txt" in result
        assert ".secret" not in result

    def test_non_recursive_can_show_hidden(self, tmp):
        (tmp / ".secret").write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(tmp), show_hidden=True)
        assert ".secret" in result

    def test_non_recursive_max_items_truncates(self, tmp):
        for i in range(3):
            (tmp / f"file{i}.txt").write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(tmp), max_items=1)
        assert "and 2 more items" in result

    def test_recursive_no_matching_files(self, tmp):
        (tmp / "a.txt").write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(tmp), recursive=True, pattern="*.pdf")
        assert "No files found" in result

    def test_recursive_max_items_truncates(self, tmp):
        for i in range(3):
            (tmp / f"file{i}.txt").write_text("x")
        from tools.core.files import list_directory
        result = list_directory(str(tmp), recursive=True, max_items=1)
        assert "and 2 more files" in result


# ---------------------------------------------------------------------------
# get_media_info
# ---------------------------------------------------------------------------

class TestGetMediaInfo:
    def test_image_info(self, tmp):
        img = _make_image(tmp / "img.png", size=(64, 48))
        from tools.core.files import get_media_info
        result = get_media_info(str(img))
        assert "64x48" in result
        assert "Image" in result

    def test_unknown_extension(self, tmp):
        f = tmp / "data.xyz"
        f.write_bytes(b"data")
        from tools.core.files import get_media_info
        result = get_media_info(str(f))
        assert "Unknown" in result


# ---------------------------------------------------------------------------
# ocr_image — test the Tesseract-unavailable path
# ---------------------------------------------------------------------------

class TestOcrImage:
    def test_returns_error_when_tesseract_unavailable(self, tmp):
        import tools.core.files as files_module
        original = files_module.TESSERACT_AVAILABLE
        files_module.TESSERACT_AVAILABLE = False
        try:
            img = _make_image(tmp / "img.png")
            result = files_module.ocr_image(str(img))
            assert "Error" in result
            assert "Tesseract" in result
        finally:
            files_module.TESSERACT_AVAILABLE = original

    def test_ocr_success_returns_text(self, tmp):
        import tools.core.files as files_module
        img = _make_image(tmp / "img.png")
        with patch.object(files_module, "TESSERACT_AVAILABLE", True), \
             patch.object(files_module.pytesseract, "image_to_string", return_value="detected text"):
            result = files_module.ocr_image(str(img), language="eng")
        assert result == "detected text"

    def test_ocr_success_writes_output_file(self, tmp):
        import tools.core.files as files_module
        img = _make_image(tmp / "img.png")
        out = tmp / "ocr.txt"
        with patch.object(files_module, "TESSERACT_AVAILABLE", True), \
             patch.object(files_module.pytesseract, "image_to_string", return_value="detected text"):
            result = files_module.ocr_image(str(img), output_txt=str(out))
        assert "Successfully" in result
        assert out.read_text(encoding="utf-8") == "detected text"


class TestWordToPdf:
    def test_success(self):
        from tools.core.files import word_to_pdf
        with patch("tools.core.files.docx_to_pdf_convert") as mock_convert:
            result = word_to_pdf("in.docx", "out.pdf")
        mock_convert.assert_called_once_with("in.docx", "out.pdf")
        assert "Successfully" in result

    def test_failure_returns_error(self):
        from tools.core.files import word_to_pdf
        with patch("tools.core.files.docx_to_pdf_convert", side_effect=RuntimeError("word missing")):
            result = word_to_pdf("in.docx", "out.pdf")
        assert "word missing" in result


@pytest.fixture(scope="module")
def movie(tmp_path_factory):
    """A real 20-second video with sound: blue, and red for the last 5 seconds."""
    import numpy as np
    from moviepy import AudioClip, VideoClip
    blue, red = (np.full((64, 64, 3), color, dtype=np.uint8) for color in ((0, 0, 255), (255, 0, 0)))
    sound = AudioClip(lambda t: np.sin(440 * 2 * np.pi * np.array(t)), duration=20, fps=44100)
    path = tmp_path_factory.mktemp("media") / "movie.mp4"
    VideoClip(lambda t: red if t >= 15 else blue, duration=20).with_audio(sound).write_videofile(
        str(path), fps=5, preset="ultrafast", logger=None)
    return path


class TestMediaTools:
    @pytest.mark.parametrize("ext", ["mp3", "wav", "aac", "m4a"])
    def test_video_to_audio_success(self, tmp, movie, ext):
        from moviepy import AudioFileClip
        from tools.core.files import video_to_audio
        out = tmp / f"out.{ext}"
        assert "Successfully" in video_to_audio(str(movie), str(out))
        with AudioFileClip(str(out)) as audio:
            assert audio.duration == pytest.approx(20, abs=0.5)

    def test_video_to_audio_no_audio(self):
        from tools.core.files import video_to_audio
        fake_video = MagicMock(audio=None)
        with patch("tools.core.files.VideoFileClip", return_value=fake_video):
            result = video_to_audio("silent.mp4", "out.mp3")
        fake_video.close.assert_called_once()
        assert "no audio" in result.lower()

    @pytest.mark.parametrize("out_name", ["out.mp4", "in.mp4"])
    def test_compress_video_success(self, tmp, movie, out_name):
        from moviepy import VideoFileClip
        from tools.core.files import compress_video
        shutil.copy(movie, tmp / "in.mp4")
        assert "Compressed" in compress_video(str(tmp / "in.mp4"), str(tmp / out_name), target_size_mb=1)
        assert {path.name for path in tmp.iterdir()} == {"in.mp4", out_name}
        with VideoFileClip(str(tmp / out_name)) as video:
            assert video.duration == pytest.approx(20, abs=0.5) and video.audio
            red, _, blue = video.get_frame(18)[32, 32]
            assert red > 200 and blue < 50

    def test_compress_video_failure_keeps_the_old_file(self, tmp, movie):
        from tools.core.files import compress_video
        shutil.copy(movie, tmp / "in.mp4")
        (tmp / "out.mp4").write_text("old")
        with patch("tools.core.files.VideoFileClip.write_videofile", side_effect=OSError("disk full")):
            assert "disk full" in compress_video(str(tmp / "in.mp4"), str(tmp / "out.mp4"))
        assert (tmp / "out.mp4").read_text() == "old" and len(list(tmp.iterdir())) == 2

    def test_compress_video_low_bitrate_floor(self):
        from tools.core.files import compress_video
        fake_video = MagicMock(duration=10_000)
        with patch("tools.core.files.VideoFileClip", return_value=fake_video), \
             patch("tools.core.files.os.path.getsize", side_effect=[10 * 1024 * 1024, 4 * 1024 * 1024]):
            compress_video("in.mp4", "out.mp4", target_size_mb=1)
        assert fake_video.write_videofile.call_args.kwargs["bitrate"] == "100000"

    def test_get_media_info_video(self, tmp):
        from tools.core.files import get_media_info
        video_path = tmp / "movie.mp4"
        video_path.write_bytes(b"video")
        fake_video = MagicMock(duration=3.5, size=(1920, 1080), fps=30, audio=object())
        with patch("tools.core.files.VideoFileClip", return_value=fake_video):
            result = get_media_info(str(video_path))
        assert "Type: Video" in result
        assert "1920x1080" in result
        fake_video.close.assert_called_once()

    def test_get_media_info_audio(self, tmp):
        from tools.core.files import get_media_info
        audio_path = tmp / "audio.mp3"
        audio_path.write_bytes(b"audio")
        fake_audio = MagicMock(duration=2.0)
        with patch("tools.core.files.AudioFileClip", return_value=fake_audio):
            result = get_media_info(str(audio_path))
        assert "Type: Audio" in result
        assert "2.0 seconds" in result
        fake_audio.close.assert_called_once()


# ---------------------------------------------------------------------------
# pdf_to_images
# ---------------------------------------------------------------------------

class TestPdfToImages:
    @pytest.mark.parametrize("pages, names", [(1, ": src_page1.png"), (3, ": src_page1.png to src_page3.png")])
    def test_converts_to_png_and_names_the_files(self, tmp, pages, names):
        import pymupdf
        doc = pymupdf.open()
        for _ in range(pages):
            doc.new_page(width=72, height=72)
        pdf_path = tmp / "src.pdf"
        doc.save(str(pdf_path))
        doc.close()
        out_dir = tmp / "images"
        from tools.core.files import pdf_to_images
        result = pdf_to_images(str(pdf_path), str(out_dir))
        assert "Successfully" in result
        assert result.endswith(names)
        assert len(list(out_dir.glob("*.png"))) == pages

    def test_invalid_path_returns_error(self, tmp):
        from tools.core.files import pdf_to_images
        result = pdf_to_images(str(tmp / "nope.pdf"), str(tmp / "out"))
        assert "Error" in result


# ---------------------------------------------------------------------------
# process_image — missing branches
# ---------------------------------------------------------------------------

class TestProcessImageMissingBranches:
    def test_resize_both_dimensions_thumbnail(self, tmp):
        src = _make_image(tmp / "img.png", size=(200, 200))
        out = tmp / "resized.png"
        from tools.core.files import process_image
        result = process_image("resize", str(src), str(out), width=50, height=50)
        assert "Successfully" in result

    def test_resize_maintain_aspect_false(self, tmp):
        src = _make_image(tmp / "img.png", size=(200, 100))
        out = tmp / "resized.png"
        from tools.core.files import process_image
        result = process_image("resize", str(src), str(out), width=50, height=80, maintain_aspect=False)
        assert "Successfully" in result
        resized = Image.open(str(out))
        assert resized.size == (50, 80)

    def test_resize_height_only(self, tmp):
        src = _make_image(tmp / "img.png", size=(200, 100))
        out = tmp / "resized.png"
        from tools.core.files import process_image
        result = process_image("resize", str(src), str(out), height=50)
        assert "Successfully" in result


# ---------------------------------------------------------------------------
# tools/desktop_tools.py — wrapper quick wins via .func
# ---------------------------------------------------------------------------

class TestDesktopToolWrappers:
    @pytest.mark.parametrize("operation", ["extract", "delete"])
    def test_pdf_edit_pages_delegates_to_core(self, operation):
        from tools import desktop_tools as dt
        with patch.object(dt._core, f"pdf_{operation}_pages", return_value="ok") as mock_core:
            result = dt.pdf_edit_pages.func(operation, "in.pdf", "out.pdf", "1-2")
        mock_core.assert_called_once_with("in.pdf", "out.pdf", "1-2")
        assert result == "ok"

    def test_pdf_edit_pages_unknown_operation(self):
        from tools import desktop_tools as dt
        assert dt.pdf_edit_pages.func("rotate", "in.pdf", "out.pdf", "1").startswith("Error")

    def test_process_image_converts_a_folder(self, tmp):
        from tools import desktop_tools as dt
        with patch.object(dt._core, "batch_convert_images", return_value="ok") as mock_core:
            assert dt.process_image.func("convert", str(tmp), "out", quality=77, folder_format="webp") == "ok"
        mock_core.assert_called_once_with(str(tmp), "out", "webp", 77)

    def test_pdf_merge_delegates_to_core(self):
        from tools import desktop_tools as dt
        with patch.object(dt._core, "pdf_merge", return_value="ok") as mock_core:
            result = dt.pdf_merge.func("a.pdf,b.pdf", "out.pdf")
        mock_core.assert_called_once_with("a.pdf,b.pdf", "out.pdf")
        assert result == "ok"

    def test_pdf_split_delegates_to_core(self):
        from tools import desktop_tools as dt
        with patch.object(dt._core, "pdf_split", return_value="ok") as mock_core:
            result = dt.pdf_split.func("in.pdf", "out", 3)
        mock_core.assert_called_once_with("in.pdf", "out", 3, dt.refuse_replacing)
        assert result == "ok"

    def test_pdf_to_images_uses_preference_when_dpi_omitted(self):
        from tools import desktop_tools as dt
        with patch("utils.user_config.get_preference", return_value=144) as mock_pref, \
             patch.object(dt._core, "pdf_to_images", return_value="ok") as mock_core:
            result = dt.pdf_to_images.func("in.pdf", "out", "jpg")
        mock_pref.assert_called_once_with("pdf_dpi", 200)
        mock_core.assert_called_once_with("in.pdf", "out", "jpg", 144, dt.refuse_replacing)
        assert result == "ok"

    def test_process_image_uses_preference_when_quality_omitted(self):
        from tools import desktop_tools as dt
        with patch("utils.user_config.get_preference", return_value=72) as mock_pref, \
             patch.object(dt._core, "process_image", return_value="ok") as mock_core:
            result = dt.process_image.func("convert", "in.png", "out.jpg")
        mock_pref.assert_called_once_with("image_quality", 85)
        mock_core.assert_called_once_with("convert", "in.png", "out.jpg", None, None, 72, 500, True)
        assert result == "ok"

    def test_image_and_file_wrappers_delegate_to_core(self):
        from tools import desktop_tools as dt
        cases = [
            (dt.images_to_pdf, "images_to_pdf", ("a.png,b.png", "out.pdf")),
            (dt.batch_rename_files, "batch_rename_files", ("dir", "old", "new", False)),
            (dt.organize_files_by_type, "organize_files_by_type", ("dir", "date")),
            (dt.find_duplicate_files, "find_duplicate_files", ("dir", True)),
            (dt.word_to_pdf, "word_to_pdf", ("in.docx", "out.pdf")),
            (dt.ocr_image, "ocr_image", ("in.png", "out.txt", "eng")),
            (dt.video_to_audio, "video_to_audio", ("in.mp4", "out.mp3", "mp3")),
            (dt.compress_video, "compress_video", ("in.mp4", "out.mp4", 20)),
            (dt.get_media_info, "get_media_info", ("in.png",)),
        ]
        for tool_obj, core_name, args in cases:
            with patch.object(dt._core, core_name, return_value=core_name) as mock_core:
                assert tool_obj.func(*args) == core_name
            mock_core.assert_called_once_with(*args)

    def test_list_directory_wrapper(self, tmp):
        from tools.desktop_tools import list_directory
        result = list_directory.func(str(tmp))
        assert isinstance(result, str)

    def test_list_directory_resolves_alias_before_delegating(self):
        from tools import desktop_tools as dt
        with patch("tools.desktop_tools.resolve_path_alias", return_value=Path("C:/Downloads")), \
             patch.object(dt._core, "list_directory", return_value="listed") as mock_core:
            result = dt.list_directory.func("downloads", recursive=True, pattern="*.txt", show_hidden=True, max_items=5)
        mock_core.assert_called_once_with(str(Path("C:/Downloads")), True, "*.txt", True, 5)
        assert result == "listed"

    def test_get_directory_home(self):
        from tools.desktop_tools import get_directory
        result = get_directory.func("home")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_get_directory_all(self):
        from tools.desktop_tools import get_directory
        result = get_directory.func("all")
        assert "User Directories" in result

    def test_get_directory_unknown(self):
        from tools.desktop_tools import get_directory
        result = get_directory.func("unknown_xyz")
        assert "Unknown" in result

    def test_get_directory_lists_configured_aliases(self):
        from tools.desktop_tools import get_directory
        with patch("utils.user_config.list_folder_aliases", return_value={"work": "C:/Work"}), \
             patch("os.path.exists", return_value=True):
            result = get_directory.func("all")
        assert "Configured Aliases" in result
        assert "work: C:/Work" in result

    def test_get_directory_returns_user_defined_alias(self, tmp):
        from tools.desktop_tools import get_directory
        with patch("tools.desktop_tools.resolve_path_alias", return_value=tmp):
            assert get_directory.func("work") == str(tmp)

    def test_get_directory_path_starting_with_an_alias(self, tmp):
        from tools.desktop_tools import get_directory
        with patch("tools.desktop_tools.resolve_path_alias", side_effect=lambda a: tmp if a == "work" else None):
            assert get_directory.func("work/sub/report.pdf") == str(tmp / "sub" / "report.pdf")

    def test_get_directory_keeps_a_full_path(self, tmp):
        from tools.desktop_tools import get_directory
        assert get_directory.func(str(tmp)) == str(tmp)


class TestGetDesktopToolsList:
    def test_returns_nonempty_list(self):
        from tools.desktop_tools import get_desktop_tools_list
        tools = get_desktop_tools_list()
        assert isinstance(tools, list)
        assert len(tools) > 0

    def test_contains_expected_tools(self):
        from tools.desktop_tools import get_desktop_tools_list
        names = {t.name for t in get_desktop_tools_list()}
        for expected in ("pdf_edit_pages", "process_image", "batch_rename_files", "find_files", "move_or_copy_files", "delete_files", "list_directory"):
            assert expected in names

    def test_ocr_tool_hidden_without_tesseract(self):
        from tools.desktop_tools import get_desktop_tools_list
        for installed, expected in ((None, False), ("tesseract", True)):
            with patch("tools.desktop_tools.shutil.which", return_value=installed):
                assert ("ocr_image" in {t.name for t in get_desktop_tools_list()}) is expected
