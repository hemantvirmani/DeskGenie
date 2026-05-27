"""App icon helpers for DeskGenie desktop app.

The icon is pre-generated as windows/deskgenie.ico (built from deskgenie_icon.svg).
This module loads it and converts it to the formats each consumer needs.
"""

import os
from PIL import Image

_ICO_PATH = os.path.join(os.path.dirname(__file__), 'deskgenie.ico')


def get_tray_icon() -> Image.Image:
    """Return a 64×64 RGBA image for the pystray system-tray icon."""
    return Image.open(_ICO_PATH).convert('RGBA').resize((64, 64), Image.LANCZOS)


def get_window_icon_path(tmp_dir: str = '') -> str:
    """Return the path to the .ico file for the pywebview window title bar."""
    return _ICO_PATH
