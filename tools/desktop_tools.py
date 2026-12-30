"""
Desktop AI Agent - Tools
Desktop Tools Module

Copyright (c) 2026 Hemant Virmani. All rights reserved.

Licensed under the MIT License. See LICENSE file in the project root.

⚠️  IMPORTANT SAFETY WARNING ⚠️
This module performs file system operations that can MODIFY or DELETE files.
- ALWAYS BACKUP IMPORTANT FILES BEFORE USING THESE TOOLS
- Review tool parameters carefully before execution
- Test on non-critical files first
- The authors are NOT responsible for any data loss or damages

This is a hobbyist open-source project for educational purposes.
"""

import glob
import os
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from langchain_core.tools import tool
from utils.langfuse_tracking import track_tool_call
from utils.confirmation import ask_user, list_items, refuse_replacing
from utils.launcher import installed_apps, is_program, open_link, open_path
from utils.log_streamer import get_global_logger, log_tool_call
from utils.recycle_bin import recycle
from utils.data_dir import (
    get_home_dir, get_documents_dir, get_downloads_dir, get_desktop_dir,
    get_pictures_dir, get_videos_dir, get_music_dir, get_local_appdata_dir,
    get_roaming_appdata_dir, get_temp_dir, get_all_user_dirs, get_all_system_dirs,
    resolve_path_alias, get_config_path
)
from resources.error_strings import DesktopToolErrors as DTE
from resources.state_strings import DesktopToolReturns as DTR
from resources.ui_strings import DesktopToolStrings as DTS
import tools.core.files as _core
from tools.core import office


# ============================================================================
# Path Helpers
# ============================================================================

def _expand_path(name: str) -> Optional[str]:
    """Return the full path for a full path, a folder alias, or a path that starts with one."""
    name = name.strip()
    if os.path.isabs(name):
        return os.path.abspath(name)
    first, *rest = name.replace("\\", "/").split("/")
    base = resolve_path_alias(first)
    return os.path.abspath(base.joinpath(*[part for part in rest if part])) if base else None


def _expand_items(paths: List[str]) -> Tuple[List[str], str]:
    """Return the existing files and folders that paths and wildcards name, and an error if any is unusable."""
    items: List[str] = []
    for path in paths:
        full = _expand_path(path)
        if not full:
            return [], DTE.NOT_A_FULL_PATH.format(path=path)
        found = [full] if os.path.lexists(full) else sorted(glob.glob(full))
        if not found:
            return [], DTE.PATH_NOT_FOUND.format(path=path)
        items += [item for item in found if item not in items]
    config_file = Path(os.path.realpath(get_config_path()))
    for item in items:
        if not os.path.basename(item) or config_file.is_relative_to(os.path.realpath(item)):
            return [], DTE.PATH_PROTECTED.format(path=item)
    # Anything inside a listed folder goes with it
    return [i for i in items if not any(parent != i and Path(i).is_relative_to(parent) for parent in items)], ""


def _count_items(items: List[str]) -> str:
    """Return '1 item' or '3 items'."""
    return DTS.ITEM_COUNT_ONE if len(items) == 1 else DTS.ITEM_COUNT.format(count=len(items))


# ============================================================================
# PDF Tools
# ============================================================================

@tool
@track_tool_call("pdf_edit_pages")
@log_tool_call(DTS.PDF_EDIT_PAGES)
def pdf_edit_pages(operation: str, input_pdf: str, output_pdf: str, page_range: str) -> str:
    """Save a new PDF with only some pages of another ('extract'), or without them ('delete').

    Args:
        operation: 'extract' to keep only the pages in page_range, or 'delete' to remove them
        input_pdf: Path to the source PDF file
        output_pdf: Path for the output PDF file
        page_range: The pages to extract or delete (e.g., "1-3", "1,3,5", "last2" for last 2 pages, "first3" for first 3 pages)

    Returns:
        str: Success message or error description
    """
    if operation not in ("extract", "delete"):
        return DTE.PDF_EDIT_OPERATION.format(operation=operation)
    if refusal := refuse_replacing([output_pdf]):
        return refusal
    if operation == "extract":
        return _core.pdf_extract_pages(input_pdf, output_pdf, page_range)
    return _core.pdf_delete_pages(input_pdf, output_pdf, page_range)


