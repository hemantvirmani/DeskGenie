"""What the page in the window can call, and the work that runs while the app is open."""

import asyncio
import os
import threading
import time
from concurrent.futures import Future
from contextlib import contextmanager
from typing import Any, Callable, Coroutine, Dict, Iterator, List, Optional, Tuple

from agents.agents import DeskGenieAgent
from tools.mcp_tools import get_server_tools
from utils import chat_storage, schedules, settings
from utils.confirmation import ChatAsker, set_asker
from utils.langfuse_tracking import track_session
from utils.launcher import find_paths, is_program, open_path
from utils.log_streamer import LogStreamer, Logger, set_global_logger, set_request_logger
from utils.memory import MemoryManager
from utils.reminders import watch_reminders
from utils.scheduler import get_scheduler, load_jobs
from utils.stopping import StopSwitch, check_stopped, set_stop_switch
from utils.user_config import get_memory_config
from resources.ui_strings import APIStrings as S

Send = Callable[[Dict[str, Any]], None]

_watchers = set()


class GenieApi:
    """Functions that the page calls as ``window.pywebview.api.<name>(...)``.

    pywebview runs every call in its own thread, so a call may take as long as it needs. The page
    gets what it returns, or an error with the message of the exception it raises. Names that start
    with an underscore are not visible to the page.
    """

    def __init__(self, send: Send, loop: asyncio.AbstractEventLoop) -> None:
        """Create the API.

        Args:
            send: Shows an event of a running request on the page: ``taskId`` with a ``log`` entry, or
                with the ``question`` that waits for a yes or no (None once it is closed).
            loop: Running event loop for sign-ins, which can cancel each other.
        """
        self._send = send
        self._loop = loop
        self._requests: Dict[str, Tuple[ChatAsker, StopSwitch]] = {}

    # --- Chat ---

    def send_message(self, task_id: str, message: str, chat_id: Optional[str]) -> Optional[Dict[str, Any]]:
        """Send a message to the agent and wait for its answer.

        Args:
            task_id: Any new ID. The events of this request carry it.
            message: What the user wrote.
            chat_id: The chat it belongs to.

        Returns:
            The ``answer``, and the ``paths`` of files and folders in it that the user can open. None if the user
            stopped the request.
        """
        switch = StopSwitch()
        logger = LogStreamer(lambda entry: switch.is_stopped or self._send({"taskId": task_id, "log": entry}))
        asker = ChatAsker(lambda question: self._send({"taskId": task_id, "question": question}))

        def work() -> str:
            # Handle memory slash commands before invoking the agent
            if message.strip().lower().startswith("/clear-"):
                return _handle_memory_command(message)
            set_request_logger(logger)
            set_asker(asker)
            set_stop_switch(switch)
            return _run_agent(task_id, message, chat_id, logger)

        self._requests[task_id] = (asker, switch)
        ended = threading.Event()
        switch.add_action(asker.close)
        switch.add_action(ended.set)
        try:
            result = _start(work)
            result.add_done_callback(lambda _: ended.set())
            ended.wait()  # a stopped request does not wait for its last step
            if switch.is_stopped:
                return None
            answer = result.result()
            return {"answer": answer, "paths": find_paths(answer)}
        except Exception as e:
            logger.error(S.CHAT_FAILED.format(error=str(e)))
            raise
        finally:
            del self._requests[task_id]

    def answer_question(self, task_id: str, question_id: str, approved: bool) -> None:
        """Answer the yes/no question a tool is waiting on.

        Args:
            task_id: The request that asked.
            question_id: ID of the question the user saw.
            approved: True for yes.

        Raises:
            ValueError: If that question is no longer open.
        """
        request = self._requests.get(task_id)
        if not request or not request[0].answer(question_id, approved):
            raise ValueError(S.QUESTION_CLOSED)

    def stop_message(self, task_id: str) -> None:
        """Stop a request. A step that is running may still finish, but no other starts.

        Args:
            task_id: The request to stop. Nothing happens if it has ended.
        """
        if request := self._requests.get(task_id):
            request[1].stop()

    def open_item(self, path: str) -> None:
        """Open a file or folder that an answer names.

        Args:
            path: One of the ``paths`` of an answer.

        Raises:
            ValueError: If it is gone, or a program.
            OSError: If no app can open it.
        """
        if not os.path.exists(path):
            raise ValueError(S.ITEM_NOT_FOUND.format(path=path))
        if is_program(path):
            raise ValueError(S.ITEM_IS_PROGRAM.format(path=path))
        open_path(path)

    # --- Saved chats ---

    def list_chats(self) -> List[Dict[str, Any]]:
        """List all saved chats, newest first."""
        return chat_storage.list_chats()

    def list_unread_chats(self) -> List[Dict[str, Any]]:
        """List the reminders and scheduled results that the user has not opened yet."""
        return chat_storage.list_unread_chats()

    def save_chat(self, chat: Dict[str, Any]) -> bool:
        """Save or update a chat. Returns False if that failed."""
        return chat_storage.save_chat(chat)

    def delete_chat(self, chat_id: str) -> bool:
        """Delete a chat. Returns False if there is none with this ID."""
        return chat_storage.delete_chat(chat_id)

    # --- Settings ---

    def get_settings(self) -> Dict[str, Any]:
        """Get what the Settings screen shows."""
        return settings.get_settings()

    def save_settings(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Save the changed settings, and return all of them."""
        settings.save_settings(changes)
        return settings.get_settings()

    def change_schedules(self, changes: Dict[str, str]) -> None:
        """Switch scheduled skills "on" or "off", or make them "deleted", by schedule ID."""
        schedules.change_schedules(changes)

    def sign_in(self, key: str) -> None:
        """Open the browser to sign in to an account, and wait until that is done."""
        _run(settings.sign_in_account(key), self._loop)

    def sign_out(self, key: str) -> None:
        """Sign out of an account."""
        _run(settings.sign_out_account(key), self._loop)

    def open_config_file(self) -> None:
        """Open config.json for the settings that are not on the screen."""
        settings.open_config_file()


@contextmanager
def open_api(send: Send) -> Iterator[GenieApi]:
    """Run reminders and scheduled work in the background, for as long as the app is open.

    Args:
        send: Shows an event on the page, see ``GenieApi``.

    Yields:
        The API for the page.
    """
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True, name="deskgenie-background").start()
    set_global_logger(LogStreamer(lambda entry: None))  # scheduled work has no place to show its log
    get_server_tools()  # starts loading the tools of MCP servers, so that the first message does not wait
    _run(_start_background_work(), loop)
    api = GenieApi(send, loop)
    try:
        yield api
    finally:
        # Waiting tools and sign-ins would keep the app running
        for _, switch in list(api._requests.values()):
            switch.stop()
        _run(_stop_background_work(), loop)
        loop.call_soon_threadsafe(loop.stop)


def _start(work: Callable[[], Any]) -> Future:
    """Run a function in a thread of its own, which does not keep the app running."""
    result: Future = Future()

    def run() -> None:
        try:
            result.set_result(work())
        except Exception as e:
            result.set_exception(e)

    threading.Thread(target=run, daemon=True, name="deskgenie-request").start()
    return result


def _run(work: Coroutine, loop: asyncio.AbstractEventLoop) -> Any:
    """Run a coroutine in the background loop and wait for its result."""
    return asyncio.run_coroutine_threadsafe(work, loop).result()


async def _start_background_work() -> None:
    """Start the scheduler, the reminders and the scheduled skills."""
    scheduler = get_scheduler()
    load_jobs(scheduler)
    scheduler.start()
    for watch in (watch_reminders, schedules.watch_schedules):
        task = asyncio.create_task(watch())
        _watchers.add(task)  # asyncio itself does not keep it from being garbage collected
        task.add_done_callback(_watchers.discard)


async def _stop_background_work() -> None:
    """Stop everything that still runs in the background loop."""
    get_scheduler().shutdown(wait=False)
    tasks = asyncio.all_tasks() - {asyncio.current_task()}
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def _extract_chat_history(chat_id: Optional[str]) -> list:
    """Load the last N completed or stopped Q&A pairs from a saved chat for context injection.

    Only includes pairs where the assistant responded successfully (non-empty content,
    no loading/interrupted status) or the user stopped it. The current in-progress message is never included
    because it has no assistant response yet.

    Args:
        chat_id: The chat group ID to load history from.
        max_pairs: Maximum number of prior Q&A pairs to return.

    Returns:
        List of dicts with 'user' and 'assistant' keys, oldest first.
    """
    if not chat_id:
        return []
    chat = chat_storage.get_chat(chat_id)
    if not chat:
        return []

    max_messages = get_memory_config().get("currentChatMaxMessages", 6)
    max_pairs = max_messages // 2

    messages = chat.get("messages", [])
    pairs = []
    i = 0
    while i < len(messages) - 1:
        user_msg = messages[i]
        asst_msg = messages[i + 1]
        answer = _describe_stopped(asst_msg) if asst_msg.get("status") == "stopped" else asst_msg.get("content", "")
        if (user_msg.get("role") == "user"
                and asst_msg.get("role") == "assistant"
                and asst_msg.get("status") not in ("loading", "interrupted")
                and answer.strip()):
            pairs.append({"user": user_msg["content"], "assistant": answer})
            i += 2
        else:
            i += 1

    return pairs[-max_pairs:]


def _describe_stopped(answer: Dict[str, Any]) -> str:
    """Say in the history that a request was stopped, so that a message such as "no, the other folder" makes sense."""
    steps = [f"{step['name']} {step['about']}".strip() for step in answer.get("steps", [])]
    return S.STOPPED_NOTE.format(steps="; ".join(steps) or S.STOPPED_NO_STEPS)


def _handle_memory_command(command: str) -> str:
    """Execute a /clear-* memory management command without invoking the agent."""
    memory = MemoryManager()
    cmd = command.strip().lower()
    if cmd == "/clear-episodic":
        return memory.clear_episodic()
    if cmd == "/clear-semantic":
        return memory.clear_semantic()
    if cmd == "/clear-memory":
        return memory.clear_all()
    return S.UNKNOWN_COMMAND.format(command=command)


def _run_agent(task_id: str, message: str, chat_id: Optional[str], logger: Logger) -> str:
    """Answer a message with the agent, and remember both."""
    start_time = time.time()
    chat_history = _extract_chat_history(chat_id)

    # Load chat metadata once for indexing
    chat = (chat_storage.get_chat(chat_id) if chat_id else None) or {}
    memory = MemoryManager()

    with track_session("Chat_Request", {
        "task_id": task_id,
        "message_length": len(message),
        "mode": "chat"
    }, message) as span:
        episodic_context, semantic_context = memory.build_context(message, chat_id)
        result = DeskGenieAgent(logger=logger)(
            message, chat_history=chat_history, episodic_context=episodic_context, semantic_context=semantic_context)
        check_stopped()  # what is unfinished should not be remembered
        if span:
            span.update(output=result)

        if chat_id:
            memory.post_run_index(
                chat_id=chat_id,
                chat_name=chat.get("name", "Chat"),
                msg_index=len(chat.get("messages", [])),
                question=message,
                answer=result,
            )

    minutes, seconds = divmod(int(time.time() - start_time), 60)
    logger.success(S.CHAT_COMPLETED_WITH_TIME.format(minutes=minutes, seconds=seconds))
    return result
