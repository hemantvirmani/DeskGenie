"""FastAPI backend for Desktop AI Agent."""

import sys
from pathlib import Path

# Add project root to path for direct script execution
_project_root = Path(__file__).parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import asyncio
import json
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from typing import Literal, Optional
import uuid
import os

from agents.agents import DeskGenieAgent
from tools.mcp_tools import get_server_tools
from utils.langfuse_tracking import track_session
from utils.log_streamer import LogStreamer, create_logger, set_global_logger, get_global_logger
from utils.confirmation import ChatAsker, set_asker
from utils.chat_storage import list_chats, list_unread_chats, get_chat, save_chat, delete_chat
from utils.settings import (
    SettingsError, get_settings, open_config_file, save_settings, sign_in_account, sign_out_account,
)
from utils.user_config import get_memory_config
from utils.memory import MemoryManager
from utils.reminders import watch_reminders
from utils.schedules import change_schedules, watch_schedules
from utils.scheduler import get_scheduler, load_jobs
from resources.ui_strings import APIStrings as S
from resources.log_strings import APIMessages as API

# Track background tasks for cleanup
_background_tasks = set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle startup and shutdown events."""
    print(API.SERVER_STARTING)
    scheduler = get_scheduler()
    load_jobs(scheduler)
    scheduler.start()
    get_server_tools()  # starts loading the tools of MCP servers, so that the first message does not wait
    # Set global logger to LogStreamer for UI mode (no console output)
    set_global_logger(LogStreamer(task_id="global", console_output=False))
    _background_tasks.update({asyncio.create_task(watch_reminders()), asyncio.create_task(watch_schedules())})
    yield
    # Cleanup on shutdown
    print(API.SERVER_SHUTTING_DOWN)
    scheduler.shutdown(wait=False)
    decline_open_questions()
    for task in _background_tasks:
        task.cancel()
    if _background_tasks:
        await asyncio.gather(*_background_tasks, return_exceptions=True)
    _background_tasks.clear()
    print(API.SHUTDOWN_COMPLETE)


# Initialize FastAPI app
app = FastAPI(
    title=S.API_TITLE,
    description="Desktop AI Agent API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:8000"],  # Vite dev server + production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store for active tasks (in production, use Redis or similar)
tasks_store = {}


def decline_open_questions() -> None:
    """Answer no to every question still on screen, so that waiting tools do not keep the app running."""
    for task in list(tasks_store.values()):
        task["asker"].close()


# --- Pydantic Models ---

class ChatRequest(BaseModel):
    message: str
    file_name: Optional[str] = None
    chat_id: Optional[str] = None

class ChatResponse(BaseModel):
    task_id: str
    status: str

class TaskStatus(BaseModel):
    task_id: str
    status: str  # "pending", "running", "completed", "error"
    result: Optional[str] = None
    error: Optional[str] = None
    confirmation: Optional[dict] = None  # {"id", "question"} while a tool waits for a yes or no


class ConfirmationAnswer(BaseModel):
    id: str
    approved: bool


class ChatGroupMessage(BaseModel):
    role: str
    content: str
    status: Optional[str] = None

class ChatGroupLog(BaseModel):
    timestamp: str
    message: str
    type: str

class ChatGroup(BaseModel):
    id: str
    name: str
    messages: list[ChatGroupMessage]
    logs: list[ChatGroupLog]
    createdAt: int
    updatedAt: int
    unread: bool = False


class FolderName(BaseModel):
    name: str
    path: str


class GoogleClient(BaseModel):
    clientId: str
    clientSecret: str


class SettingsChanges(BaseModel):
    openrouterKey: Optional[str] = None
    roles: Optional[dict[str, str]] = None
    folders: Optional[list[FolderName]] = None
    defaultOutputDir: Optional[str] = None
    memoryEnabled: Optional[bool] = None
    googleClient: Optional[GoogleClient] = None

# --- API Endpoints ---

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": S.SERVICE_NAME}

def _extract_chat_history(chat_id: Optional[str]) -> list:
    """Load the last N completed Q&A pairs from a saved chat for context injection.

    Only includes pairs where the assistant responded successfully (non-empty content,
    no loading/interrupted status). The current in-progress message is never included
    because it has no assistant response yet.

    Args:
        chat_id: The chat group ID to load history from.
        max_pairs: Maximum number of prior Q&A pairs to return.

    Returns:
        List of dicts with 'user' and 'assistant' keys, oldest first.
    """
    if not chat_id:
        return []
    chat = get_chat(chat_id)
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
        if (user_msg.get("role") == "user"
                and asst_msg.get("role") == "assistant"
                and asst_msg.get("status") not in ("loading", "interrupted")
                and asst_msg.get("content", "").strip()):
            pairs.append({"user": user_msg["content"], "assistant": asst_msg["content"]})
            i += 2
        else:
            i += 1

    return pairs[-max_pairs:]


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Send a message to the agent and get a task ID for tracking."""
    task_id = str(uuid.uuid4())

    # Store task as pending
    tasks_store[task_id] = {
        "status": "pending",
        "result": None,
        "error": None,
        "asker": ChatAsker()
    }

    # Run agent in background (track for cleanup)
    task = asyncio.create_task(run_agent_task(
        task_id=task_id,
        message=request.message,
        file_name=request.file_name,
        chat_id=request.chat_id,
    ))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return ChatResponse(task_id=task_id, status="pending")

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


