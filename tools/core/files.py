"""Pure file operation logic.

No LangChain, no DeskGenie decorators, no resources/ imports.
Consumed by:
  - tools/desktop_tools.py  (LangChain @tool wrappers for DeskGenie agent)
  - mcp/file_ops_server.py  (FastMCP server for external MCP clients)
"""

import fnmatch
import os
import re
import shutil
import stat
import tempfile
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Callable, Iterator, List, Optional

# PDF handling
import openpyxl
import pymupdf
from pypdf import PdfReader, PdfWriter

pymupdf.TOOLS.mupdf_display_errors(False)  # It prints about every slightly damaged PDF; real failures still raise

# Image handling
from PIL import Image
import pillow_heif

# Document handling
import docx
from docx2pdf import convert as docx_to_pdf_convert

# OCR — optional
try:
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# Video/Audio handling
try:
    from moviepy import VideoFileClip, AudioFileClip
except ImportError:
    from moviepy.editor import VideoFileClip, AudioFileClip


# ============================================================================
# PDF Tools
# ============================================================================

def pdf_extract_pages(input_pdf: str, output_pdf: str, page_range: str) -> str:
    """Extract specific pages from a PDF file and save to a new PDF.

    Args:
        input_pdf: Path to the source PDF file
        output_pdf: Path for the output PDF file
        page_range: Page range to extract (e.g., "1-3", "1,3,5", "last2", "first3")

    Returns:
        str: Success message or error description
    """
    try:
        reader = PdfReader(input_pdf)
        writer = PdfWriter()
        total_pages = len(reader.pages)
        pages_to_extract = _parse_page_range(page_range, total_pages)
        if not pages_to_extract:
            return f"Error: Invalid page range '{page_range}'. Total pages: {total_pages}"
        for page_num in pages_to_extract:
            writer.add_page(reader.pages[page_num])
        with open(output_pdf, "wb") as f:
            writer.write(f)
        return f"Successfully extracted pages {page_range} from '{input_pdf}' to '{output_pdf}' ({len(pages_to_extract)} pages)"
    except Exception as e:
        return f"Error extracting PDF pages: {e}"


def pdf_delete_pages(input_pdf: str, output_pdf: str, page_range: str) -> str:
    """Delete specific pages from a PDF file and save the result.

    Args:
        input_pdf: Path to the source PDF file
        output_pdf: Path for the output PDF file
        page_range: Page range to delete (e.g., "1-3", "1,3,5", "last2")

    Returns:
        str: Success message or error description
    """
    try:
        reader = PdfReader(input_pdf)
        writer = PdfWriter()
        total_pages = len(reader.pages)
        pages_to_delete = set(_parse_page_range(page_range, total_pages))
        if not pages_to_delete:
            return f"Error: Invalid page range '{page_range}'. Total pages: {total_pages}"
        pages_kept = 0
        for i in range(total_pages):
            if i not in pages_to_delete:
                writer.add_page(reader.pages[i])
                pages_kept += 1
        if pages_kept == 0:
            return "Error: Cannot delete all pages from PDF"
        with open(output_pdf, "wb") as f:
            writer.write(f)
        return f"Successfully deleted pages {page_range} from '{input_pdf}'. Saved to '{output_pdf}' ({pages_kept} pages remaining)"
    except Exception as e:
        return f"Error deleting PDF pages: {e}"


def pdf_merge(pdf_files: str, output_pdf: str) -> str:
    """Merge multiple PDF files into a single PDF.

    Args:
        pdf_files: Comma-separated list of PDF file paths to merge (in order)
        output_pdf: Path for the merged output PDF file

    Returns:
        str: Success message or error description
    """
    try:
        file_list = [f.strip() for f in pdf_files.split(",")]
        writer = PdfWriter()
        total_pages = 0
        for pdf_path in file_list:
            if not os.path.exists(pdf_path):
                return f"Error: File not found: {pdf_path}"
            reader = PdfReader(pdf_path)
            for page in reader.pages:
                writer.add_page(page)
                total_pages += 1
        with open(output_pdf, "wb") as f:
            writer.write(f)
        return f"Successfully merged {len(file_list)} PDFs into '{output_pdf}' ({total_pages} total pages)"
    except Exception as e:
        return f"Error merging PDFs: {e}"


