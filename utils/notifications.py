"""Show Windows notifications. The desktop app sets how; without its tray icon there is nothing to show them with."""

from typing import Callable, Optional

Notifier = Callable[[str, str], None]

_notifier: Optional[Notifier] = None


def set_notifier(notifier: Optional[Notifier]) -> None:
    """Set how to show a notification.

    Args:
        notifier: Function that takes a title and a message, or None if they cannot be shown.
    """
    global _notifier
    _notifier = notifier


def notify(title: str, message: str) -> None:
    """Show a notification, if the desktop app is running.

    Args:
        title: Short title.
        message: Text below the title.
    """
    if _notifier:
        _notifier(title, message)