async def run_agent_task(task_id: str, message: str, file_name: Optional[str] = None,
                         chat_id: Optional[str] = None):
    """Run agent task in background."""
    logger = create_logger(task_id, streaming=True)

    # Set this task's logger as global so tools can access it
    previous_logger = get_global_logger()
    set_global_logger(logger)

    try:
        tasks_store[task_id]["status"] = "running"

        # Handle memory slash commands before invoking the agent
        if message.strip().lower().startswith("/clear-"):
            result = _handle_memory_command(message)
            tasks_store[task_id]["status"] = "completed"
            tasks_store[task_id]["result"] = result
            return

        start_time = time.time()

        chat_history = _extract_chat_history(chat_id)

        # Load chat metadata once for Phase 2 indexing
        chat_data = get_chat(chat_id) if chat_id else None
        chat_name = chat_data.get("name", "Chat") if chat_data else "Chat"
        current_msg_count = len(chat_data.get("messages", [])) if chat_data else 0

        # Run agent in thread pool to avoid blocking with Langfuse tracking
        loop = asyncio.get_event_loop()
        memory = MemoryManager()

        def execute_with_tracking():
            set_asker(tasks_store[task_id]["asker"])
            with track_session("Chat_Request", {
                "task_id": task_id,
                "has_file": file_name is not None,
                "message_length": len(message),
                "mode": "chat"
            }, message) as span:
                # Phase 2+3: retrieve episodic and semantic context
                episodic_context, semantic_context = memory.build_context(message, chat_id)

                agent = DeskGenieAgent(logger=logger)
                result = agent(message, file_name, chat_history=chat_history, episodic_context=episodic_context, semantic_context=semantic_context)
                if span:
                    span.update(output=result)

                # Phase 2: index this episode after a successful run
                if chat_id:
                    memory.post_run_index(
                        chat_id=chat_id,
                        chat_name=chat_name,
                        msg_index=current_msg_count,
                        question=message,
                        answer=result,
                        has_file=file_name is not None,
                    )

                return result

        result = await loop.run_in_executor(None, execute_with_tracking)

        # Calculate runtime
        elapsed_time = time.time() - start_time
        minutes = int(elapsed_time // 60)
        seconds = int(elapsed_time % 60)

        tasks_store[task_id]["status"] = "completed"
        tasks_store[task_id]["result"] = result
        logger.success(S.CHAT_COMPLETED_WITH_TIME.format(minutes=minutes, seconds=seconds))

    except Exception as e:
        tasks_store[task_id]["status"] = "error"
        tasks_store[task_id]["error"] = str(e)
        logger.error(S.CHAT_FAILED.format(error=str(e)))
    finally:
        # Restore previous global logger
        set_global_logger(previous_logger)
        logger.close()

@app.get("/api/task/{task_id}", response_model=TaskStatus)
async def get_task_status(task_id: str):
    """Get status of a running task."""
    if task_id not in tasks_store:
        raise HTTPException(status_code=404, detail="Task not found")

    task = tasks_store[task_id]
    return TaskStatus(
        task_id=task_id,
        status=task["status"],
        result=task["result"],
        error=task["error"],
        confirmation=task["asker"].pending
    )


@app.post("/api/task/{task_id}/confirm")
async def answer_confirmation(task_id: str, answer: ConfirmationAnswer):
    """Answer the yes/no question a tool is waiting on."""
    if task_id not in tasks_store:
        raise HTTPException(status_code=404, detail=S.TASK_NOT_FOUND)
    if not tasks_store[task_id]["asker"].answer(answer.id, answer.approved):
        raise HTTPException(status_code=409, detail=S.QUESTION_CLOSED)
    return {"success": True}

# --- SSE Endpoints for Log Streaming ---

@app.get("/api/task/{task_id}/logs/stream")
async def stream_task_logs(task_id: str):
    """Stream logs for a task via SSE."""

    async def event_generator():
        logger = LogStreamer.get(task_id)

        # Wait for logger to be created (task may not have started yet)
        wait_count = 0
        while not logger and wait_count < 50:  # Wait up to 5 seconds
            await asyncio.sleep(0.1)
            logger = LogStreamer.get(task_id)
            wait_count += 1

        if not logger:
            yield f"data: {json.dumps({'error': 'Task not found'})}\n\n"
            return

        # Subscribe to new logs
        queue = await logger.subscribe()

        try:
            # First, send any existing logs
            for log in logger.get_logs():
                yield f"data: {json.dumps(log)}\n\n"

            # Then stream new logs
            while True:
                try:
                    entry = await asyncio.wait_for(queue.get(), timeout=30.0)
                    if entry is None:  # Stream closed
                        break
                    yield f"data: {json.dumps(entry.to_dict())}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive
                    yield f": keepalive\n\n"
        finally:
            logger.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

# --- Chat Persistence Endpoints ---

@app.get("/api/chats")
async def get_all_chats():
    """Get all saved chat groups."""
    chats = list_chats()
    return {"chats": chats}

@app.get("/api/chats/unread")
async def get_unread_chats():
    """Get the scheduled task results that the user has not opened yet."""
    return {"chats": list_unread_chats()}

@app.post("/api/chats")
async def save_chat_group(chat: ChatGroup):
    """Save or update a chat group."""
    success = save_chat(chat.model_dump())
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save chat")
    return {"status": "saved", "id": chat.id}

@app.delete("/api/chats/{chat_id}")
async def delete_chat_group(chat_id: str):
    """Delete a chat group."""
    success = delete_chat(chat_id)
    if not success:
        raise HTTPException(status_code=404, detail="Chat not found")
    return {"status": "deleted", "id": chat_id}

# --- Settings Endpoints ---

@app.get("/api/settings")
def read_settings():
    """Get what the Settings screen shows."""
    try:
        return get_settings()
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/settings")
def change_settings(changes: SettingsChanges):
    """Save the changed settings, and return all of them."""
    try:
        save_settings(changes.model_dump(exclude_none=True))
        return get_settings()
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/settings/accounts/{key}/sign-in")
async def sign_in(key: str):
    """Open the browser to sign in to an account, and answer when that is done."""
    try:
        await sign_in_account(key)
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True}

@app.post("/api/settings/accounts/{key}/sign-out")
async def sign_out(key: str):
    """Sign out of an account."""
    try:
        await sign_out_account(key)
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True}

@app.post("/api/settings/schedules")
def change_skill_schedules(changes: dict[str, Literal["on", "off", "deleted"]]):
    """Switch scheduled skills on or off, or delete their schedules."""
    change_schedules(changes)
    return {}


@app.post("/api/settings/open-file")
def open_settings_file():
    """Open config.json for the settings that are not on the screen."""
    try:
        open_config_file()
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True}


# --- Static Files (Production) ---

# Check if frontend build exists
frontend_dist = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
if os.path.exists(frontend_dist):
    # Serve static files from React build
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dist, "assets")), name="assets")

    @app.get("/")
    async def serve_frontend():
        """Serve React frontend."""
        return FileResponse(os.path.join(frontend_dist, "index.html"))

    @app.get("/{path:path}")
    async def serve_frontend_routes(path: str):
        """Serve React frontend for all routes (SPA support)."""
        # Check if it's an API route
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")

        # Serve index.html for all other routes
        index_path = os.path.join(frontend_dist, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        raise HTTPException(status_code=404, detail="Frontend not found")