def pdf_split(input_pdf: str, output_dir: str, pages_per_split: int = 1,
              refuse_replacing: Optional[Callable[[List[str]], str]] = None) -> str:
    """Split a PDF into multiple smaller PDFs.

    Args:
        input_pdf: Path to the source PDF file
        output_dir: Directory to save split PDF files
        pages_per_split: Number of pages per split file (default: 1)
        refuse_replacing: Gets the paths about to be saved; returns a message to stop, or an empty string

    Returns:
        str: Success message with number of files created
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        reader = PdfReader(input_pdf)
        total_pages = len(reader.pages)
        base_name = Path(input_pdf).stem
        starts = range(0, total_pages, pages_per_split)
        output_paths = [os.path.join(output_dir, f"{base_name}_part{n}.pdf") for n in range(1, len(starts) + 1)]
        if refuse_replacing and (refusal := refuse_replacing(output_paths)):
            return refusal
        for i, output_path in zip(starts, output_paths):
            writer = PdfWriter()
            end_page = min(i + pages_per_split, total_pages)
            for j in range(i, end_page):
                writer.add_page(reader.pages[j])
            with open(output_path, "wb") as f:
                writer.write(f)
        return f"Successfully split '{input_pdf}' into {len(output_paths)} files in '{output_dir}'"
    except Exception as e:
        return f"Error splitting PDF: {e}"


def pdf_to_images(input_pdf: str, output_dir: str, image_format: str = "png", dpi: int = 200,
                  refuse_replacing: Optional[Callable[[List[str]], str]] = None) -> str:
    """Convert PDF pages to images.

    Args:
        input_pdf: Path to the PDF file
        output_dir: Directory to save image files
        image_format: Output format - 'png' or 'jpg' (default: 'png')
        dpi: Resolution in DPI (default: 200)
        refuse_replacing: Gets the paths about to be saved; returns a message to stop, or an empty string

    Returns:
        str: Success message with number of images created
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        doc = pymupdf.open(input_pdf)
        base_name = Path(input_pdf).stem
        output_paths = [os.path.join(output_dir, f"{base_name}_page{n}.{image_format}") for n in range(1, len(doc) + 1)]
        if refuse_replacing and (refusal := refuse_replacing(output_paths)):
            return refusal
        zoom = dpi / 72
        matrix = pymupdf.Matrix(zoom, zoom)
        for page, output_path in zip(doc, output_paths):
            page.get_pixmap(matrix=matrix).save(output_path)
        doc.close()
        names = [os.path.basename(path) for path in output_paths]
        files = names[0] if len(names) == 1 else f"{names[0]} to {names[-1]}"
        return f"Successfully converted {len(output_paths)} pages to {image_format.upper()} images in '{output_dir}': {files}"
    except Exception as e:
        return f"Error converting PDF to images: {e}"


# ============================================================================
# Image Tools
# ============================================================================

def process_image(operation: str, input_image: str, output_image: str,
                  width: Optional[int] = None, height: Optional[int] = None,
                  quality: int = 85, target_size_kb: int = 500,
                  maintain_aspect: bool = True) -> str:
    """Convert, resize, or compress an image.

    Operations:
    - 'convert': Change image format. Supports HEIC, PNG, JPG, WebP, BMP, GIF, TIFF.
    - 'resize': Change image dimensions. Provide width and/or height in pixels.
    - 'compress': Reduce image file size to target_size_kb.

    Args:
        operation: 'convert', 'resize', or 'compress'
        input_image: Path to the source image
        output_image: Path for the output image
        width: Target width in pixels for resize (optional)
        height: Target height in pixels for resize (optional)
        quality: Quality for lossy formats 1-100 (default: 85)
        target_size_kb: Target file size in KB for compress (default: 500)
        maintain_aspect: Keep aspect ratio for resize (default: True)

    Returns:
        str: Success message or error description
    """
    try:
        input_ext = Path(input_image).suffix.lower()
        if input_ext in ['.heic', '.heif']:
            pillow_heif.register_heif_opener()

        if operation == "convert":
            output_ext = Path(output_image).suffix.lower()
            img = Image.open(input_image)
            if output_ext in ['.jpg', '.jpeg'] and img.mode in ['RGBA', 'P']:
                img = img.convert('RGB')
            save_kwargs = {}
            if output_ext in ['.jpg', '.jpeg']:
                save_kwargs['quality'] = quality
                save_kwargs['optimize'] = True
            elif output_ext == '.png':
                save_kwargs['optimize'] = True
            elif output_ext == '.webp':
                save_kwargs['quality'] = quality
            img.save(output_image, **save_kwargs)
            input_size = os.path.getsize(input_image) / 1024
            output_size = os.path.getsize(output_image) / 1024
            return f"Successfully converted '{input_image}' ({input_size:.1f}KB) to '{output_image}' ({output_size:.1f}KB)"

        elif operation == "resize":
            img = Image.open(input_image)
            original_size = img.size
            if width is None and height is None:
                return "Error: Must specify at least width or height"
            if maintain_aspect:
                if width and height:
                    img.thumbnail((width, height), Image.Resampling.LANCZOS)
                elif width:
                    ratio = width / img.width
                    height = int(img.height * ratio)
                    img = img.resize((width, height), Image.Resampling.LANCZOS)
                else:
                    ratio = height / img.height
                    width = int(img.width * ratio)
                    img = img.resize((width, height), Image.Resampling.LANCZOS)
            else:
                new_width = width or img.width
                new_height = height or img.height
                img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            img.save(output_image)
            return f"Successfully resized '{input_image}' from {original_size} to {img.size}"

        elif operation == "compress":
            img = Image.open(input_image)
            original_size = os.path.getsize(input_image) / 1024
            if img.mode in ['RGBA', 'P']:
                img = img.convert('RGB')
            from io import BytesIO as _BytesIO
            min_quality, max_quality, best_quality = 10, 95, 95
            while min_quality <= max_quality:
                mid_quality = (min_quality + max_quality) // 2
                buffer = _BytesIO()
                img.save(buffer, format='JPEG', quality=mid_quality, optimize=True)
                if buffer.tell() / 1024 <= target_size_kb:
                    best_quality = mid_quality
                    min_quality = mid_quality + 1
                else:
                    max_quality = mid_quality - 1
            img.save(output_image, format='JPEG', quality=best_quality, optimize=True)
            final_size = os.path.getsize(output_image) / 1024
            return f"Compressed '{input_image}' ({original_size:.1f}KB) to '{output_image}' ({final_size:.1f}KB) at quality {best_quality}"

        return f"Unknown operation: {operation}. Valid: convert, resize, compress"

    except Exception as e:
        return f"Error converting image: {e}"


