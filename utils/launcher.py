"""Open files, folders, web links and installed apps on the user's screen."""

import os
import subprocess
import sys
import webbrowser
from typing import Dict

# Windows' own list of risky file types leaves these out
_MORE_PROGRAM_TYPES = {".jar", ".msix", ".py", ".pyw"}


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
