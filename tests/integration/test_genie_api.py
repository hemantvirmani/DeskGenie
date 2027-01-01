"""Integration tests for app/genie_api.py, called as the page does, with the agent mocked."""

import asyncio
import concurrent.futures
import json
import threading
import time
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import AIMessage

from resources.ui_strings import APIStrings as S
from utils.confirmation import ask_user
from utils.log_streamer import get_global_logger
from utils.settings import SettingsError


def _wait_for(find):
    """Wait until a function returns something, and return that."""
    deadline = time.time() + 20
    while time.time() < deadline:
        if found := find():
            return found
        time.sleep(0.02)
    raise AssertionError("timed out")


def _in_thread(call):
    """Run a call as pywebview does. Returns the thread and a list that receives the result or the error."""
    results = []

    def run():
        try:
            results.append(call())
        except Exception as e:
            results.append(e)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, results


class TestForPywebview:
    def test_the_page_sees_only_the_functions_it_needs(self, api):
        """pywebview offers everything without an underscore to the page, also from attributes."""
        assert [name for name in dir(api) if not name.startswith("_")] == [
            "answer_question", "change_schedules", "delete_chat", "get_settings", "list_chats", "list_unread_chats",
            "open_config_file", "open_item", "save_chat", "save_settings", "send_message", "sign_in", "sign_out",
            "stop_message"]

    def test_answers_can_be_sent_as_json(self, api, sample_chat, tmp_config_dir):
        api.save_chat(sample_chat)
        assert json.loads(json.dumps(api.list_chats())) == [sample_chat]
        json.dumps(api.get_settings())


class TestChats:
    def test_save_read_and_delete(self, api, sample_chat):
        assert api.list_chats() == []
        chat = {**sample_chat, "messages": [{"role": "user", "content": "Hello"}]}
        assert api.save_chat(chat)
        assert api.list_chats() == [chat]
        assert api.delete_chat(chat["id"])
        assert api.list_chats() == [] and api.delete_chat(chat["id"]) is False

    def test_scheduled_result_is_unread_until_the_page_saves_it(self, api):
        from utils.chat_storage import save_scheduled_run
        save_scheduled_run("Morning briefing", [{"user": "news?", "assistant": "Rain"}])
        [chat] = api.list_unread_chats()
        assert [m["content"] for m in chat["messages"]] == ["news?", "Rain"]
        assert chat in api.list_chats()
        api.save_chat({**chat, "unread": False})
        assert api.list_unread_chats() == []


class TestSendMessage:
    @pytest.fixture
    def memory(self):
        with patch("app.genie_api.MemoryManager") as memory:
            memory.return_value.build_context.return_value = ("episode", "fact")
            yield memory.return_value

    def test_answer_logs_and_memory(self, api, events, memory, sample_chat):
        api.save_chat({**sample_chat, "messages": [{"role": "user", "content": "Q1"}, {"role": "assistant", "content": "A1"}]})

        def agent(message, **context):
            assert (message, context) == ("Q2", {
                "chat_history": [{"user": "Q1", "assistant": "A1"}], "episodic_context": "episode", "semantic_context": "fact"})
            return "A2"

        with patch("app.genie_api.DeskGenieAgent", side_effect=lambda logger: logger.tool_call("Web Search", "cats") or agent):
            assert api.send_message("t1", "Q2", sample_chat["id"]) == {"answer": "A2", "paths": []}
        assert events[0] == {"taskId": "t1", "log": {
            "level": "tool", "message": "* Web Search: cats", "step": {"name": "Web Search", "about": ""}}}
        assert events[1]["log"]["level"] == "success" and len(events) == 2
        memory.post_run_index.assert_called_once_with(
            chat_id=sample_chat["id"], chat_name="Test Chat", msg_index=2, question="Q2", answer="A2")

    def test_failure_reaches_the_page(self, api, events, memory):
        with patch("app.genie_api.DeskGenieAgent", side_effect=RuntimeError("no key")):
            with pytest.raises(RuntimeError, match="no key"):
                api.send_message("t1", "hi", None)
        assert events == [{"taskId": "t1", "log": {"level": "error", "message": S.CHAT_FAILED.format(error="no key")}}]

    def test_memory_command_does_not_ask_the_agent(self, api, memory):
        memory.clear_episodic.return_value = "Cleared"
        with patch("app.genie_api.DeskGenieAgent") as agent:
            assert api.send_message("t1", "/clear-episodic", None)["answer"] == "Cleared"
        agent.assert_not_called()


