"""System tray icon for DeskGenie desktop app."""

import threading
from typing import Callable

import pystray
from utils.notifications import set_notifier
from windows.icon import get_tray_icon


_NOTIFICATION_CLICKED = 0x0405  # NIN_BALLOONUSERCLICK
_MAX_TITLE, _MAX_MESSAGE = 63, 255  # Windows' limits


class _TrayIcon(pystray.Icon):
    """Tray icon that also opens the window when the user clicks a notification."""

    def _on_notify(self, wparam: int, lparam: int) -> None:
        """Handle a click on the icon or on its notification."""
        if lparam == _NOTIFICATION_CLICKED:
            self()  # the default menu item
        else:
            super()._on_notify(wparam, lparam)


def create_tray(window, on_quit: Callable[[], None]) -> pystray.Icon:
    """Create and start the system tray icon in a daemon thread.

    Args:
        window: The pywebview window instance (for show/hide).
        on_quit: Callback invoked when the user selects Quit from the tray menu.

    Returns:
        pystray.Icon: The running tray icon instance.
    """

    def _on_show(icon: pystray.Icon, item: pystray.MenuItem) -> None:
        window.show()

    def _on_quit(icon: pystray.Icon, item: pystray.MenuItem) -> None:
        icon.stop()
        on_quit()

    menu = pystray.Menu(
        pystray.MenuItem('Open DeskGenie', _on_show, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem('Quit', _on_quit),
    )

    icon = _TrayIcon('DeskGenie', get_tray_icon(), 'DeskGenie', menu)
    set_notifier(lambda title, message: icon.notify(message[:_MAX_MESSAGE], title[:_MAX_TITLE]))
    threading.Thread(target=icon.run, daemon=True, name='deskgenie-tray').start()
    return icon