@tool
@track_tool_call("pdf_merge")
@log_tool_call(DTS.PDF_MERGE, detail_param=1)
def pdf_merge(pdf_files: str, output_pdf: str) -> str:
    """Merge multiple PDF files into a single PDF.

    Args:
        pdf_files: Comma-separated list of PDF file paths to merge (in order)
        output_pdf: Path for the merged output PDF file

    Returns:
        str: Success message or error description
    """
    return refuse_replacing([output_pdf]) or _core.pdf_merge(pdf_files, output_pdf)


@tool
@track_tool_call("pdf_split")
@log_tool_call(DTS.PDF_SPLIT)
def pdf_split(input_pdf: str, output_dir: str, pages_per_split: int = 1) -> str:
    """Split a PDF into multiple smaller PDFs.

    Args:
        input_pdf: Path to the source PDF file
        output_dir: Directory to save split PDF files
        pages_per_split: Number of pages per split file (default: 1 for individual pages)

    Returns:
        str: Success message with list of created files
    """
    return _core.pdf_split(input_pdf, output_dir, pages_per_split, refuse_replacing)


@tool
@track_tool_call("pdf_to_images")
@log_tool_call(DTS.PDF_TO_IMAGES)
def pdf_to_images(input_pdf: str, output_dir: str, image_format: str = "png", dpi: Optional[int] = None) -> str:
    """Convert PDF pages to images.

    Args:
        input_pdf: Path to the PDF file
        output_dir: Directory to save image files
        image_format: Output format - 'png' or 'jpg' (default: 'png')
        dpi: Resolution in DPI (default: from user config, or 200)

    Returns:
        str: Success message with number of images created
    """
    if dpi is None:
        from utils.user_config import get_preference
        dpi = get_preference("pdf_dpi", 200)
    return _core.pdf_to_images(input_pdf, output_dir, image_format, dpi, refuse_replacing)


# ============================================================================
# Image Tools
# ============================================================================

@tool
@track_tool_call("process_image")
@log_tool_call(DTS.PROCESS_IMAGE)
def process_image(operation: str, input_image: str, output_image: str,
                  width: Optional[int] = None, height: Optional[int] = None,
                  quality: Optional[int] = None, target_size_kb: int = 500,
                  maintain_aspect: bool = True, folder_format: str = "jpg") -> str:
    """Convert, resize, or compress an image, or convert all images in a folder.

    Operations:
    - 'convert': Change image format (determined by output_image extension). Supports HEIC, PNG, JPG, WebP, BMP, GIF, TIFF.
      To convert every image in a folder, give folders as input_image and output_image, and set folder_format.
    - 'resize': Change image dimensions. Provide width and/or height in pixels.
    - 'compress': Reduce image file size to target_size_kb (output should be .jpg for best results).

    Args:
        operation: 'convert', 'resize', or 'compress'
        input_image: Path to the source image, or a folder to convert
        output_image: Path for the output image, or the output folder
        width: Target width in pixels for resize (optional)
        height: Target height in pixels for resize (optional)
        quality: Quality for lossy formats 1-100 (default: from user config, or 85)
        target_size_kb: Target file size in KB for compress (default: 500)
        maintain_aspect: Keep aspect ratio for resize (default: True)
        folder_format: Target format when converting a folder: 'jpg', 'png' or 'webp' (default: 'jpg')

    Returns:
        str: Success message or error description
    """
    if quality is None:
        from utils.user_config import get_preference
        quality = get_preference("image_quality", 85)
    if operation == "convert" and os.path.isdir(input_image):
        return _core.batch_convert_images(input_image, output_image, folder_format, quality)
    if refusal := refuse_replacing([output_image]):
        return refusal
    return _core.process_image(operation, input_image, output_image, width, height, quality, target_size_kb, maintain_aspect)


@tool
@track_tool_call("images_to_pdf")
@log_tool_call(DTS.IMAGES_TO_PDF, detail_param=1)
def images_to_pdf(image_files: str, output_pdf: str) -> str:
    """Convert one or more images to a single PDF file.

    Args:
        image_files: Comma-separated list of image paths, or a single image path
        output_pdf: Path for the output PDF file

    Returns:
        str: Success message or error description
    """
    return refuse_replacing([output_pdf]) or _core.images_to_pdf(image_files, output_pdf)


