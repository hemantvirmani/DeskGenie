"""Unit tests for the clipboard tools, on a real clipboard that is not the user's."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from tools.custom_tools import read_clipboard, write_clipboard
from utils import clipboard

# A process on another window station does not use the user's clipboard. Browsers put their sandboxes on
# the same one, and can hold its clipboard open.
_IN_USE = 3
_ON_OWN_CLIPBOARD = """
import io, json, struct, sys
import pywintypes, win32clipboard as wc, win32con, win32service
from PIL import Image
station = win32service.CreateWindowStation(None, 0, win32con.MAXIMUM_ALLOWED, None)
station.SetProcessWindowStation()
from utils import clipboard

def put(*formats):
    wc.OpenClipboard(); wc.EmptyClipboard()
    for kind, data in formats:
        wc.SetClipboardData(kind if isinstance(kind, int) else wc.RegisterClipboardFormat(kind), data)
    wc.CloseClipboard()

picture = io.BytesIO(); Image.new("RGB", (20, 10), "red").save(picture, "BMP")
picture = (wc.CF_DIB, picture.getvalue()[14:])
try:
    put()  # it may outlive the process, so an earlier run can have left something
except pywintypes.error:
    sys.exit(3)
results = {"empty": clipboard.read()}
for name, text in (("words", "नमस्ते 🎉\\nsecond line"), ("long", "x" * 300_000), ("blank", "")):
    clipboard.write(text)
    results[name] = clipboard.read() == (text or None)
put((wc.CF_UNICODETEXT, "a\\r\\nb"), picture); results["text_with_picture"] = clipboard.read()
put(picture); results["picture"] = clipboard.read().size
put((wc.CF_HDROP, struct.pack("<IiiII", 20, 0, 0, 0, 1) + "C:\\\\a b.txt\\0C:\\\\c.pdf\\0\\0".encode("utf-16-le"))); results["files"] = clipboard.read()
for name in ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore"):
    put((wc.CF_UNICODETEXT, "hunter2"), (name, bytes(4)))
    try:
        results[name] = clipboard.read()
    except PermissionError:
        results[name] = "refused"
print(json.dumps(results))
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows clipboard")
def test_real_clipboard():
    result = subprocess.run([sys.executable, "-c", _ON_OWN_CLIPBOARD], capture_output=True, encoding="utf-8",
                            cwd=Path(__file__).parents[2])
    if result.returncode == _IN_USE:
        pytest.skip("a browser is using the other clipboard")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "empty": None, "words": True, "long": True, "blank": True, "text_with_picture": "a\nb", "picture": [20, 10],
        "files": ["C:\\a b.txt", "C:\\c.pdf"], "ExcludeClipboardContentFromMonitorProcessing": "refused",
        "Clipboard Viewer Ignore": "refused"}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows clipboard")
def test_waits_while_another_program_holds_it():
    import pywintypes
    import win32clipboard
    with patch.object(win32clipboard, "OpenClipboard", side_effect=pywintypes.error(5, "OpenClipboard", "Access is denied.")) as opening, \
         patch.object(clipboard.time, "sleep"):
        assert "another program" in read_clipboard.invoke({})
    assert opening.call_count == 10


class TestTools:
    @pytest.mark.parametrize("content, expected", [("hello", "hello"), (None, "empty"), (["C:\\a.txt", "C:\\b.txt"], "C:\\a.txt\nC:\\b.txt")])
    def test_read(self, content, expected):
        with patch.object(clipboard, "read", return_value=content):
            assert expected in read_clipboard.invoke({})

    def test_picture_is_saved_for_the_vision_tool(self):
        with patch.object(clipboard, "read", return_value=Image.new("RGB", (30, 20), "blue")):
            result = read_clipboard.invoke({})
        path = Path(result.split("saved at ")[1].split(". Use")[0])
        try:
            with Image.open(path) as image:
                assert image.size == (30, 20) and image.format == "PNG"
        finally:
            path.unlink()

    def test_long_text_comes_in_parts(self):
        with patch.object(clipboard, "read", return_value="a" * 50_000 + "END"):
            assert "END" not in read_clipboard.invoke({}) and read_clipboard.invoke({"start": 50_000}) == "END"

    def test_private(self):
        with patch.object(clipboard, "read", side_effect=PermissionError("a password manager")):
            assert read_clipboard.invoke({}).startswith("Error")

    def test_write(self):
        with patch.object(clipboard, "write") as write:
            assert "5 characters" in write_clipboard.invoke({"text": "hello"})
        write.assert_called_once_with("hello")
