"""Unit tests for utils/chat_storage.py — real file I/O in tmp dirs."""

import json
import re
from datetime import datetime
from unittest.mock import patch

import pytest
from utils import chat_storage
from utils.chat_storage import (list_chats, get_chat, save_chat, delete_chat, save_all_chats, list_unread_chats,
                                save_scheduled_run)


def _write_chat(chats_dir, chat: dict):
    path = chats_dir / f"{chat['id']}.json"
    path.write_text(json.dumps(chat), encoding="utf-8")


class TestListChats:
    def test_empty_dir_returns_empty(self, tmp_chats_dir):
        assert list_chats() == []

    def test_returns_saved_chats(self, tmp_chats_dir, sample_chat):
        _write_chat(tmp_chats_dir, sample_chat)
        result = list_chats()
        assert len(result) == 1
        assert result[0]["id"] == "chat-001"

    def test_sorted_newest_first(self, tmp_chats_dir):
        old = {"id": "old", "name": "Old", "messages": [], "logs": [], "createdAt": 1000, "updatedAt": 1000}
        new = {"id": "new", "name": "New", "messages": [], "logs": [], "createdAt": 2000, "updatedAt": 2000}
        _write_chat(tmp_chats_dir, old)
        _write_chat(tmp_chats_dir, new)
        result = list_chats()
        assert result[0]["id"] == "new"
        assert result[1]["id"] == "old"

    def test_skips_invalid_json(self, tmp_chats_dir):
        (tmp_chats_dir / "broken.json").write_text("not json", encoding="utf-8")
        result = list_chats()
        assert result == []


class TestGetChat:
    def test_found(self, tmp_chats_dir, sample_chat):
        _write_chat(tmp_chats_dir, sample_chat)
        result = get_chat("chat-001")
        assert result["id"] == "chat-001"
        assert result["name"] == "Test Chat"

    def test_not_found_returns_none(self, tmp_chats_dir):
        assert get_chat("nonexistent") is None

    def test_returns_full_object(self, tmp_chats_dir, sample_chat):
        _write_chat(tmp_chats_dir, sample_chat)
        result = get_chat("chat-001")
        assert result["messages"] == []
        assert result["updatedAt"] == 1700000100


class TestSaveChat:
    def test_saves_successfully(self, tmp_chats_dir, sample_chat):
        assert save_chat(sample_chat) is True
        assert (tmp_chats_dir / "chat-001.json").exists()

    def test_saved_content_is_correct(self, tmp_chats_dir, sample_chat):
        save_chat(sample_chat)
        data = json.loads((tmp_chats_dir / "chat-001.json").read_text(encoding="utf-8"))
        assert data["name"] == "Test Chat"

    def test_missing_id_returns_false(self, tmp_chats_dir):
        assert save_chat({"name": "no-id"}) is False

    def test_overwrites_existing(self, tmp_chats_dir, sample_chat):
        save_chat(sample_chat)
        updated = {**sample_chat, "name": "Updated Name"}
        save_chat(updated)
        result = get_chat("chat-001")
        assert result["name"] == "Updated Name"


class TestDeleteChat:
    def test_deletes_existing(self, tmp_chats_dir, sample_chat):
        _write_chat(tmp_chats_dir, sample_chat)
        assert delete_chat("chat-001") is True
        assert not (tmp_chats_dir / "chat-001.json").exists()

    def test_missing_returns_false(self, tmp_chats_dir):
        assert delete_chat("nonexistent") is False


class TestSaveAllChats:
    def test_saves_all(self, tmp_chats_dir):
        chats = [
            {"id": "c1", "name": "A", "messages": [], "logs": [], "createdAt": 1, "updatedAt": 1},
            {"id": "c2", "name": "B", "messages": [], "logs": [], "createdAt": 2, "updatedAt": 2},
        ]
        assert save_all_chats(chats) is True
        assert get_chat("c1") is not None
        assert get_chat("c2") is not None

    def test_empty_list_returns_true(self, tmp_chats_dir):
        assert save_all_chats([]) is True


class TestScheduledRuns:
    STEPS = [{"user": "news?", "assistant": "Rain"}, {"user": "email?", "assistant": "None"}]

    def _save(self, task, milliseconds):
        with patch.object(chat_storage, "datetime") as clock:
            clock.now.return_value = datetime.fromtimestamp(1_800_000_000 + milliseconds / 1000)
            assert save_scheduled_run(task, self.STEPS)

    def test_saved_as_an_unread_chat(self, tmp_chats_dir, sample_chat):
        save_chat(sample_chat)
        assert save_scheduled_run("Morning briefing: नमस्ते/2", self.STEPS)
        [chat] = list_unread_chats()
        assert re.fullmatch(r"\w{3} \d{1,2}, \d{1,2}:\d\d [AP]M - Morning briefing: नमस्ते/2", chat["name"])
        assert [(m["role"], m["content"]) for m in chat["messages"]] == [
            ("user", "news?"), ("assistant", "Rain"), ("user", "email?"), ("assistant", "None")]
        assert len(list_chats()) == 2

    def test_runs_at_the_same_moment_are_all_kept(self, tmp_chats_dir):
        for _ in range(3):
            self._save("Mail", 0)
        assert len(list_unread_chats()) == 3

    def test_keeps_the_newest_unopened_runs_of_each_task(self, tmp_chats_dir):
        self._save("Mail", 0)
        self._save("Mail 2", 1)  # its ID starts like the other task's
        opened = {**list_unread_chats()[1], "unread": False}
        save_chat(opened)
        for number in range(12):
            self._save("Mail", 10 + number)
        kept = [c["id"] for c in list_chats()]
        assert opened["id"] in kept and "scheduled_Mail_2_1800000000001" in kept
        assert sorted(set(kept) - {opened["id"], "scheduled_Mail_2_1800000000001"}) == [
            f"scheduled_Mail_18000000000{number}" for number in range(12, 22)]
