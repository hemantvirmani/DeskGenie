"""Unit tests for utils/python_runner.py and utils/python_guard.py. Each one runs real Python code."""

import json
import sys
import time

import pytest

from utils.confirmation import set_asker
from utils.python_runner import run_python


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "old.txt").write_text("old")
    (tmp_path / "other.txt").write_text("other")
    return tmp_path


@pytest.fixture
def ask():
    """Set the user's answer, and collect the questions they saw."""
    questions = []

    def answer_with(approved):
        set_asker(lambda question: questions.append(question) or approved)
        return questions

    yield answer_with
    set_asker(None)


def _run(folder, code, timeout=30):
    return run_python(f"import os, shutil, pathlib, subprocess\nos.chdir({str(folder)!r})\n{code}", timeout)


REPLACING = [
    "open('old.txt', 'w').write('new')",
    "open('old.txt', 'r+').write('new')",
    "pathlib.Path('old.txt').write_text('new')",
    "os.write(os.open('old.txt', os.O_WRONLY | os.O_TRUNC), b'new')",
    "open('new.txt', 'w').write('new'); shutil.copyfile('new.txt', 'old.txt')",
    "open('new.txt', 'w').write('new'); shutil.copy2('new.txt', 'old.txt')",
    "open('new.txt', 'w').write('new'); os.replace('new.txt', 'old.txt')",
    "import openpyxl; openpyxl.Workbook().save('old.txt')",
    "import docx; docx.Document().save('old.txt')",
    "import pandas; pandas.DataFrame({'a': [1]}).to_csv('old.txt')",
    "from PIL import Image; Image.new('RGB', (5, 5)).save('old.txt', 'PNG')",
    "os.truncate('old.txt', 1)",
    "exec(\"open('OLD.TXT', 'w')\")",
    "os.link('old.txt', 'link.txt'); open('link.txt', 'w').write('new')",
]
DELETING = [
    "os.remove('old.txt')",
    "pathlib.Path('old.txt').unlink()",
    "shutil.rmtree(os.getcwd())",
    "os.rename('old.txt', 'x.txt'); os.remove('x.txt')",
    "os.mkdir('sub'); shutil.move('old.txt', 'sub'); shutil.rmtree('sub')",
    "os.mkdir('sub'); os.rename('old.txt', 'sub/x'); os.rename('sub', 'sub2'); shutil.rmtree('sub2')",
    "os.mkdir('a'); open('a/f', 'w').close(); os.rename('a', 'b'); os.rename('old.txt', 'b/old.txt'); shutil.rmtree('b')",
]


def _run_each(folder, codes):
    """Run every code in its own folder, all in one process. Returns the error of each, or None."""
    for number in range(len(codes)):
        (folder / str(number)).mkdir()
        (folder / str(number) / "old.txt").write_text("old")
    exit_code, output, errors = _run(folder, f"""
import json
results = []
for number, code in enumerate({codes!r}):
    os.chdir(os.path.join({str(folder)!r}, str(number)))
    try:
        exec(code)
        results.append(None)
    except PermissionError as e:
        results.append(str(e))
    os.chdir({str(folder)!r})
print(json.dumps(results))""")
    assert exit_code == 0, errors
    return zip(codes, sorted(folder.iterdir(), key=lambda path: int(path.name)), json.loads(output))


class TestReplacing:
    def test_no_keeps_the_file(self, tmp_path, ask):
        ask(False)
        for code, own, error in _run_each(tmp_path, REPLACING):
            assert error and "did not approve" in error, code
            assert (own / "old.txt").read_text() == "old", code

    def test_yes_replaces_it(self, tmp_path, ask):
        questions = ask(True)
        for code, own, error in _run_each(tmp_path, REPLACING):
            assert error is None and (own / "old.txt").read_bytes() != b"old", code
            assert len([q for q in questions if f"{own}\n" in q]) == 1, code

    def test_nobody_to_ask(self, folder):
        exit_code, _, errors = _run(folder, REPLACING[0])
        assert exit_code == 1 and "nobody is there" in errors
        assert (folder / "old.txt").read_text() == "old"

    def test_one_yes_covers_only_that_folder(self, folder, ask):
        questions = ask(True)
        (folder / "sub").mkdir()
        (folder / "sub" / "deep.txt").write_text("deep")
        exit_code, _, errors = _run(folder, "for f in ('old.txt', 'other.txt', 'sub/deep.txt'): open(f, 'w').write('new')")
        assert exit_code == 0, errors
        assert len(questions) == 2 and "old.txt" in questions[0] and "deep.txt" in questions[1]

    def test_a_no_is_not_asked_again(self, folder, ask):
        questions = ask(False)
        _run(folder, "for f in ('old.txt', 'other.txt', 'old.txt'):\n    try: open(f, 'w')\n    except OSError: pass")
        assert len(questions) == 1
        assert (folder / "other.txt").read_text() == "other"