# ============================================================================
# File Management Tools
# ============================================================================

@tool
@track_tool_call("batch_rename_files")
@log_tool_call(DTS.BATCH_RENAME)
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
    return _core.batch_rename_files(directory, pattern, replacement, preview_only)


@tool
@track_tool_call("organize_files_by_type")
@log_tool_call(DTS.ORGANIZE_FILES)
def organize_files_by_type(source_dir: str, organize_by: str = "extension") -> str:
    """Organize files in a directory into subfolders by type or date.

    Args:
        source_dir: Directory to organize
        organize_by: Organization method - 'extension', 'date', or 'type' (default: 'extension')

    Returns:
        str: Summary of organization results
    """
    return _core.organize_files_by_type(source_dir, organize_by)


@tool
@track_tool_call("find_duplicate_files")
@log_tool_call(DTS.FIND_DUPLICATES)
def find_duplicate_files(directory: str, by_content: bool = False) -> str:
    """Find duplicate files in a directory.

    Args:
        directory: Directory to search for duplicates
        by_content: If True, compare file contents (slower but accurate). If False, compare by size only (default: False)

    Returns:
        str: List of potential duplicates grouped together
    """
    return _core.find_duplicate_files(directory, by_content)


@tool
@track_tool_call("find_files")
@log_tool_call(DTS.FIND_FILES)
def find_files(folder: str = "home", name: str = "", text: str = "", extensions: str = "",
               modified_from: str = "", modified_to: str = "") -> str:
    """Find files by name, contents, type or date in a folder and all its subfolders.

    A file must match everything given, so start with few conditions. If nothing is found, try other
    words, or text instead of name: file names often do not say what is inside.

    Args:
        folder: Folder to search, as a full path or alias (e.g., 'documents'). Default: the user's home folder.
        name: Words the file name must contain, in any order, or a pattern such as 'IMG_*.jpg'
        text: Words the contents must contain, in any order. Searches PDF, Word (.docx), Excel (.xlsx), .csv, .txt and .md
            files, and code files such as .py or .json if extensions names them. Does not read scans or photos.
        extensions: Comma-separated file types (e.g., 'pdf,docx')
        modified_from: First day the file may have been last modified, as YYYY-MM-DD
        modified_to: Last day the file may have been last modified, as YYYY-MM-DD

    Returns:
        str: Full paths, newest first, with size, date and the matching text, or a message that nothing was found.
    """
    full = _expand_path(folder)
    if not full:
        return DTE.NOT_A_FULL_PATH.format(path=folder)
    return _core.find_files(full, name, text, extensions, modified_from, modified_to)


@tool
@track_tool_call("move_or_copy_files")
@log_tool_call(DTS.MOVE_OR_COPY_FILES)
def move_or_copy_files(operation: str, paths: List[str], destination_folder: str, new_name: str = "") -> str:
    """Move or copy files and folders into a folder, or rename one. Never replaces an existing file.

    Args:
        operation: 'move' or 'copy'
        paths: Full paths of the files or folders. Wildcards work (e.g., 'C:/Users/me/Downloads/*.csv').
        destination_folder: Full path of the folder to put them in, created if missing
        new_name: Optional new name, for one file or folder. To rename it, move it to the folder it is in.

    Returns:
        str: What was moved or copied, or an error message. After an error about an existing file, nothing was changed.
    """
    folder = _expand_path(destination_folder)
    if not folder:
        return DTE.NOT_A_FULL_PATH.format(path=destination_folder)
    items, error = _expand_items(paths)
    return error or _core.transfer_files(operation, items, folder, new_name)


