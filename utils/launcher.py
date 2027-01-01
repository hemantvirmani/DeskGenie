"""Open files, folders, web links and installed apps on the user's screen."""

import os
import re
import subprocess
import sys
import webbrowser
from typing import Dict, List

# Windows' own list of risky file types leaves these out
_MORE_PROGRAM_TYPES = {".jar", ".msix", ".py", ".pyw"}

# The start of a full path, up to a character that no file name has. Network addresses such as \\server are left
# out, since checking one sends the user's sign-in to that server.
_PATH = re.compile(r"(?<![\w/\\])" + (r"[A-Za-z]:[\\/]" if sys.platform == "win32" else "/") + r"[^\n\"`*?<>|]+")
_MAX_FOUND = 5


def is_program(path: str) -> bool:
    """Tell whether opening a file runs it, instead of showing it.

    Args:
        path: Full path of the file.

    Returns:
        True for programs, scripts, installers and shortcuts.
    """
    if os.path.isdir(path):
        return False
    if sys.platform != "win32":
        return os.access(path, os.X_OK)
    import ctypes
    extension = os.path.splitext(path.rstrip(". "))[1].lower()  # Windows ignores dots and spaces at the end
    return extension in _MORE_PROGRAM_TYPES or bool(ctypes.windll.shlwapi.AssocIsDangerous(ctypes.c_wchar_p(extension)))


def find_paths(text: str) -> List[str]:
    """Find the files and folders that a text names with their full path.

    Args:
        text: For example, an answer of the agent.

    Returns:
        At most five paths that exist and are not programs, without repeats.
    """
    found: Dict[str, str] = {}
    start = 0
    while (match := _PATH.search(text, start)) and len(found) < _MAX_FOUND:
        start = match.start() + 3
        if not os.path.exists(os.path.splitdrive(match.group())[0] + os.sep):
            continue  # a drive that is away would make each check below slow
        # Normal text may follow the path, so try ever shorter ones. Never end at a folder that is only on the way.
        longest = match.group().rstrip(" .,")
        ends = [len(longest), *(m.start() for m in re.finditer(r"[^\w\\/]", longest))]
        for end in sorted(ends, reverse=True):
            path = longest[:end]
            if end > 3 and os.path.exists(path):
                start = match.start() + end
                if not is_program(path):
                    found.setdefault(os.path.normcase(os.path.normpath(path)), os.path.normpath(path))
                break
    return list(found.values())


def open_path(path: str) -> None:
    """Open a file in its usual app, or a folder in the file manager.

    Args:
        path: Full path.

    Raises:
        OSError: If no app can open it.
    """
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", path], check=True)


def open_link(url: str) -> None:
    """Open a link in the default browser or email app.

    Args:
        url: Full link.
    """
    webbrowser.open(url)


def installed_apps() -> Dict[str, str]:
    """List the apps in the Windows Start menu.

    Returns:
        Dict of app name to the path that opens it. Empty on other systems.
    """
    if sys.platform != "win32":
        return {}
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()  # needed in each thread
    try:
        folder = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
        return {item.Name: f"shell:AppsFolder\\{item.Path}" for item in folder.Items()}
    finally:
        pythoncom.CoUninitialize()
