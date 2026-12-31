"""Integration tests for app/genie_api.py — FastAPI TestClient, agent mocked."""

import time

import pytest
from langchain_core.messages import AIMessage
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

class TestHealth:
    def test_returns_200(self, api_client):
        resp = api_client.get("/api/health")
        assert resp.status_code == 200

    def test_status_ok(self, api_client):
        resp = api_client.get("/api/health")
        assert resp.json()["status"] == "ok"

    def test_service_name_present(self, api_client):
        resp = api_client.get("/api/health")
        assert "service" in resp.json()


# ---------------------------------------------------------------------------
# Chats CRUD
# ---------------------------------------------------------------------------

class TestChatsEndpoints:
    def test_get_chats_empty(self, api_client):
        resp = api_client.get("/api/chats")
        assert resp.status_code == 200
        assert resp.json()["chats"] == []

    def test_save_chat(self, api_client):
        payload = {
            "id": "c-001",
            "name": "My Chat",
            "messages": [],
            "logs": [],
            "createdAt": 1700000000,
            "updatedAt": 1700000000,
        }
        resp = api_client.post("/api/chats", json=payload)
        assert resp.status_code == 200
        assert resp.json()["id"] == "c-001"

    def test_scheduled_result_is_unread_until_the_app_saves_it(self, api_client):
        from utils.chat_storage import save_scheduled_run
        save_scheduled_run("Morning briefing", [{"user": "news?", "assistant": "Rain"}])
        [chat] = api_client.get("/api/chats/unread").json()["chats"]
        assert [m["content"] for m in chat["messages"]] == ["news?", "Rain"]
        assert chat in api_client.get("/api/chats").json()["chats"]
        assert api_client.post("/api/chats", json={**chat, "unread": False}).status_code == 200
        assert api_client.get("/api/chats/unread").json()["chats"] == []

    def test_get_chats_after_save(self, api_client):
        payload = {
            "id": "c-002",
            "name": "Second",
            "messages": [],
            "logs": [],
            "createdAt": 1700000001,
            "updatedAt": 1700000001,
        }
        api_client.post("/api/chats", json=payload)
        resp = api_client.get("/api/chats")
        ids = [c["id"] for c in resp.json()["chats"]]
        assert "c-002" in ids

    def test_delete_existing_chat(self, api_client):
        payload = {
            "id": "c-del",
            "name": "To Delete",
            "messages": [],
            "logs": [],
            "createdAt": 1700000002,
            "updatedAt": 1700000002,
        }
        api_client.post("/api/chats", json=payload)
        resp = api_client.delete("/api/chats/c-del")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"

    def test_delete_nonexistent_returns_404(self, api_client):
        resp = api_client.delete("/api/chats/ghost-id")
        assert resp.status_code == 404

    def test_save_and_retrieve_messages(self, api_client):
        payload = {
            "id": "c-msgs",
            "name": "With Messages",
            "messages": [{"role": "user", "content": "Hello"}],
            "logs": [],
            "createdAt": 1700000003,
            "updatedAt": 1700000003,
        }
        api_client.post("/api/chats", json=payload)
        resp = api_client.get("/api/chats")
        saved = next(c for c in resp.json()["chats"] if c["id"] == "c-msgs")
        assert saved["messages"][0]["content"] == "Hello"


# ---------------------------------------------------------------------------
# Task store
# ---------------------------------------------------------------------------

class TestTaskEndpoints:
    def test_missing_task_returns_404(self, api_client):
        resp = api_client.get("/api/task/does-not-exist")
        assert resp.status_code == 404

    def test_chat_post_returns_task_id(self, api_client):
        with patch("app.genie_api.run_agent_task", return_value=None):
            resp = api_client.post(
                "/api/chat",
                json={"message": "hello", "file_name": None, "chat_id": None},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert "task_id" in body
        assert body["status"] == "pending"

    def test_task_created_in_store(self, api_client):
        with patch("app.genie_api.run_agent_task", return_value=None):
            resp = api_client.post(
                "/api/chat",
                json={"message": "ping", "file_name": None, "chat_id": None},
            )
        task_id = resp.json()["task_id"]
        task_resp = api_client.get(f"/api/task/{task_id}")
        assert task_resp.status_code == 200
        assert task_resp.json()["task_id"] == task_id


# ---------------------------------------------------------------------------
# Approving a delete in the chat
# ---------------------------------------------------------------------------

class TestConfirmation:
    """The real API, agent graph and delete tool, with a scripted model and no real Recycle Bin."""

    def _poll(self, client, task_id, ready):
        deadline = time.time() + 20
        while time.time() < deadline:
            task = client.get(f"/api/task/{task_id}").json()
            if ready(task):
                return task
            time.sleep(0.02)
        raise AssertionError(f"timed out: {task}")

    @pytest.mark.parametrize("approved", [True, False])
    def test_delete_waits_for_the_answer(self, api_client, tmp_dir, approved):
        path = tmp_dir / "old.txt"
        path.write_text("x")
        call = {"name": "delete_files", "args": {"paths": [str(path)]}, "id": "1"}
        llm = MagicMock()
        llm.invoke.side_effect = [AIMessage(content="", tool_calls=[call]), AIMessage(content="finished")]
        factory = MagicMock()
        factory.return_value.build_for_role.return_value = llm
        factory.return_value.build_fallbacks.return_value = []
        memory = MagicMock()
        memory.return_value.build_context.return_value = ("", "")
        with patch("agents.langgraphagent.LLMClientFactory", factory), \
             patch("agents.langgraphagent.get_mcp_tools_list", return_value=[]), \
             patch("app.genie_api.MemoryManager", memory), \
             patch("tools.desktop_tools.recycle") as recycle:
            task_id = api_client.post("/api/chat", json={"message": "delete old.txt"}).json()["task_id"]
            question = self._poll(api_client, task_id, lambda t: t["confirmation"])["confirmation"]
            assert str(path) in question["question"]
            recycle.assert_not_called()

            url = f"/api/task/{task_id}/confirm"
            assert api_client.post(url, json={"id": "stale", "approved": True}).status_code == 409
            assert api_client.post(url, json={"id": question["id"], "approved": approved}).status_code == 200
            task = self._poll(api_client, task_id, lambda t: t["status"] == "completed")
        assert task["result"] == "finished" and task["confirmation"] is None
        assert recycle.called is approved

    def test_unknown_task(self, api_client):
        assert api_client.post("/api/task/none/confirm", json={"id": "1", "approved": True}).status_code == 404


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

class TestSettingsEndpoints:
    def test_save_and_read_back(self, api_client, tmp_config_dir):
        answer = api_client.post("/api/settings", json={"openrouterKey": "my-key", "memoryEnabled": False})
        assert answer.status_code == 200
        assert answer.json() == api_client.get("/api/settings").json()
        assert answer.json()["keyStatus"] == "saved" and answer.json()["memoryEnabled"] is False
        assert "my-key" not in answer.text

    def test_problem_is_explained(self, api_client, tmp_config_dir):
        answer = api_client.post("/api/settings", json={"folders": [{"name": "x", "path": "C:/no/such/folder"}]})
        assert answer.status_code == 400
        assert "C:/no/such/folder" in answer.json()["detail"]
        assert api_client.post("/api/settings/open-file").status_code == 400  # there is no file yet
        for action in ("sign-in", "sign-out"):
            answer = api_client.post(f"/api/settings/accounts/gmail/{action}")
            assert answer.status_code == 400 and "gmail" in answer.json()["detail"]
        (tmp_config_dir / "config.json").write_text("{", encoding="utf-8")
        assert api_client.get("/api/settings").status_code == 400