@tool
@track_tool_call("delete_files")
@log_tool_call(DTS.DELETE_FILES)
def delete_files(paths: List[str]) -> str:
    """Delete files and folders by moving them to the Recycle Bin.

    This is the only way to delete anything. It shows the user the list and waits for their approval,
    so call it directly instead of asking first. Put everything to delete in one call.

    Args:
        paths: Full paths of the files or folders. Wildcards work (e.g., 'C:/Users/me/Downloads/*.tmp').

    Returns:
        str: What was deleted, or why it was not.
    """
    items, error = _expand_items(paths)
    if error:
        return error
    shown = [DTS.FOLDER_ITEM.format(path=item, files=sum(len(files) for _, _, files in os.walk(item)))
             if os.path.isdir(item) else item for item in items]
    approved = ask_user(DTS.CONFIRM_DELETE.format(count=_count_items(items), items=list_items(shown)))
    if approved is None:
        return DTE.DELETE_NOBODY_TO_ASK
    if not approved:
        return DTE.DELETE_DECLINED

    deleted, failed = [], []
    for item in items:
        try:
            recycle(item)
            deleted.append(item)
        except OSError as e:
            failed.append(f"{item}: {e}")
    results = []
    if failed:
        results.append(DTE.DELETE_FAILED.format(count=_count_items(failed), items=list_items(failed)))
    if deleted:
        results.append(DTR.FILES_RECYCLED.format(items=list_items(deleted)))
    return "\n".join(results)


# ============================================================================
# Document Tools
# ============================================================================

def _new_file_path(path: str, extension: str) -> str:
    """Return the full path for a new file, with the extension it needs, or nothing if it is not a full path."""
    full = _expand_path(path)
    return full if not full or full.lower().endswith(extension) else full + extension


@tool
@track_tool_call("create_word_document")
@log_tool_call(DTS.CREATE_WORD)
def create_word_document(file_path: str, markdown: str) -> str:
    """Create a Word document (.docx).

    Args:
        file_path: Full path for the new file.
        markdown: The whole document in Markdown: headings, lists, tables, quotes, bold, italic and links.
            A line with only \\newpage starts a new page.

    Returns:
        str: Where it was saved, or an error message.
    """
    path = _new_file_path(file_path, ".docx")
    if not path:
        return DTE.NOT_A_FULL_PATH.format(path=file_path)
    if refusal := refuse_replacing([path]):
        return refusal
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        office.create_word(path, markdown)
    except Exception as e:
        return DTE.CREATE_FAILED.format(path=path, error=e)
    return DTR.CREATED.format(path=path)


@tool
@track_tool_call("create_excel_workbook")
@log_tool_call(DTS.CREATE_EXCEL)
def create_excel_workbook(file_path: str, sheets: Dict[str, List[List[office.Cell]]]) -> str:
    """Create an Excel workbook (.xlsx) from rows that you write out.

    For data that is already in a file, use execute_python with pandas instead.

    Args:
        file_path: Full path for the new file.
        sheets: Rows for each sheet name, with the column names as the first row. Give numbers as numbers and
            dates as 'YYYY-MM-DD'. Use formulas for totals, such as '=SUM(B2:B9)'. Excel works them out when
            the file is opened.

    Returns:
        str: Where it was saved, or an error message.
    """
    path = _new_file_path(file_path, ".xlsx")
    if not path:
        return DTE.NOT_A_FULL_PATH.format(path=file_path)
    if not sheets:
        return DTE.CREATE_NO_SHEETS
    if refusal := refuse_replacing([path]):
        return refusal
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        office.create_excel(path, sheets)
    except Exception as e:
        return DTE.CREATE_FAILED.format(path=path, error=e)
    return DTR.CREATED.format(path=path)


@tool
@track_tool_call("word_to_pdf")
@log_tool_call(DTS.WORD_TO_PDF)
def word_to_pdf(input_docx: str, output_pdf: str) -> str:
    """Convert a Word document (.docx) to PDF.

    Args:
        input_docx: Path to the Word document
        output_pdf: Path for the output PDF

    Returns:
        str: Success message or error description
    """
    outputs = [output_pdf]
    if os.path.isdir(output_pdf):  # the converter names the files itself, and also takes a folder of Word files
        sources = Path(input_docx).glob("*.docx") if os.path.isdir(input_docx) else [Path(input_docx)]
        outputs = [os.path.join(output_pdf, f"{source.stem}.pdf") for source in sources]
    return refuse_replacing(outputs) or _core.word_to_pdf(input_docx, output_pdf)


@tool
@track_tool_call("ocr_image")
@log_tool_call(DTS.OCR_IMAGE)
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
    return refuse_replacing([output_txt] if output_txt else []) or _core.ocr_image(input_image, output_txt, language)