class TestDeleting:
    def test_never_deletes_even_if_the_user_would_approve(self, tmp_path, ask):
        questions = ask(True)
        for code, own, error in _run_each(tmp_path, DELETING):
            assert error and "delete_files" in error, code
            assert b"old" in [p.read_bytes() for p in own.rglob("*") if p.is_file()], code
        assert questions == []


class TestPrograms:
    @pytest.mark.parametrize("code", [
        "subprocess.run([PY, '-c', \"open('ran', 'w')\"], check=True)",
        "os.system('echo open()> ran')",
    ])
    def test_asks_first(self, folder, ask, code):
        code = f"PY = {sys.executable!r}\n{code}"
        questions = ask(False)
        assert _run(folder, code)[0] == 1 and not (folder / "ran").exists()
        assert len(questions) == 1 and "open(" in questions[0]
        ask(True)
        exit_code, _, errors = _run(folder, code)
        assert exit_code == 0, errors
        assert (folder / "ran").exists()


class TestOrdinaryCode:
    def test_never_asks_about_its_own_files(self, folder, ask):
        questions = ask(False)
        exit_code, output, errors = _run(folder, """
import tempfile, openpyxl, pandas
open('new.txt', 'w').write('1'); open('new.txt', 'w').write('2'); os.remove('new.txt')
os.makedirs('a/b'); open('a/b/c', 'w').close(); shutil.rmtree('a')
with tempfile.TemporaryDirectory() as t: open(t + '/x', 'w').close()
with tempfile.NamedTemporaryFile() as f: f.write(b'x')
openpyxl.Workbook().save('w.xlsx'); pandas.DataFrame({'a': [1]}).to_excel('w.xlsx')
open('old.txt', 'a').write('+more'); shutil.copy2('old.txt', 'copy.txt'); os.rename('other.txt', 'renamed.txt')
print(open('old.txt').read())
""")
        assert (exit_code, output, questions) == (0, "old+more\n", []), errors

    def test_never_asks_when_python_looks_up_the_windows_version(self, folder, ask):
        questions = ask(False)
        exit_code, output, errors = _run(folder, "print(subprocess.check_output('ver', shell=True, text=True))")
        assert (exit_code, questions) == (0, []) and "Windows" in output, errors

    def test_error_shows_the_line_and_not_the_guard(self, folder):
        exit_code, _, errors = run_python("x = 1\nraise ValueError('boom')", 30)
        assert exit_code == 1 and "line 2" in errors and "ValueError: boom" in errors
        assert "python_guard" not in errors

    @pytest.mark.parametrize("code, expected", [("import sys; sys.exit(3)", 3), ("def :", 1), ("input()", 1)])
    def test_exit_codes(self, code, expected):
        assert run_python(code, 30)[0] == expected

    def test_long_code_and_output(self):
        exit_code, output, errors = run_python("import sys\n" + "x = 1\n" * 20_000 +
                                               "sys.stderr.write('e' * 200_000); print('o' * 200_000)", 30)
        assert exit_code == 0 and len(output) == 200_001 and len(errors) == 200_000


class TestTimeLimit:
    def test_stops_code_that_runs_too_long(self):
        start = time.time()
        assert run_python("import time; time.sleep(60)", 1)[0] is None
        assert time.time() - start < 10

    def test_waiting_for_the_user_does_not_count(self, folder):
        set_asker(lambda question: time.sleep(2.5) or True)
        try:
            assert _run(folder, "open('old.txt', 'w').write('new')", timeout=2)[0] == 0
        finally:
            set_asker(None)
