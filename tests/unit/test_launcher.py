"""Unit tests for utils/launcher.py, with real files."""

import sys

import pytest

from utils.launcher import find_paths


class TestFindPaths:
    @pytest.fixture
    def folder(self, tmp_path):
        for name in ("a.txt", "my report (1).pdf"):
            (tmp_path / name).write_text("x")
        return tmp_path

    @pytest.mark.parametrize("text, names", [
        ("Saved to {d}my report (1).pdf.", ["my report (1).pdf"]),
        ("`{d}a.txt` and again `{d}a.txt`", ["a.txt"]),
        ("They are {d}a.txt, and {d}my report (1).pdf is new", ["a.txt", "my report (1).pdf"]),
        ("**{d}a.txt**\n({d}my report (1).pdf)", ["a.txt", "my report (1).pdf"]),
        ("{d}gone.txt is missing", []),
        ("Nothing here, not even https://example.com/a.txt", []),
    ])
    def test_finds_what_exists(self, folder, text, names):
        assert find_paths(text.format(d=f"{folder}{'/' if sys.platform != 'win32' else chr(92)}")) \
            == [str(folder / name) for name in names]

    def test_folder(self, folder):
        assert find_paths(f"They are in {folder}.") == [str(folder)]

    def test_leaves_out_programs(self, folder):
        program = folder / "run.bat"
        program.write_text("x")
        program.chmod(0o755)
        assert find_paths(str(program)) == []

    def test_at_most_five(self, folder):
        files = [folder / f"{i}.txt" for i in range(9)]
        for file in files:
            file.write_text("x")
        assert len(find_paths("\n".join(map(str, files)))) == 5
