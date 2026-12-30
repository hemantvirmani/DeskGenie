"""Unit tests for the open_item tool and utils/launcher.py. Nothing really opens."""

import sys
from unittest.mock import patch

import pytest

from tools import desktop_tools
from tools.desktop_tools import open_item
from utils import launcher
from utils.confirmation import set_asker

APPS = {"Excel": "xl", "Word": "wd", "Notepad": "np", "Notepad++": "npp", "Google Chrome": "gc",
        "Zoom Workplace": "zw", "Uninstall Zoom Workplace": "uz"}


@pytest.fixture
def opened():
    """Collect what would have opened."""
    items = []
    with patch.object(desktop_tools, "open_path", items.append), patch.object(desktop_tools, "open_link", items.append), \
         patch.object(desktop_tools, "installed_apps", lambda: APPS):
        yield items
    set_asker(None)


def _open(target):
    return open_item.invoke({"target": str(target)})


class TestFilesAndLinks:
    def test_file_and_folder(self, opened, tmp_path):
        file = tmp_path / "report.pdf"
        file.write_text("x")
        assert _open(file).startswith("Opened") and _open(tmp_path).startswith("Opened")
        assert opened == [str(file), str(tmp_path)]

    @pytest.mark.parametrize("link", ["https://example.com/a?b=c", "HTTP://example.com", "mailto:a@example.com"])
    def test_links(self, opened, link):
        assert _open(link).startswith("Opened") and opened == [link]

    @pytest.mark.parametrize("target", ["file:///C:/Windows/notepad.exe", "ms-settings:privacy", "javascript:alert(1)",
                                        "shell:AppsFolder\\xl", "", "   "])
    def test_other_kinds_of_link_do_not_open(self, opened, target):
        assert _open(target).startswith("Error") and opened == []

    def test_missing_file(self, opened, tmp_path):
        assert "not found" in _open(tmp_path / "excel") and opened == []

    def test_no_app_for_the_file(self, opened, tmp_path):
        (tmp_path / "a.xyz").write_text("x")
        with patch.object(desktop_tools, "open_path", side_effect=OSError("No application is associated")):
            assert "No application" in _open(tmp_path / "a.xyz")


class TestPrograms:
    @pytest.mark.parametrize("answer, expected", [(True, "Opened"), (False, "did not approve"), (None, "nobody is there")])
    def test_asks_before_running(self, opened, tmp_path, answer, expected):
        program = tmp_path / "setup.py"
        program.write_text("x")
        program.chmod(0o755)
        questions = []
        set_asker(None if answer is None else lambda question: questions.append(question) or answer)
        assert expected in _open(program)
        assert opened == ([str(program)] if answer else [])
        assert answer is None or str(program) in questions[0]

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows file types")
    def test_which_files_are_programs(self, tmp_path):
        for name in ("a.exe", "A.EXE", "a.bat", "a.cmd", "a.ps1", "a.vbs", "a.js", "a.msi", "a.lnk", "a.reg", "a.py", "a.jar", "a.exe. "):
            assert launcher.is_program(str(tmp_path / name)), name
        for name in ("a.pdf", "a.docx", "a.xlsx", "a.txt", "a.png", "a.mp4", "a.html", "a.zip", "a.exe.txt"):
            assert not launcher.is_program(str(tmp_path / name)), name
        (tmp_path / "folder.exe").mkdir()
        assert not launcher.is_program(str(tmp_path / "folder.exe"))


class TestApps:
    @pytest.mark.parametrize("name, expected", [("excel", "xl"), ("Notepad", "np"), ("chrome", "gc"), ("chrome google", "gc")])
    def test_finds_the_app(self, opened, name, expected):
        assert _open(name).startswith("Opened") and opened == [expected]

    def test_several_matches_are_listed(self, opened):
        result = _open("zoom")
        assert "Zoom Workplace" in result and "Uninstall" in result and opened == []

    def test_unknown_app(self, opened):
        assert "No installed app" in _open("photoshop") and opened == []
