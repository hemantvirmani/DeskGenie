"""Read and write the clipboard."""

import subprocess
import sys
import time
from contextlib import contextmanager
from typing import Any, Iterator, List, Optional, Union

from PIL import Image, ImageGrab

from resources.error_strings import ToolErrors as TE

# Password managers and browsers add these when the user copies a password
_PRIVATE_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")
_READ_COMMANDS = {"darwin": ["pbpaste"], "linux": ["xclip", "-selection", "clipboard", "-o"]}
_WRITE_COMMANDS = {"darwin": ["pbcopy"], "linux": ["xclip", "-selection", "clipboard"]}

Content = Union[str, List[str], Image.Image, None]


@contextmanager
def _windows_clipboard() -> Iterator[Any]:
    """Open the Windows clipboard. Only one program can hold it at a time, so try for a second."""
    import pywintypes
    import win32clipboard
    for attempt in range(10):
        try:
            win32clipboard.OpenClipboard()
            break
        except pywintypes.error as e:
            if attempt == 9:
                raise OSError(TE.CLIPBOARD_BUSY) from e
            time.sleep(0.1)
    try:
        yield win32clipboard
    finally:
        win32clipboard.CloseClipboard()


def _read_text() -> Optional[str]:
    """Return the text on the clipboard, or None if it holds something else."""
    if sys.platform != "win32":
        return subprocess.run(_READ_COMMANDS[sys.platform], capture_output=True, encoding="utf-8").stdout or None
    with _windows_clipboard() as clipboard:
        if any(clipboard.IsClipboardFormatAvailable(clipboard.RegisterClipboardFormat(name)) for name in _PRIVATE_FORMATS):
            raise PermissionError(TE.CLIPBOARD_PRIVATE)
        if not clipboard.IsClipboardFormatAvailable(clipboard.CF_UNICODETEXT):
            return None
        return clipboard.GetClipboardData(clipboard.CF_UNICODETEXT).replace("\r\n", "\n")


def read() -> Content:
    """Return what the user copied.

    Returns:
        Text, a list of file paths, an image, or None if the clipboard is empty.

    Raises:
        PermissionError: If it was marked private, as a password manager does.
        OSError: If the clipboard cannot be read.
    """
    # Excel and Word add a picture of the text, so look for text first
    return _read_text() or ImageGrab.grabclipboard()


def write(text: str) -> None:
    """Replace what is on the clipboard with text.

    Args:
        text: Text to copy.

    Raises:
        OSError: If the clipboard cannot be written.
    """
    if sys.platform != "win32":
        subprocess.run(_WRITE_COMMANDS[sys.platform], input=text, encoding="utf-8", check=True)
        return
    with _windows_clipboard() as clipboard:
        clipboard.EmptyClipboard()
        clipboard.SetClipboardData(clipboard.CF_UNICODETEXT, text)