# ============================================================================
# Media Tools
# ============================================================================

@tool
@track_tool_call("video_to_audio")
@log_tool_call(DTS.VIDEO_TO_AUDIO)
def video_to_audio(input_video: str, output_audio: str, audio_format: str = "mp3") -> str:
    """Extract audio from a video file.

    Args:
        input_video: Path to the video file
        output_audio: Path for the output audio file
        audio_format: Output format - 'mp3', 'wav', 'aac' (default: 'mp3')

    Returns:
        str: Success message or error description
    """
    return refuse_replacing([output_audio]) or _core.video_to_audio(input_video, output_audio, audio_format)


@tool
@track_tool_call("compress_video")
@log_tool_call(DTS.COMPRESS_VIDEO)
def compress_video(input_video: str, output_video: str, target_size_mb: int = 50) -> str:
    """Compress a video to a target file size.

    Args:
        input_video: Path to the source video
        output_video: Path for the compressed video
        target_size_mb: Target file size in megabytes (default: 50MB)

    Returns:
        str: Success message with compression results
    """
    return refuse_replacing([output_video]) or _core.compress_video(input_video, output_video, target_size_mb)


@tool
@track_tool_call("get_media_info")
@log_tool_call(DTS.GET_MEDIA_INFO)
def get_media_info(file_path: str) -> str:
    """Get detailed information about a media file (video, audio, or image).

    Args:
        file_path: Path to the media file

    Returns:
        str: Formatted media information
    """
    return _core.get_media_info(file_path)


# ============================================================================
# System Directory Tools  (DeskGenie-specific — alias resolution, config reads)
# ============================================================================

@tool
@track_tool_call("get_directory")
@log_tool_call(DTS.GET_DIRECTORY)
def get_directory(name: str = "") -> str:
    """Get the full path of a user or system directory, an alias, or a path that starts with one.

    User directories: home, documents (docs), downloads, desktop, pictures (photos), videos (movies), music
    System directories: appdata, localappdata, roaming, temp (tmp)
    Also accepts aliases from the user's config, and paths such as 'downloads/report.pdf'.
    Leave name empty or pass 'all' to list every directory and configured alias.

    Args:
        name: Directory name or alias (e.g., 'downloads', 'appdata'). Empty or 'all' to list everything.

    Returns:
        str: Full path to the directory, or a formatted list of all directories.
    """
    try:
        dir_map = {
            "home": get_home_dir,
            "documents": get_documents_dir,
            "docs": get_documents_dir,
            "downloads": get_downloads_dir,
            "desktop": get_desktop_dir,
            "pictures": get_pictures_dir,
            "photos": get_pictures_dir,
            "videos": get_videos_dir,
            "movies": get_videos_dir,
            "music": get_music_dir,
            "appdata": get_local_appdata_dir,
            "localappdata": get_local_appdata_dir,
            "local appdata": get_local_appdata_dir,
            "roaming": get_roaming_appdata_dir,
            "roaming appdata": get_roaming_appdata_dir,
            "temp": get_temp_dir,
            "tmp": get_temp_dir,
        }

        key = name.lower().strip()

        if not key or key == "all":
            result = "User Directories:\n"
            for dir_name, path in get_all_user_dirs().items():
                exists = "exists" if path.exists() else "does not exist"
                result += f"  {dir_name.capitalize()}: {path} ({exists})\n"
            result += "\nSystem Directories:\n"
            for dir_name, path in get_all_system_dirs().items():
                if path is None:
                    result += f"  {dir_name}: Not available on this platform\n"
                else:
                    exists = "exists" if path.exists() else "does not exist"
                    result += f"  {dir_name}: {path} ({exists})\n"
            try:
                from utils.user_config import list_folder_aliases as _list_aliases
                aliases = _list_aliases()
                if aliases:
                    result += "\nConfigured Aliases:\n"
                    for alias, path in sorted(aliases.items()):
                        exists = "exists" if os.path.exists(path) else "path not found"
                        result += f"  {alias}: {path} ({exists})\n"
            except Exception:
                pass
            return result

        if key in dir_map:
            return str(dir_map[key]())

        resolved = resolve_path_alias(name)
        if resolved:
            return str(resolved)

        first, *rest = name.replace("\\", "/").split("/")
        base = resolve_path_alias(first) if rest else None
        if base:
            return str(base.joinpath(*[part for part in rest if part]))
        if os.path.isabs(name):
            return name

        return f"Unknown directory: {name}. Valid: home, documents, downloads, desktop, pictures, videos, music, appdata, localappdata, roaming, temp"

    except Exception as e:
        return f"Error getting directory: {e}"


