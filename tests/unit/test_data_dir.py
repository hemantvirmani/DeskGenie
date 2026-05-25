"""Unit tests for utils/data_dir.py with platform and environment mocked."""

from pathlib import Path
from unittest.mock import patch

import pytest

import utils.data_dir as data_dir


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    return home


class TestApplicationDataDirs:
    def test_windows_data_dir_uses_localappdata(self, tmp_path, monkeypatch):
        base = tmp_path / "local"
        monkeypatch.setenv("LOCALAPPDATA", str(base))
        with patch("utils.data_dir.platform.system", return_value="Windows"):
            result = data_dir.get_data_dir()
        assert result == base / "DeskGenie"
        assert result.exists()

    def test_windows_data_dir_falls_back_to_home(self, tmp_path, monkeypatch):
        monkeypatch.delenv("LOCALAPPDATA", raising=False)
        home = _home(tmp_path)
        with patch("utils.data_dir.platform.system", return_value="Windows"), \
             patch("utils.data_dir.Path.home", return_value=home):
            result = data_dir.get_data_dir()
        assert result == home / "AppData" / "Local" / "DeskGenie"

    def test_macos_data_dir(self, tmp_path):
        home = _home(tmp_path)
        with patch("utils.data_dir.platform.system", return_value="Darwin"), \
             patch("utils.data_dir.Path.home", return_value=home):
            result = data_dir.get_data_dir()
        assert result == home / "Library" / "Application Support" / "DeskGenie"

    def test_linux_data_dir_uses_xdg_data_home(self, tmp_path, monkeypatch):
        base = tmp_path / "xdg-data"
        monkeypatch.setenv("XDG_DATA_HOME", str(base))
        with patch("utils.data_dir.platform.system", return_value="Linux"):
            result = data_dir.get_data_dir()
        assert result == base / "DeskGenie"

    def test_linux_data_dir_falls_back_to_home(self, tmp_path, monkeypatch):
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        home = _home(tmp_path)
        with patch("utils.data_dir.platform.system", return_value="Linux"), \
             patch("utils.data_dir.Path.home", return_value=home):
            result = data_dir.get_data_dir()
        assert result == home / ".local" / "share" / "DeskGenie"

    def test_chats_dir_is_created_under_data_dir(self, tmp_path):
        with patch("utils.data_dir.get_data_dir", return_value=tmp_path):
            result = data_dir.get_chats_dir()
        assert result == tmp_path / "chats"
        assert result.exists()

    def test_memory_dir_is_created_under_data_dir(self, tmp_path):
        with patch("utils.data_dir.get_data_dir", return_value=tmp_path):
            result = data_dir.get_memory_dir()
        assert result == tmp_path / "memory"
        assert result.exists()

    def test_config_path_is_inside_data_dir(self, tmp_path):
        with patch("utils.data_dir.get_data_dir", return_value=tmp_path):
            assert data_dir.get_config_path() == tmp_path / "config.json"