class TestQuestions:
    """The real API, agent graph and delete tool, with a scripted model and no real Recycle Bin."""

    @pytest.fixture
    def delete(self, api, events, tmp_dir):
        """Ask to delete a file, and wait until DeskGenie asks back."""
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
            thread, results = _in_thread(lambda: api.send_message("t1", "delete old.txt", None))
            question = _wait_for(lambda: [e["question"] for e in events if e.get("question")])[0]
            assert str(path) in question["question"] and results == []
            yield question["id"], thread, results, recycle

    @pytest.mark.parametrize("approved", [True, False])
    def test_delete_waits_for_the_answer(self, api, events, delete, approved):
        question_id, thread, results, recycle = delete
        recycle.assert_not_called()
        with pytest.raises(ValueError, match=S.QUESTION_CLOSED):
            api.answer_question("t1", "stale", True)
        api.answer_question("t1", question_id, approved)
        thread.join(20)
        assert results == [{"answer": "finished", "paths": []}] and recycle.called is approved
        assert [e["question"] for e in events if "question" in e][1:] == [None]  # the page removes the question
        with pytest.raises(ValueError):
            api.answer_question("t1", question_id, True)


    def test_stop_answers_no_and_ends_the_request(self, api, events, delete):
        question_id, thread, results, recycle = delete
        api.stop_message("t1")
        thread.join(5)
        assert results == [None]
        time.sleep(0.5)  # the work ends by itself
        recycle.assert_not_called()
        assert not [e for e in events if e.get("log", {}).get("level") == "error"]
        api.stop_message("t1")  # too late, but no problem


class TestStopping:
    def test_the_page_does_not_wait_and_nothing_is_remembered(self, api, events):
        started, go_on = threading.Event(), threading.Event()

        def agent(message, **context):
            started.set()
            go_on.wait(10)
            get_global_logger().info("too late")
            return "answer"

        with patch("app.genie_api.MemoryManager") as memory, patch("app.genie_api.DeskGenieAgent", return_value=agent):
            memory.return_value.build_context.return_value = ("", "")
            thread, results = _in_thread(lambda: api.send_message("t1", "hi", "chat"))
            assert started.wait(10)
            api.stop_message("t1")
            thread.join(5)
            assert results == [None]
            go_on.set()
            _wait_for(lambda: not [t for t in threading.enumerate() if t.name == "deskgenie-request"])
            memory.return_value.post_run_index.assert_not_called()
        assert events == []


class TestOpenItem:
    def test_opens_what_an_answer_names(self, api, tmp_dir):
        path = tmp_dir / "report.pdf"
        path.write_text("x")
        with patch("app.genie_api.MemoryManager") as memory, \
             patch("app.genie_api.DeskGenieAgent", return_value=lambda message, **context: f"Saved to {path}."):
            memory.return_value.build_context.return_value = ("", "")
            [found] = api.send_message("t1", "make it", None)["paths"]
        with patch("app.genie_api.open_path") as open_path:
            api.open_item(found)
            open_path.assert_called_once_with(str(path))

    def test_refuses_programs_and_missing_files(self, api, tmp_dir):
        program = tmp_dir / "run.bat"
        program.write_text("x")
        program.chmod(0o755)
        with patch("app.genie_api.open_path") as open_path:
            for path in (program, tmp_dir / "gone.pdf"):
                with pytest.raises(ValueError, match=path.name):
                    api.open_item(str(path))
            open_path.assert_not_called()


class TestQuitting:
    def test_ends_open_questions_and_sign_ins(self, tmp_dir):
        """Both wait for the user, which would keep the app running."""
        from app import genie_api

        async def never_signs_in(key):
            await asyncio.Event().wait()

        answers = []

        def ask(message, **context):
            answers.append(ask_user("Delete?"))

        shown = []
        with patch("app.genie_api.get_scheduler"), patch("app.genie_api.load_jobs"), \
             patch("app.genie_api.get_server_tools"), patch("app.genie_api.set_global_logger"), \
             patch("app.genie_api.MemoryManager") as memory, \
             patch("app.genie_api.DeskGenieAgent", return_value=ask), \
             patch("app.genie_api.settings.sign_in_account", never_signs_in), \
             patch("utils.reminders.get_data_dir", return_value=tmp_dir), \
             patch("utils.schedules.get_data_dir", return_value=tmp_dir):
            memory.return_value.build_context.return_value = ("", "")
            with genie_api.open_api(shown.append) as api:
                chat, results = _in_thread(lambda: api.send_message("t1", "delete it", None))
                sign_in, errors = _in_thread(lambda: api.sign_in("gmail"))
                _wait_for(lambda: shown)
            chat.join(5)
            sign_in.join(5)
            _wait_for(lambda: answers)
        assert answers == [False] and results == [None] and isinstance(errors[0], concurrent.futures.CancelledError)


class TestSettings:
    def test_save_and_read_back(self, api, tmp_config_dir):
        answer = api.save_settings({"openrouterKey": "my-key", "memoryEnabled": False})
        assert answer == api.get_settings()
        assert answer["keyStatus"] == "saved" and answer["memoryEnabled"] is False
        assert "my-key" not in json.dumps(answer)

    def test_problem_is_explained(self, api, tmp_config_dir):
        with pytest.raises(SettingsError, match="C:/no/such/folder"):
            api.save_settings({"folders": [{"name": "x", "path": "C:/no/such/folder"}]})
        with pytest.raises(SettingsError):
            api.open_config_file()  # there is no file yet
        for change_account in (api.sign_in, api.sign_out):
            with pytest.raises(SettingsError, match="gmail"):
                change_account("gmail")
        (tmp_config_dir / "config.json").write_text("{", encoding="utf-8")
        with pytest.raises(SettingsError):
            api.get_settings()
