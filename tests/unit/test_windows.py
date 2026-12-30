"""Unit tests for windows/ shell layer — icon generation, port finding, server polling, single-instance lock."""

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
# windows/server.py — find_free_port
# ---------------------------------------------------------------------------

class TestFindFreePort:
    def test_returns_preferred_when_free(self):
        from windows.server import find_free_port
        # Bind a socket to find a free port, release it, then let find_free_port claim it.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('127.0.0.1', 0))
            free_port = s.getsockname()[1]
        result = find_free_port(preferred=free_port)
        assert result == free_port

    def test_falls_back_when_preferred_occupied(self):
        from windows.server import find_free_port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
            blocker.bind(('127.0.0.1', 0))
            occupied = blocker.getsockname()[1]
            result = find_free_port(preferred=occupied)
            assert result != occupied
            assert result > occupied

    def test_keeps_the_sign_in_port_free(self):
        from app import config
        from windows.server import find_free_port
        assert find_free_port(preferred=config.OAUTH_CALLBACK_PORT) > config.OAUTH_CALLBACK_PORT

    def test_app_ports_differ(self):
        from app import config
        assert len({config.SINGLE_INSTANCE_PORT, config.DESKTOP_APP_PORT, config.OAUTH_CALLBACK_PORT}) == 3

    def test_returns_int(self):
        from windows.server import find_free_port
        assert isinstance(find_free_port(), int)


# ---------------------------------------------------------------------------
# windows/server.py — wait_for_server
# ---------------------------------------------------------------------------

class TestWaitForServer:
    def test_returns_true_when_server_ready(self):
        from windows.server import wait_for_server
        mock_response = MagicMock()
        mock_response.status_code = 200
        with patch('requests.get', return_value=mock_response):
            assert wait_for_server(port=8000, timeout=5) is True

    def test_returns_false_on_timeout(self):
        from windows.server import wait_for_server
        with patch('requests.get', side_effect=ConnectionRefusedError):
            with patch('windows.server.time.sleep'):
                assert wait_for_server(port=8000, timeout=0) is False

    def test_retries_until_ready(self):
        from windows.server import wait_for_server
        ok = MagicMock()
        ok.status_code = 200
        side_effects = [ConnectionRefusedError, ConnectionRefusedError, ok]

        call_count = 0
        def fake_get(*args, **kwargs):
            nonlocal call_count
            effect = side_effects[call_count]
            call_count += 1
            if isinstance(effect, type) and issubclass(effect, Exception):
                raise effect()
            return effect

        with patch('requests.get', side_effect=fake_get):
            with patch('windows.server.time.sleep'):
                assert wait_for_server(port=8000, timeout=30) is True
        assert call_count == 3


class TestStartServerThread:
    def test_creates_uvicorn_server_and_starts_thread(self):
        from windows.server import start_server_thread

        fake_server = MagicMock()
        fake_uvicorn = types.SimpleNamespace(
            Config=MagicMock(return_value="server-config"),
            Server=MagicMock(return_value=fake_server),
        )
        fake_genie_api = types.SimpleNamespace(app="fastapi-app")
        fake_thread = MagicMock()

        with patch.dict(sys.modules, {"uvicorn": fake_uvicorn, "app.genie_api": fake_genie_api}), \
             patch("windows.server.threading.Thread", return_value=fake_thread) as mock_thread:
            result = start_server_thread(41955)

        fake_uvicorn.Config.assert_called_once_with(
            "fastapi-app",
            host='127.0.0.1',
            port=41955,
            log_level='warning',
        )
        fake_uvicorn.Server.assert_called_once_with("server-config")
        mock_thread.assert_called_once_with(target=fake_server.run, daemon=True, name='deskgenie-server')
        fake_thread.start.assert_called_once()
        assert result is fake_thread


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