class TestStandardUserDirs:
    @pytest.mark.parametrize(
        ("func_name", "folder"),
        [
            ("get_documents_dir", "Documents"),
            ("get_downloads_dir", "Downloads"),
            ("get_desktop_dir", "Desktop"),
            ("get_pictures_dir", "Pictures"),
            ("get_videos_dir", "Videos"),
            ("get_music_dir", "Music"),
        ],
    )
    def test_windows_userprofile_dirs(self, func_name, folder, tmp_path, monkeypatch):
        profile = tmp_path / "profile"
        monkeypatch.setenv("USERPROFILE", str(profile))
        with patch("utils.data_dir.platform.system", return_value="Windows"):
            result = getattr(data_dir, func_name)()
        assert result == profile / folder

    @pytest.mark.parametrize(
        ("func_name", "env_name", "folder"),
        [
            ("get_documents_dir", "XDG_DOCUMENTS_DIR", "Docs"),
            ("get_downloads_dir", "XDG_DOWNLOAD_DIR", "DownloadsXdg"),
            ("get_desktop_dir", "XDG_DESKTOP_DIR", "Desk"),
            ("get_pictures_dir", "XDG_PICTURES_DIR", "Pics"),
            ("get_videos_dir", "XDG_VIDEOS_DIR", "Vids"),
            ("get_music_dir", "XDG_MUSIC_DIR", "Tunes"),
        ],
    )
    def test_linux_xdg_dirs(self, func_name, env_name, folder, tmp_path, monkeypatch):
        xdg_path = tmp_path / folder
        monkeypatch.setenv(env_name, str(xdg_path))
        with patch("utils.data_dir.platform.system", return_value="Linux"):
            result = getattr(data_dir, func_name)()
        assert result == xdg_path

    def test_macos_videos_dir_is_movies(self, tmp_path):
        home = _home(tmp_path)
        with patch("utils.data_dir.platform.system", return_value="Darwin"), \
             patch("utils.data_dir.Path.home", return_value=home):
            assert data_dir.get_videos_dir() == home / "Movies"

    def test_all_user_dirs_contains_expected_keys(self):
        with patch("utils.data_dir.get_home_dir", return_value=Path("home")), \
             patch("utils.data_dir.get_documents_dir", return_value=Path("docs")), \
             patch("utils.data_dir.get_downloads_dir", return_value=Path("downloads")), \
             patch("utils.data_dir.get_desktop_dir", return_value=Path("desktop")), \
             patch("utils.data_dir.get_pictures_dir", return_value=Path("pictures")), \
             patch("utils.data_dir.get_videos_dir", return_value=Path("videos")), \
             patch("utils.data_dir.get_music_dir", return_value=Path("music")):
            result = data_dir.get_all_user_dirs()
        assert set(result) == {"home", "documents", "downloads", "desktop", "pictures", "videos", "music"}


class TestSystemDirs:
    def test_windows_system_dirs_from_environment(self, tmp_path, monkeypatch):
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
        monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
        monkeypatch.setenv("TEMP", str(tmp_path / "temp"))
        monkeypatch.setenv("ProgramFiles", str(tmp_path / "programs"))
        monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "programs-x86"))
        with patch("utils.data_dir.platform.system", return_value="Windows"):
            assert data_dir.get_local_appdata_dir() == tmp_path / "local"
            assert data_dir.get_roaming_appdata_dir() == tmp_path / "roaming"
            assert data_dir.get_temp_dir() == tmp_path / "temp"
            assert data_dir.get_program_files_dir() == tmp_path / "programs"
            assert data_dir.get_program_files_x86_dir() == tmp_path / "programs-x86"

    def test_non_windows_program_files_are_none(self):
        with patch("utils.data_dir.platform.system", return_value="Linux"):
            assert data_dir.get_program_files_dir() is None
            assert data_dir.get_program_files_x86_dir() is None

    def test_linux_temp_uses_tmpdir(self, tmp_path, monkeypatch):
        monkeypatch.setenv("TMPDIR", str(tmp_path / "tmpdir"))
        with patch("utils.data_dir.platform.system", return_value="Linux"):
            assert data_dir.get_temp_dir() == tmp_path / "tmpdir"

    def test_all_system_dirs_contains_expected_keys(self):
        result = data_dir.get_all_system_dirs()
        assert set(result) == {"local_appdata", "roaming_appdata", "temp", "program_files", "program_files_x86"}


class TestResolvePathAlias:
    def test_user_alias_takes_precedence(self):
        with patch("utils.user_config.get_folder_alias", return_value="C:/Work"):
            assert data_dir.resolve_path_alias("work") == Path("C:/Work")

    def test_built_in_alias_is_case_and_space_insensitive(self, tmp_path):
        with patch("utils.user_config.get_folder_alias", return_value=None), \
             patch("utils.data_dir.get_downloads_dir", return_value=tmp_path / "downloads"):
            assert data_dir.resolve_path_alias("  DOWNLOADS  ") == tmp_path / "downloads"

    def test_unknown_alias_returns_none(self):
        with patch("utils.user_config.get_folder_alias", return_value=None):
            assert data_dir.resolve_path_alias("not-a-real-alias") is None
