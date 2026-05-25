"""Integration tests for app/genie_api.py — FastAPI TestClient, agent mocked."""

import pytest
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
