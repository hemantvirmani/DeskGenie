"""Unit tests for windows/ shell layer — icon generation, single-instance lock."""

import os
import socket
import sys
import tempfile
import types
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image


def _free_loopback_port() -> int:
    """Return an unused local TCP port for tests that need real socket behavior."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


# ---------------------------------------------------------------------------
# windows/icon.py
# ---------------------------------------------------------------------------

class TestGetTrayIcon:
    def test_returns_64x64(self):
        from windows.icon import get_tray_icon
        img = get_tray_icon()
        assert img.size == (64, 64)

    def test_returns_rgba_image(self):
        from windows.icon import get_tray_icon
        img = get_tray_icon()
        assert isinstance(img, Image.Image)
        assert img.mode == 'RGBA'

    def test_non_transparent_center(self):
        from windows.icon import get_tray_icon
        img = get_tray_icon()
        cx, cy = 32, 32
        _, _, _, alpha = img.getpixel((cx, cy))
        assert alpha > 0


class TestGetWindowIconPath:
    def test_returns_existing_ico_file(self):
        from windows.icon import get_window_icon_path
        path = get_window_icon_path()
        assert os.path.isfile(path)
        assert path.endswith('.ico')

    def test_ico_is_valid_image(self):
        from windows.icon import get_window_icon_path
        path = get_window_icon_path()
        with Image.open(path) as img:
            assert img.format == 'ICO'


# ---------------------------------------------------------------------------
# windows/single_instance.py
# ---------------------------------------------------------------------------

class TestSingleInstance:
    def setup_method(self):
        from windows import single_instance
        single_instance.release()
        self._sentinel_port_patch = patch.object(
            single_instance,
            "_SENTINEL_PORT",
            _free_loopback_port(),
        )
        self._sentinel_port_patch.start()

    def teardown_method(self):
        from windows import single_instance
        single_instance.release()
        self._sentinel_port_patch.stop()

    def test_first_acquire_returns_true(self):
        from windows.single_instance import acquire
        assert acquire() is True

    def test_second_acquire_returns_false(self):
        from windows.single_instance import acquire
        acquire()
        assert acquire() is False

    def test_release_allows_reacquire(self):
        from windows.single_instance import acquire, release
        acquire()
        release()
        assert acquire() is True

    def test_release_is_idempotent(self):
        from windows.single_instance import release
        release()
        release()  # should not raise


class TestFocusExistingWindow:
    def test_noop_on_non_windows_platform(self):
        from windows import single_instance
        with patch.object(single_instance.sys, "platform", "linux"):
            single_instance.focus_existing_window()

    def test_focuses_existing_windows_window(self):
        from windows import single_instance
        user32 = MagicMock()
        user32.FindWindowW.return_value = 123
        fake_ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(user32=user32))

        with patch.object(single_instance.sys, "platform", "win32"), \
             patch.dict(sys.modules, {"ctypes": fake_ctypes}):
            single_instance.focus_existing_window()

        user32.FindWindowW.assert_called_once_with(None, 'DeskGenie')
        user32.ShowWindow.assert_called_once_with(123, 9)
        user32.SetForegroundWindow.assert_called_once_with(123)

    def test_focus_errors_are_swallowed(self):
        from windows import single_instance
        fake_ctypes = types.SimpleNamespace(windll=MagicMock())
        fake_ctypes.windll.user32.FindWindowW.side_effect = RuntimeError("no desktop")

        with patch.object(single_instance.sys, "platform", "win32"), \
             patch.dict(sys.modules, {"ctypes": fake_ctypes}):
            single_instance.focus_existing_window()