@tool
@track_tool_call("list_directory")
@log_tool_call(DTS.LIST_DIRECTORY)
def list_directory(directory: str, recursive: bool = False, pattern: str = "*",
                   show_hidden: bool = False, max_items: int = 50) -> str:
    """List the contents of a directory.

    Args:
        directory: Path to directory or alias (e.g., 'downloads', 'desktop', 'prax')
        recursive: If True, list all files in subdirectories too (default: False)
        pattern: Glob pattern to filter files when recursive=True (default: '*' for all)
        show_hidden: Include hidden files (default: False)
        max_items: Maximum items to show (default: 50)

    Returns:
        str: Formatted directory listing
    """
    resolved = resolve_path_alias(directory)
    resolved_dir = str(resolved) if resolved else directory
    return _core.list_directory(resolved_dir, recursive, pattern, show_hidden, max_items)


# ============================================================================
# Opening Things
# ============================================================================

@tool
@track_tool_call("open_item")
@log_tool_call(DTS.OPEN_ITEM)
def open_item(target: str) -> str:
    """Open a file, folder, installed app or web link on the user's screen.

    Use it only when the user asks to open or start something. To read a file or web page yourself,
    use read_file or get_webpage_content.

    Args:
        target: Full path or folder alias (e.g., 'downloads/report.pdf'), a link starting with https://,
            or the name of an app (e.g., 'Excel').

    Returns:
        str: What was opened, or why it was not.
    """
    target = target.strip()
    try:
        if target.lower().startswith(("http://", "https://", "mailto:")):
            open_link(target)
            return DTR.OPENED.format(item=target)

        path = _expand_path(target)
        if path and os.path.exists(path):
            if is_program(path):
                approved = ask_user(DTS.CONFIRM_OPEN_PROGRAM.format(path=path))
                if not approved:
                    return DTE.OPEN_NOBODY_TO_ASK if approved is None else DTE.OPEN_DECLINED
            open_path(path)
            return DTR.OPENED.format(item=path)
        if path or "/" in target or "\\" in target:
            return DTE.OPEN_NOT_FOUND.format(target=target)

        apps = installed_apps()
        wanted = target.lower()
        matches = ([name for name in apps if name.lower() == wanted]
                   or [name for name in apps if all(word in name.lower() for word in wanted.split())])
        if not wanted or not matches:
            return DTE.OPEN_NO_APP.format(target=target)
        if len(matches) > 1:
            return DTE.OPEN_SEVERAL_APPS.format(target=target, names=list_items(matches))
        open_path(apps[matches[0]])
        return DTR.OPENED.format(item=matches[0])
    except (OSError, subprocess.CalledProcessError) as e:
        return DTE.OPEN_FAILED.format(target=target, error=e)


# ============================================================================
# Desktop Tools List
# ============================================================================

def get_desktop_tools_list() -> list:
    """Get list of all desktop utility tools.

    Returns:
        list: List of tool functions
    """
    return [
        # PDF Tools
        pdf_edit_pages,
        pdf_merge,
        pdf_split,
        pdf_to_images,

        # Image Tools
        process_image,
        images_to_pdf,

        # File Management Tools
        batch_rename_files,
        organize_files_by_type,
        find_duplicate_files,
        find_files,
        move_or_copy_files,
        delete_files,

        # Document Tools
        create_word_document,
        create_excel_workbook,
        word_to_pdf,
        # Hidden unless Tesseract is installed; analyze_image also reads text in images
        *([ocr_image] if shutil.which("tesseract") else []),

        # Media Tools
        video_to_audio,
        compress_video,
        get_media_info,

        # Directory Tools
        list_directory,
        get_directory,

        # Opening Things
        open_item,
    ]
