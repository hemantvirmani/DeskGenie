"""Unit tests for tools/core/files.py and tools/desktop_tools.py."""

import os
import shutil
import tempfile
from pathlib import Path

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


# ---------------------------------------------------------------------------
# tools/desktop_tools.py — smoke test
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# pdf_to_images (quick win — was missing from initial test pass)
# ---------------------------------------------------------------------------

class TestPdfToImages:
    def test_converts_to_png(self, tmp):
        import fitz
        doc = fitz.open()
        doc.new_page(width=72, height=72)
        pdf_path = tmp / "src.pdf"
        doc.save(str(pdf_path))
        doc.close()
        out_dir = tmp / "images"
        from tools.core.files import pdf_to_images
        result = pdf_to_images(str(pdf_path), str(out_dir))
        assert "Successfully" in result
        assert len(list(out_dir.glob("*.png"))) == 1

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
    def test_list_directory_wrapper(self, tmp):
        from tools.desktop_tools import list_directory
        result = list_directory.func(str(tmp))
        assert isinstance(result, str)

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

    def test_resolve_path_known_alias(self):
        from tools.desktop_tools import resolve_path
        result = resolve_path.func("downloads")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_resolve_path_unknown(self):
        from tools.desktop_tools import resolve_path
        result = resolve_path.func("not_an_alias_xyz")
        assert result == "not_an_alias_xyz"

    def test_get_user_preference_all(self):
        from tools.desktop_tools import get_user_preference
        result = get_user_preference.func("all")
        assert "Preferences" in result

    def test_get_user_preference_unknown_key(self):
        from tools.desktop_tools import get_user_preference
        result = get_user_preference.func("nonexistent_key")
        assert "not set" in result


class TestGetDesktopToolsList:
    def test_returns_nonempty_list(self):
        from tools.desktop_tools import get_desktop_tools_list
        tools = get_desktop_tools_list()
        assert isinstance(tools, list)
        assert len(tools) > 0

    def test_contains_expected_tools(self):
        from tools.desktop_tools import get_desktop_tools_list
        names = {t.name for t in get_desktop_tools_list()}
        for expected in ("pdf_extract_pages", "process_image", "batch_rename_files", "list_directory"):
            assert expected in names