def images_to_pdf(image_files: str, output_pdf: str) -> str:
    """Convert one or more images to a single PDF file.

    Args:
        image_files: Comma-separated list of image paths, or a single image path
        output_pdf: Path for the output PDF file

    Returns:
        str: Success message or error description
    """
    try:
        file_list = [f.strip() for f in image_files.split(",")]
        pillow_heif.register_heif_opener()
        images = []
        for img_path in file_list:
            if not os.path.exists(img_path):
                return f"Image file not found: {img_path}"
            img = Image.open(img_path)
            if img.mode in ['RGBA', 'P']:
                img = img.convert('RGB')
            images.append(img)
        if not images:
            return "No valid images to convert"
        first_img = images[0]
        if len(images) > 1:
            first_img.save(output_pdf, "PDF", save_all=True, append_images=images[1:])
        else:
            first_img.save(output_pdf, "PDF")
        return f"Successfully created PDF with {len(images)} image(s): {output_pdf}"
    except Exception as e:
        return f"Error converting images to PDF: {e}"


def batch_convert_images(input_dir: str, output_dir: str, output_format: str = "jpg", quality: int = 85) -> str:
    """Convert all images in a directory to a specified format.

    Args:
        input_dir: Directory containing source images
        output_dir: Directory for converted images
        output_format: Target format - 'jpg', 'png', 'webp' (default: 'jpg')
        quality: Quality for lossy formats (1-100, default: 85)

    Returns:
        str: Summary of conversion results
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        pillow_heif.register_heif_opener()
        supported_formats = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tiff', '.heic', '.heif'}
        converted = 0
        failed = 0
        skipped = 0
        for filename in os.listdir(input_dir):
            input_path = os.path.join(input_dir, filename)
            if not os.path.isfile(input_path):
                continue
            ext = Path(filename).suffix.lower()
            if ext not in supported_formats:
                continue
            try:
                output_filename = Path(filename).stem + f".{output_format}"
                output_path = os.path.join(output_dir, output_filename)
                if os.path.exists(output_path):  # it may be another picture, or this one
                    skipped += 1
                    continue
                img = Image.open(input_path)
                if output_format in ['jpg', 'jpeg'] and img.mode in ['RGBA', 'P']:
                    img = img.convert('RGB')
                save_kwargs = {'quality': quality} if output_format in ['jpg', 'jpeg', 'webp'] else {}
                img.save(output_path, **save_kwargs)
                converted += 1
            except Exception:
                failed += 1
        result = f"Batch conversion complete: {converted} images converted, {failed} failed"
        if skipped:
            result += f", {skipped} skipped because a {output_format} file with that name already exists"
        return result
    except Exception as e:
        return f"Error in batch conversion: {e}"


# ============================================================================
# File Management Tools
# ============================================================================

def batch_rename_files(directory: str, pattern: str, replacement: str, preview_only: bool = True) -> str:
    """Batch rename files in a directory using pattern matching.

    Args:
        directory: Directory containing files to rename
        pattern: Pattern to search for in filenames (supports * wildcard)
        replacement: Replacement string (use {n} for sequential numbers, {date} for date)
        preview_only: If True, only shows what would be renamed without making changes (default: True)

    Returns:
        str: List of renames (preview or completed)
    """
    try:
        import fnmatch
        files = os.listdir(directory)
        renames = []
        # Names in the folder as the renames go along, to catch clashes before touching any file
        names = {os.path.normcase(f) for f in files}
        counter = 1
        today = datetime.now().strftime("%Y%m%d")
        for filename in sorted(files):
            if fnmatch.fnmatch(filename, f"*{pattern}*") or pattern in filename:
                new_name = replacement
                new_name = new_name.replace("{n}", str(counter).zfill(3))
                new_name = new_name.replace("{date}", today)
                ext = Path(filename).suffix
                if '.' not in new_name:
                    new_name += ext
                names.remove(os.path.normcase(filename))
                if os.path.normcase(new_name) in names:
                    return (f"Error: No files were renamed. '{filename}' would become '{new_name}', "
                            "which is already taken. Use {n} in the replacement to number the files.")
                names.add(os.path.normcase(new_name))
                renames.append((filename, new_name))
                counter += 1
        if not renames:
            return f"No files matched pattern '{pattern}'"
        if not preview_only:
            for old, new in renames:
                os.rename(os.path.join(directory, old), os.path.join(directory, new))
        action = "Would rename" if preview_only else "Renamed"
        result = f"{action} {len(renames)} files:\n" + "\n".join(f"{old} -> {new}" for old, new in renames[:20])
        if len(renames) > 20:
            result += f"\n... and {len(renames) - 20} more"
        return result
    except Exception as e:
        return f"Error in batch rename: {e}"


def organize_files_by_type(source_dir: str, organize_by: str = "extension") -> str:
    """Organize files in a directory into subfolders by type or date.

    Args:
        source_dir: Directory to organize
        organize_by: Organization method - 'extension', 'date', or 'type' (default: 'extension')

    Returns:
        str: Summary of organization results
    """
    try:
        type_mapping = {
            'Images': {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.heic', '.heif', '.tiff', '.svg'},
            'Documents': {'.pdf', '.doc', '.docx', '.txt', '.rtf', '.odt', '.xls', '.xlsx', '.ppt', '.pptx'},
            'Videos': {'.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.webm'},
            'Audio': {'.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma', '.m4a'},
            'Archives': {'.zip', '.rar', '.7z', '.tar', '.gz', '.bz2'},
            'Code': {'.py', '.js', '.html', '.css', '.java', '.cpp', '.c', '.h', '.json', '.xml', '.yaml', '.yml'},
        }
        moved_counts = {}
        skipped = []
        for filename in os.listdir(source_dir):
            file_path = os.path.join(source_dir, filename)
            if not os.path.isfile(file_path):
                continue
            ext = Path(filename).suffix.lower()
            if organize_by == "extension":
                folder_name = ext[1:].upper() if ext else "NoExtension"
            elif organize_by == "date":
                mtime = datetime.fromtimestamp(os.path.getmtime(file_path))
                folder_name = mtime.strftime("%Y-%m")
            else:
                folder_name = "Other"
                for type_name, extensions in type_mapping.items():
                    if ext in extensions:
                        folder_name = type_name
                        break
            dest_dir = os.path.join(source_dir, folder_name)
            os.makedirs(dest_dir, exist_ok=True)
            dest_path = os.path.join(dest_dir, filename)
            if os.path.exists(dest_path):  # shutil.move would overwrite it
                skipped.append(f"{folder_name}/{filename}")
                continue
            shutil.move(file_path, dest_path)
            moved_counts[folder_name] = moved_counts.get(folder_name, 0) + 1
        summary = "Organization complete:\n"
        for folder, count in sorted(moved_counts.items()):
            summary += f"  {folder}: {count} files\n"
        if skipped:
            summary += f"Not moved, because these already exist ({len(skipped)}): " + ", ".join(skipped[:20])
            if len(skipped) > 20:
                summary += f" ... and {len(skipped) - 20} more"
        return summary
    except Exception as e:
        return f"Error organizing files: {e}"


# Folders that hold program files rather than the user's own
_SEARCH_SKIP_DIRS = {"appdata", "node_modules", "__pycache__", "$recycle.bin", "system volume information"}
_SEARCH_DOCUMENTS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md"}
# Opened to look for text only when asked for by type: a developer's computer has tens of thousands
_SEARCH_CODE = {".json", ".jsonl", ".log", ".py", ".js", ".html", ".xml", ".yaml", ".yml"}
_SEARCH_MAX_BYTES = 50_000_000  # Larger files are not opened to look for text
_ONLINE_ONLY = 0x400000  # FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS: opening the file would download it from OneDrive


def _is_junction(path: str) -> bool:
    """True for a Windows folder link. The home folder has some that lead into AppData, even in loops."""
    try:
        return getattr(os.lstat(path), "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)
    except OSError:
        return True


def _searchable_text(path: str, ext: str) -> str:
    """Return the text of a file whose contents can be searched."""
    if ext == ".xlsx":
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            return "\n".join(" ".join(str(cell) for cell in row if cell is not None)
                             for sheet in book.worksheets for row in sheet.iter_rows(values_only=True))
        finally:
            book.close()
    with open(path, "rb") as f:
        data = f.read()
    return document_text(data, ext) if ext in (".pdf", ".docx") else data.decode("utf-8", errors="replace")


def _parse_day(day: str) -> Optional[float]:
    """Return the start of a YYYY-MM-DD day as a timestamp, or None if no day is given."""
    return datetime.strptime(day, "%Y-%m-%d").timestamp() if day else None


def find_files(folder: str, name: str = "", text: str = "", extensions: str = "", modified_from: str = "",
               modified_to: str = "", max_results: int = 30, max_seconds: float = 60) -> str:
    """Find files in a folder and its subfolders. A file must match everything given.

    Args:
        folder: Full path of the folder to search
        name: Words the file name must contain, or a pattern with * or ?
        text: Words the contents must contain. Code and data files are searched only if extensions names their type.
        extensions: Comma-separated file types, such as 'pdf,docx'
        modified_from: First day the file may have been modified, as YYYY-MM-DD
        modified_to: Last day the file may have been modified, as YYYY-MM-DD
        max_results: Most files to list
        max_seconds: Stop searching after this long

    Returns:
        str: The files, newest first, and a note about anything that was not searched
    """
    if not os.path.isdir(folder):
        return f"Error: Folder not found: {folder}"
    try:
        first, last = _parse_day(modified_from), _parse_day(modified_to)
    except ValueError:
        return "Error: Dates must look like 2026-03-31."
    if not any((name, text, extensions, modified_from, modified_to)):
        return "Error: Give at least a name, text, file type or date to search for."
    types = {"." + e.strip().lower().lstrip("*.") for e in extensions.split(",") if e.strip()}
    name_words, text_words = name.lower().split(), text.lower().split()
    deadline = time.monotonic() + max_seconds
    out_of_time = False

    files = []
    for root, dirs, names in os.walk(folder):
        if time.monotonic() > deadline:
            out_of_time = True
            break
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in _SEARCH_SKIP_DIRS
                   and not _is_junction(os.path.join(root, d))]
        for file_name in names:
            lower = file_name.lower()
            ext = os.path.splitext(lower)[1]
            if types and ext not in types or lower.startswith("~$"):  # ~$: Office's lock files
                continue
            if "*" in name or "?" in name:
                if not fnmatch.fnmatch(lower, name.lower()):
                    continue
            elif not all(word in lower for word in name_words):
                continue
            path = os.path.join(root, file_name)
            try:
                info = os.stat(path)
            except OSError:
                continue
            if first is not None and info.st_mtime < first or last is not None and info.st_mtime >= last + 86400:
                continue
            files.append((info.st_mtime, path, ext, info))
    files.sort(key=lambda f: f[0], reverse=True)

    found, online_only, unreadable = [], 0, 0
    for modified, path, ext, info in files:
        snippet = ""
        if text_words:
            if ext not in (_SEARCH_DOCUMENTS | _SEARCH_CODE if types else _SEARCH_DOCUMENTS):
                continue
            if len(found) >= max_results:
                break
            if time.monotonic() > deadline:
                out_of_time = True
                break
            if getattr(info, "st_file_attributes", 0) & _ONLINE_ONLY:
                online_only += 1
                continue
            try:
                if info.st_size > _SEARCH_MAX_BYTES:
                    raise ValueError("too large")
                content = " ".join(_searchable_text(path, ext).split())
            except Exception:
                unreadable += 1
                continue
            lower = content.lower()
            if not all(word in lower for word in text_words):
                continue
            at = lower.find(" ".join(text_words))
            at = at if at >= 0 else lower.find(text_words[0])
            snippet = f"\n    ...{content[max(at - 60, 0):at + 140]}..."
        found.append(f"{path} ({info.st_size / 1024:.1f}KB, {datetime.fromtimestamp(modified):%Y-%m-%d}){snippet}")

    result = "\n".join(found[:max_results]) or f"No matching files found in {folder}"
    if len(found) > max_results:
        result += f"\n... and {len(found) - max_results} more, all older"
    elif text_words and len(found) == max_results:
        result += f"\nStopped at {max_results} files. Older ones may match too."
    if out_of_time:
        result += f"\nNot finished: stopped after {max_seconds:.0f} seconds. Search a smaller folder or add a file type or date."
    if online_only:
        result += f"\nNot searched for text: {online_only} files that are only in the cloud."
    if unreadable:
        result += f"\nNot searched for text: {unreadable} files that are too large, locked, damaged or have a password."
    return result


def transfer_files(operation: str, paths: List[str], folder: str, new_name: str = "") -> str:
    """Move or copy files and folders into a folder. Never replaces anything.

    Args:
        operation: 'move' or 'copy'
        paths: Full paths of existing files or folders
        folder: Full path of the destination folder, created if missing
        new_name: New name for a single file or folder; keeps the extension if it has none

    Returns:
        str: What was moved or copied, or an error
    """
    if operation not in ("move", "copy"):
        return f"Error: Unknown operation '{operation}'. Use 'move' or 'copy'."
    if new_name and (len(paths) != 1 or new_name != os.path.basename(new_name)):
        return "Error: new_name must be a plain file name, and works for one file or folder at a time."
    if os.path.exists(folder) and not os.path.isdir(folder):
        return f"Error: '{folder}' is a file, not a folder."

    targets = {}
    for path in paths:
        name = new_name or os.path.basename(path)
        if new_name and os.path.isfile(path) and not Path(new_name).suffix:
            name += Path(path).suffix
        target = os.path.join(folder, name)
        if os.path.isdir(path) and Path(os.path.realpath(folder)).is_relative_to(os.path.realpath(path)):
            return f"Error: Nothing was changed, because '{path}' cannot go inside itself."
        if os.path.lexists(target) or os.path.normcase(target) in targets:
            return f"Error: Nothing was changed, because '{target}' already exists. Use new_name or another folder."
        targets[os.path.normcase(target)] = (path, target)

    done = []
    try:
        os.makedirs(folder, exist_ok=True)
        for path, target in targets.values():
            if operation == "move":
                shutil.move(path, target)
            elif os.path.isdir(path):
                shutil.copytree(path, target)
            else:
                shutil.copy2(path, target)
            done.append(f"{path} -> {target}")
    except Exception as e:
        return f"Error: Stopped after {len(done)} of {len(targets)} items. {e}\nFinished:\n" + "\n".join(done)
    result = f"{'Moved' if operation == 'move' else 'Copied'} {len(done)}:\n" + "\n".join(done[:20])
    if len(done) > 20:
        result += f"\n... and {len(done) - 20} more"
    return result


def find_duplicate_files(directory: str, by_content: bool = False) -> str:
    """Find duplicate files in a directory.

    Args:
        directory: Directory to search for duplicates
        by_content: If True, compare file contents (slower but accurate). If False, compare by size only (default: False)

    Returns:
        str: List of potential duplicates grouped together
    """
    try:
        import hashlib
        from collections import defaultdict
        size_groups = defaultdict(list)
        for root, _, files in os.walk(directory):
            for filename in files:
                file_path = os.path.join(root, filename)
                try:
                    size = os.path.getsize(file_path)
                    size_groups[size].append(file_path)
                except OSError:
                    continue
        duplicates = []
        for size, files in size_groups.items():
            if len(files) < 2:
                continue
            if by_content:
                hash_groups = defaultdict(list)
                for file_path in files:
                    try:
                        with open(file_path, 'rb') as f:
                            file_hash = hashlib.md5(f.read()).hexdigest()
                        hash_groups[file_hash].append(file_path)
                    except OSError:
                        continue
                for _, hash_files in hash_groups.items():
                    if len(hash_files) > 1:
                        duplicates.append(hash_files)
            else:
                duplicates.append(files)
        if not duplicates:
            return "No duplicate files found"
        result = f"Found {len(duplicates)} groups of potential duplicates:\n\n"
        for i, group in enumerate(duplicates[:10], 1):
            size_kb = os.path.getsize(group[0]) / 1024
            result += f"Group {i} ({size_kb:.1f}KB):\n"
            for path in group:
                result += f"  - {path}\n"
            result += "\n"
        if len(duplicates) > 10:
            result += f"... and {len(duplicates) - 10} more groups"
        return result
    except Exception as e:
        return f"Error finding duplicates: {e}"


# ============================================================================
# Document Tools
# ============================================================================

def word_to_pdf(input_docx: str, output_pdf: str) -> str:
    """Convert a Word document (.docx) to PDF.

    Args:
        input_docx: Path to the Word document
        output_pdf: Path for the output PDF

    Returns:
        str: Success message or error description
    """
    try:
        docx_to_pdf_convert(input_docx, output_pdf)
        return f"Successfully converted '{input_docx}' to '{output_pdf}'"
    except Exception as e:
        return f"Error converting Word to PDF: {e}"


# Parts of a Word file that are not text: formatting, deleted or moved-away text, and second copies of text boxes
_WORD_SKIP = {"pPr", "rPr", "del", "moveFrom", "Fallback"}
# Wrappers around paragraphs, rows or cells: form fields and tracked insertions
_WORD_WRAPPERS = {"sdt", "sdtContent", "ins", "moveTo", "customXml"}


def _word_children(element) -> Iterator[tuple]:
    """Yield (tag, child) for the parts of a Word XML element, looking inside wrappers."""
    for child in element.iterchildren("*"):
        tag = child.tag.rsplit("}", 1)[-1]
        if tag in _WORD_WRAPPERS:
            yield from _word_children(child)
        elif tag not in _WORD_SKIP:
            yield tag, child


def _word_inline(element) -> str:
    """Return the text inside one Word paragraph."""
    parts = []
    for tag, child in _word_children(element):
        if tag == "t":
            parts.append(child.text or "")
        elif tag == "tab":
            parts.append("\t")
        elif tag in ("br", "cr"):
            parts.append("\n")
        else:
            parts.append(_word_inline(child))
            if tag == "p":  # a paragraph in a text box
                parts.append("\n")
    return "".join(parts)


def _word_lines(element) -> List[str]:
    """Return the paragraphs and table rows of a Word element, in order."""
    lines = []
    for tag, child in _word_children(element):
        if tag == "p":
            lines.append(_word_inline(child))
        elif tag == "tbl":
            for row_tag, row in _word_children(child):
                if row_tag == "tr":
                    cells = [" ".join(_word_lines(cell)) for cell_tag, cell in _word_children(row) if cell_tag == "tc"]
                    lines.append("| " + " | ".join(cells) + " |")
    return lines


def document_text(data: bytes, ext: str) -> str:
    """Return all the text of a PDF or Word file.

    Args:
        data: Contents of the file
        ext: File type, '.pdf' or '.docx'

    Returns:
        str: The text. Rows of Word tables are written as '| cell | cell |'.
    """
    if ext == ".docx":
        return "\n".join(_word_lines(docx.Document(BytesIO(data)).element.body))
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return "\n\n".join(page.get_text() for page in doc)


def extract_text_from_pdf(input_pdf: str, output_txt: Optional[str] = None) -> str:
    """Extract all text from a PDF file.

    Args:
        input_pdf: Path to the PDF file
        output_txt: Optional path to save extracted text (if not provided, returns text directly)

    Returns:
        str: Extracted text or success message if saved to file
    """
    try:
        doc = pymupdf.open(input_pdf)
        text = ""
        for page in doc:
            text += page.get_text() + "\n\n"
        doc.close()
        if output_txt:
            with open(output_txt, 'w', encoding='utf-8') as f:
                f.write(text)
            return f"Successfully extracted text to '{output_txt}' ({len(text)} characters)"
        if len(text) > 5000:
            return text[:5000] + f"\n\n... (truncated, {len(text)} total characters)"
        return text
    except Exception as e:
        return f"Error extracting text from PDF: {e}"


def ocr_image(input_image: str, output_txt: Optional[str] = None, language: str = "eng") -> str:
    """Extract text from an image using OCR (Optical Character Recognition).
    Requires Tesseract to be installed on the system.

    Args:
        input_image: Path to the image file
        output_txt: Optional path to save extracted text
        language: OCR language code (default: 'eng' for English)

    Returns:
        str: Extracted text or error if Tesseract not available
    """
    try:
        if not TESSERACT_AVAILABLE:
            return "Error: Tesseract OCR is not installed. Install with: pip install pytesseract and install Tesseract-OCR"
        input_ext = Path(input_image).suffix.lower()
        if input_ext in ['.heic', '.heif']:
            pillow_heif.register_heif_opener()
        img = Image.open(input_image)
        text = pytesseract.image_to_string(img, lang=language)
        if output_txt:
            with open(output_txt, 'w', encoding='utf-8') as f:
                f.write(text)
            return f"Successfully extracted text to '{output_txt}' ({len(text)} characters)"
        return text if text.strip() else "No text detected in image"
    except Exception as e:
        return f"Error performing OCR: {e}"


# ============================================================================
# Media Tools
# ============================================================================

def video_to_audio(input_video: str, output_audio: str, audio_format: str = "mp3") -> str:
    """Extract audio from a video file.

    Args:
        input_video: Path to the video file
        output_audio: Path for the output audio file
        audio_format: Output format - 'mp3', 'wav', 'aac' (default: 'mp3')

    Returns:
        str: Success message or error description
    """
    try:
        video = VideoFileClip(input_video)
        audio = video.audio
        if audio is None:
            video.close()
            return f"Error: Video '{input_video}' has no audio track"
        # moviepy picks a codec for the other types, but knows none for .aac and one that ffmpeg lacks for .m4a
        codec = "aac" if Path(output_audio).suffix.lower() in (".aac", ".m4a") else None
        audio.write_audiofile(output_audio, codec=codec, logger=None)
        duration = video.duration
        video.close()
        return f"Successfully extracted audio from '{input_video}' to '{output_audio}' (duration: {duration:.1f}s)"
    except Exception as e:
        return f"Error extracting audio: {e}"


def compress_video(input_video: str, output_video: str, target_size_mb: int = 50) -> str:
    """Compress a video to a target file size.

    Args:
        input_video: Path to the source video
        output_video: Path for the compressed video
        target_size_mb: Target file size in megabytes (default: 50MB)

    Returns:
        str: Success message with compression results
    """
    try:
        video = VideoFileClip(input_video)
        original_size = os.path.getsize(input_video) / (1024 * 1024)
        duration = video.duration
        target_bits = target_size_mb * 8 * 1024 * 1024
        audio_bitrate = 128 * 1000
        video_bitrate = int((target_bits / duration) - audio_bitrate)
        if video_bitrate < 100000:
            video_bitrate = 100000
        # Finish the new file before it replaces anything: output_video may be the video being read
        output_dir = os.path.dirname(os.path.abspath(output_video))
        with tempfile.TemporaryDirectory(dir=output_dir, ignore_cleanup_errors=True) as temp_dir:
            finished = os.path.join(temp_dir, os.path.basename(output_video))
            video.write_videofile(
                finished,
                bitrate=f"{video_bitrate}",
                audio_bitrate=f"{audio_bitrate // 1000}k",
                temp_audiofile_path=temp_dir,
                logger=None
            )
            video.close()
            os.replace(finished, output_video)
        final_size = os.path.getsize(output_video) / (1024 * 1024)
        return f"Compressed '{input_video}' ({original_size:.1f}MB) to '{output_video}' ({final_size:.1f}MB)"
    except Exception as e:
        return f"Error compressing video: {e}"


def get_media_info(file_path: str) -> str:
    """Get detailed information about a media file (video, audio, or image).

    Args:
        file_path: Path to the media file

    Returns:
        str: Formatted media information
    """
    try:
        ext = Path(file_path).suffix.lower()
        info = [f"File: {file_path}"]
        info.append(f"Size: {os.path.getsize(file_path) / 1024:.1f} KB")
        if ext in ['.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.webm']:
            video = VideoFileClip(file_path)
            info.append("Type: Video")
            info.append(f"Duration: {video.duration:.1f} seconds")
            info.append(f"Resolution: {video.size[0]}x{video.size[1]}")
            info.append(f"FPS: {video.fps}")
            info.append(f"Has Audio: {'Yes' if video.audio else 'No'}")
            video.close()
        elif ext in ['.mp3', '.wav', '.flac', '.aac', '.ogg', '.m4a']:
            audio = AudioFileClip(file_path)
            info.append("Type: Audio")
            info.append(f"Duration: {audio.duration:.1f} seconds")
            audio.close()
        elif ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.heic', '.heif', '.tiff']:
            if ext in ['.heic', '.heif']:
                pillow_heif.register_heif_opener()
            img = Image.open(file_path)
            info.append("Type: Image")
            info.append(f"Dimensions: {img.size[0]}x{img.size[1]}")
            info.append(f"Mode: {img.mode}")
            info.append(f"Format: {img.format}")
            img.close()
        else:
            info.append(f"Type: Unknown ({ext})")
        return "\n".join(info)
    except Exception as e:
        return f"Error getting media info: {e}"


# ============================================================================
# Directory Tools
# ============================================================================

def list_directory(directory: str, recursive: bool = False, pattern: str = "*",
                   show_hidden: bool = False, max_items: int = 50) -> str:
    """List the contents of a directory.

    Args:
        directory: Absolute path to directory
        recursive: If True, list all files in subdirectories too (default: False)
        pattern: Glob pattern to filter files when recursive=True (default: '*')
        show_hidden: Include hidden files (default: False)
        max_items: Maximum items to show (default: 50)

    Returns:
        str: Formatted directory listing
    """
    try:
        dir_path = Path(directory)
        if not dir_path.exists():
            return f"Directory does not exist: {dir_path}"
        if not dir_path.is_dir():
            return f"Not a directory: {dir_path}"

        if recursive:
            files = []
            for file_path in dir_path.rglob(pattern):
                if file_path.is_dir():
                    continue
                if not show_hidden and any(part.startswith('.') for part in file_path.relative_to(dir_path).parts):
                    continue
                try:
                    size_bytes = file_path.stat().st_size
                    if size_bytes < 1024:
                        size = f"{size_bytes}B"
                    elif size_bytes < 1024 * 1024:
                        size = f"{size_bytes / 1024:.1f}KB"
                    else:
                        size = f"{size_bytes / (1024 * 1024):.1f}MB"
                    files.append((str(file_path.relative_to(dir_path)), size, size_bytes))
                except OSError:
                    continue
            if not files:
                return f"No files found in {dir_path} matching pattern '{pattern}'"
            files.sort(key=lambda x: x[0].lower())
            total_size = sum(f[2] for f in files)
            if total_size < 1024 * 1024:
                total_str = f"{total_size / 1024:.1f}KB"
            elif total_size < 1024 * 1024 * 1024:
                total_str = f"{total_size / (1024 * 1024):.1f}MB"
            else:
                total_str = f"{total_size / (1024 * 1024 * 1024):.2f}GB"
            result = f"Files in {dir_path} (pattern: {pattern}):\nTotal: {len(files)} files, {total_str}\n\n"
            for rel_path, size, _ in files[:max_items]:
                result += f"  {rel_path} ({size})\n"
            if len(files) > max_items:
                result += f"\n... and {len(files) - max_items} more files"
            return result

        else:
            items = []
            for item in dir_path.iterdir():
                if not show_hidden and item.name.startswith('.'):
                    continue
                if item.is_dir():
                    items.append(("[DIR]", item.name, ""))
                else:
                    size_bytes = item.stat().st_size
                    if size_bytes < 1024:
                        size = f"{size_bytes}B"
                    elif size_bytes < 1024 * 1024:
                        size = f"{size_bytes / 1024:.1f}KB"
                    else:
                        size = f"{size_bytes / (1024 * 1024):.1f}MB"
                    items.append(("[FILE]", item.name, size))
            items.sort(key=lambda x: (0 if x[0] == "[DIR]" else 1, x[1].lower()))
            if not items:
                return f"Directory is empty: {dir_path}"
            result = f"Contents of {dir_path}:\n\n"
            for item_type, name, size in items[:max_items]:
                result += f"  {item_type} {name} ({size})\n" if size else f"  {item_type} {name}\n"
            if len(items) > max_items:
                result += f"\n... and {len(items) - max_items} more items"
            return result

    except Exception as e:
        return f"Error listing directory: {e}"


# ============================================================================
# Helper
# ============================================================================

def _parse_page_range(page_range: str, total_pages: int) -> list:
    """Parse page range string into list of 0-indexed page numbers."""
    pages = []
    page_range = page_range.strip().lower()

    if page_range.startswith("last"):
        try:
            n = int(page_range[4:])
            return list(range(max(0, total_pages - n), total_pages))
        except ValueError:
            return []

    if page_range.startswith("first"):
        try:
            n = int(page_range[5:])
            return list(range(min(n, total_pages)))
        except ValueError:
            return []

    for part in page_range.split(","):
        part = part.strip()
        if "-" in part:
            try:
                start, end = part.split("-")
                start = int(start) - 1
                end = int(end)
                pages.extend(range(max(0, start), min(end, total_pages)))
            except ValueError:
                continue
        else:
            try:
                page = int(part) - 1
                if 0 <= page < total_pages:
                    pages.append(page)
            except ValueError:
                continue

    return sorted(set(pages))
