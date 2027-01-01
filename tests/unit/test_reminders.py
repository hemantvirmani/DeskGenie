"""Unit tests for utils/reminders.py, the reminder tools and the tray notifications."""

import asyncio
import datetime
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest

from app import config
from tools.custom_tools import cancel_reminder, list_reminders, set_reminder
from utils import notifications, reminders
from utils.chat_storage import list_unread_chats

NOW = datetime.datetime(2026, 12, 29, 16, 30)


class _Clock(datetime.datetime):
    """A clock that stands still."""

    @classmethod
    def now(cls, tz=None):
        return NOW


@pytest.fixture
def shown(tmp_chats_dir, tmp_dir):
    """Keep reminders in a temporary folder, and collect the notifications."""
    messages = []
    notifications.set_notifier(lambda title, message: messages.append((title, message)))
    with patch.object(reminders, "get_data_dir", return_value=tmp_dir):
        yield messages
    notifications.set_notifier(None)


@pytest.fixture
def still_clock():
    """Make it 4:30 PM on Tuesday, December 29, 2026 for the tools."""
    with patch("tools.custom_tools.datetime", MagicMock(datetime=_Clock, timedelta=datetime.timedelta)):
        yield


@pytest.mark.usefixtures("still_clock")
class TestSetReminder:
    @pytest.mark.parametrize("when, expected", [
        ({"date_time": "17:00"}, "2026-12-29T17:00:00"),
        ({"date_time": "9:05"}, "2026-12-30T09:05:00"),
        ({"date_time": "16:30"}, "2026-12-30T16:30:00"),
        ({"date_time": "2027-01-02 08:00"}, "2027-01-02T08:00:00"),
        ({"date_time": " 2027-01-02T08:00:30 "}, "2027-01-02T08:00:30"),
        ({"in_minutes": 45}, "2026-12-29T17:15:00"),
        ({"in_minutes": 0.5}, "2026-12-29T16:30:30"),
    ])
    def test_time(self, shown, when, expected):
        assert set_reminder.invoke({"text": "Call", **when}).startswith("Reminder set")
        [reminder] = reminders.list_reminders()
        assert reminder["time"] == expected

    def test_a_time_with_a_zone_becomes_local(self, shown):
        utc = datetime.datetime(2027, 1, 2, 8, tzinfo=datetime.timezone.utc)
        set_reminder.invoke({"text": "Call", "date_time": utc.isoformat()})
        assert reminders.list_reminders()[0]["time"] == utc.astimezone().replace(tzinfo=None).isoformat()

    @pytest.mark.parametrize("when, expected", [
        ({}, "Say when"), ({"date_time": "5pm"}, "Could not read"), ({"date_time": "25:00"}, "Could not read"),
        ({"date_time": "tomorrow at nine"}, "Could not read"),
        ({"date_time": "2026-12-29 16:00"}, "has passed. It is now Tuesday 2026-12-29 16:30"),
    ])
    def test_unusable_time(self, shown, when, expected):
        assert expected in set_reminder.invoke({"text": "Call", **when})
        assert reminders.list_reminders() == []


class TestListAndCancel:
    def test_soonest_first(self, shown):
        assert "no reminders" in list_reminders.invoke({})
        for text, day in (("later", 9), ("sooner", 3)):
            reminders.add_reminder(text, datetime.datetime(2030, 1, day, 17, 5))
        lines = list_reminders.invoke({}).splitlines()
        assert ["Thu, Jan 3 at 5:05 PM - sooner" in lines[0], "Wed, Jan 9 at 5:05 PM - later" in lines[1]] == [True, True]

        assert "canceled" in cancel_reminder.invoke({"reminder_id": lines[0].split(":")[0]})
        assert [r["text"] for r in reminders.list_reminders()] == ["later"]
        assert "no reminder with ID" in cancel_reminder.invoke({"reminder_id": "nope"})

    def test_several_at_once(self, shown):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: reminders.add_reminder(str(n), datetime.datetime(2030, 1, 1)), range(40)))
        assert len({r["id"] for r in reminders.list_reminders()}) == 40


class TestShowing:
    def test_shows_what_is_due_once(self, shown):
        now = datetime.datetime.now()
        reminders.add_reminder("missed", now - datetime.timedelta(days=2))
        reminders.add_reminder("नमस्ते", now - datetime.timedelta(seconds=1))
        reminders.add_reminder("later", now + datetime.timedelta(hours=1))
        reminders.show_due_reminders()
        reminders.show_due_reminders()
        assert shown == [("Reminder", "missed"), ("Reminder", "नमस्ते")]
        assert [r["text"] for r in reminders.list_reminders()] == ["later"]
        assert sorted(c["messages"][1]["content"] for c in list_unread_chats()) == ["⏰ missed", "⏰ नमस्ते"]

    def test_never_drops_unopened_ones(self, shown):
        for number in range(15):
            reminders.add_reminder(str(number), datetime.datetime(2020, 1, 1))
        reminders.show_due_reminders()
        assert len(shown) == 15 and len(list_unread_chats()) == 15

    def test_a_full_disk_does_not_stop_the_notification(self, shown):
        reminders._path().write_text(json.dumps([{"id": "a", "time": "2020-01-01T00:00:00", "text": "Hi"}]))
        with patch.object(reminders, "save_scheduled_run", side_effect=OSError("disk full")):
            reminders.show_due_reminders()
        assert shown == [("Reminder", "Hi")] and reminders.list_reminders() == []

    def test_app_shows_them_and_survives_a_damaged_file(self, shown, api, tmp_dir):
        import time
        with patch.object(config, "DUE_CHECK_SECONDS", 0.05):
            (tmp_dir / "reminders.json").write_text("not json")
            time.sleep(0.2)
            (tmp_dir / "reminders.json").write_text(json.dumps([{"id": "a", "time": "2020-01-01T00:00:00", "text": "Hi"}]))
            deadline = time.time() + 10
            while not shown and time.time() < deadline:
                time.sleep(0.05)
        assert shown == [("Reminder", "Hi")]

    def test_stops_quietly_when_the_app_closes(self, shown, capsys):
        async def watch_while_closing():
            closed = ThreadPoolExecutor()
            closed.shutdown()
            asyncio.get_running_loop().set_default_executor(closed)
            await asyncio.wait_for(reminders.watch_reminders(), 5)

        asyncio.run(watch_while_closing())
        assert capsys.readouterr().out == ""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows tray icon")
class TestTrayNotifications:
    @pytest.fixture
    def icon(self):
        from windows import tray
        window = MagicMock()
        with patch.object(tray.threading, "Thread"):
            icon = tray.create_tray(window, MagicMock())
        icon.window = window
        yield icon
        notifications.set_notifier(None)

    def test_long_text_is_cut_to_the_limits_of_windows(self, icon):
        with patch.object(icon, "_message") as message:
            notifications.notify("T" * 100, "m" * 1000)
        assert len(message.call_args.kwargs["szInfoTitle"]) == 63 and len(message.call_args.kwargs["szInfo"]) == 255

    def test_click_opens_the_window(self, icon):
        icon._menu_handle = None  # set once the icon is showing
        icon._on_notify(0, 0x0404)  # it went away on its own
        icon.window.show.assert_not_called()
        icon._on_notify(0, 0x0405)
        icon.window.show.assert_called_once()


def test_nothing_happens_without_the_desktop_app():
    notifications.notify("title", "message")
