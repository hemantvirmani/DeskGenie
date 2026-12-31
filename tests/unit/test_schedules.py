"""Unit tests for utils/schedules.py and the schedule tools. No test asks a model."""

import json
from datetime import datetime
from unittest.mock import patch

import pytest

from app import config
from tools.custom_tools import cancel_schedule, list_schedules, schedule_skill
from utils import schedules
from utils.schedules import _next_run

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]


@pytest.fixture
def runs(tmp_dir):
    """Keep schedules and two skills in a temporary folder, and collect what would be run."""
    skills = tmp_dir / "skills"
    skills.mkdir()
    for name in ("Morning briefing", "weekly report"):
        (skills / f"{name}.md").write_text("1. Say hi", encoding="utf-8")
    asked = []
    with patch.object(schedules, "get_data_dir", return_value=tmp_dir), \
         patch.object(schedules, "get_skills_dir", return_value=skills), \
         patch.object(schedules, "_run_skill", asked.append):
        yield asked


def _make_due(tmp_dir):
    path = tmp_dir / "schedules.json"
    path.write_text(json.dumps([{**s, "next": "2020-01-01T08:00:00"} for s in json.loads(path.read_text())]))


class TestNextRun:
    @pytest.mark.parametrize("time, days, after, expected", [
        ("08:00", [], datetime(2026, 12, 31, 7, 59), datetime(2026, 12, 31, 8)),
        ("08:00", [], datetime(2026, 12, 31, 8, 0), datetime(2027, 1, 1, 8)),
        ("08:00", WEEKDAYS, datetime(2027, 1, 1, 9), datetime(2027, 1, 4, 8)),  # Friday to Monday
        ("18:30", ["fri"], datetime(2027, 1, 1, 9), datetime(2027, 1, 1, 18, 30)),
        ("8:05", ["thu"], datetime(2027, 1, 1, 9), datetime(2027, 1, 7, 8, 5)),
    ])
    def test_first_fitting_moment(self, time, days, after, expected):
        assert _next_run(time, days, after) == expected


class TestTools:
    def test_schedule_list_and_cancel(self, runs):
        assert "no scheduled skills" in list_schedules.invoke({})
        assert "Scheduled" in schedule_skill.invoke({"skill": "morning Briefing ", "time": "08:00", "days": WEEKDAYS[::-1]})
        assert "Scheduled" in schedule_skill.invoke({"skill": "weekly report", "time": "9:30"})
        lines = {line.split(": ", 1)[1].split(", next")[0]: line.split(":")[0]
                 for line in list_schedules.invoke({}).splitlines()}
        assert set(lines) == {"Morning briefing, mon, tue, wed, thu, fri at 08:00", "weekly report, every day at 9:30"}
        assert "canceled" in cancel_schedule.invoke({"schedule_id": lines["weekly report, every day at 9:30"]})
        assert "Morning briefing" in list_schedules.invoke({}) and "weekly" not in list_schedules.invoke({})
        assert "no schedule with ID" in cancel_schedule.invoke({"schedule_id": "nope"})

    @pytest.mark.parametrize("arguments, expected", [
        ({"skill": "nonsense", "time": "08:00"}, "Saved skills: Morning briefing, weekly report"),
        ({"skill": "weekly report", "time": "8am"}, "Could not read the time"),
        ({"skill": "weekly report", "time": "25:00"}, "Could not read the time"),
    ])
    def test_unusable(self, runs, arguments, expected):
        assert expected in schedule_skill.invoke(arguments)
        assert schedules.list_schedules() == []


class TestRunning:
    def test_missed_runs_happen_once(self, runs, tmp_dir):
        schedules.add_schedule("Morning briefing", "08:00", [])
        schedules.run_due_schedules()
        assert runs == []
        _make_due(tmp_dir)
        schedules.run_due_schedules()
        schedules.run_due_schedules()
        assert runs == ["Morning briefing"]
        assert schedules.list_schedules()[0]["next"] > datetime.now().isoformat()

    def test_a_failed_run_does_not_stop_the_next_one(self, runs, tmp_dir, capsys):
        for skill in ("Morning briefing", "weekly report"):
            schedules.add_schedule(skill, "08:00", [])
        _make_due(tmp_dir)
        with patch.object(schedules, "_run_skill", side_effect=[RuntimeError("no network"), None]) as run:
            schedules.run_due_schedules()
        assert run.call_count == 2 and "no network" in capsys.readouterr().out
        assert all(s["next"] > datetime.now().isoformat() for s in schedules.list_schedules())

    def test_switched_off_and_deleted_in_settings(self, runs, tmp_dir, api_client):
        kept, off, gone = [schedules.add_schedule("weekly report", time, [])["id"] for time in ("08:00", "09:00", "10:00")]

        def change(changes):
            return api_client.post("/api/settings/schedules", json=changes).status_code

        assert change({off: "off", gone: "deleted", "unknown": "deleted"}) == 200
        assert [(s["id"], bool(s["next"])) for s in api_client.get("/api/settings").json()["schedules"]] \
            == [(kept, True), (off, False)]
        assert "every day at 09:00, switched off" in list_schedules.invoke({})
        schedules.run_due_schedules()
        assert runs == []
        # Switched on again, it waits for its next time instead of catching up
        assert change({off: "on"}) == 200
        assert all(s["next"] > datetime.now().isoformat() for s in schedules.list_schedules())
        assert change({off: "maybe"}) == 422

    def test_the_app_runs_them(self, runs, tmp_dir, api_client):
        import time
        with patch.object(config, "DUE_CHECK_SECONDS", 0.05):
            schedules.add_schedule("weekly report", "08:00", [])
            _make_due(tmp_dir)
            deadline = time.time() + 10
            while not runs and time.time() < deadline:
                time.sleep(0.05)
        assert runs == ["weekly report"]

    @pytest.mark.parametrize("answer", ["Sunny", "Error: no credits"])
    def test_the_answer_becomes_a_chat(self, answer, capsys):
        with patch("agents.agents.DeskGenieAgent") as agent, \
             patch("utils.memory.MemoryManager") as memory, \
             patch.object(schedules, "save_scheduled_run") as save, \
             patch.object(schedules, "notify") as notify:
            agent.return_value.return_value = answer
            memory.return_value.build_context.return_value = ("old episode", "Lives in Springfield")
            schedules._run_skill("weekly report")
        request = "Run my skill 'weekly report'."
        # Without the old episode, which could bring back stale answers
        agent.return_value.assert_called_once_with(request, semantic_context="Lives in Springfield")
        save.assert_called_once_with("Weekly report", [{"user": request, "assistant": answer}])
        assert notify.call_args.args[0] == "Weekly report"
        assert ("Error: no credits" in capsys.readouterr().out) == (answer != "Sunny")
