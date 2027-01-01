"""MCP (Model Context Protocol) tool loader.

Loads LangChain-compatible tools from all configured MCP servers defined in
the ``mcpServers`` section of config.json.
Adding a new MCP server requires only a single config.json entry — tools are
auto-discovered at startup, and kept because every message needs them.

Servers mark their tools that can delete or overwrite something as "destructive".
DeskGenie asks the user before it runs one.
"""

import asyncio
import contextlib
import copy
import json
import logging
import os
import re
import threading
import time
import traceback
from typing import Any, AsyncGenerator, Dict, List

import httpx2
from langchain_core.tools import StructuredTool
from mcp import Client, StdioServerParameters
from mcp.client.oauth import OAuthError, OAuthUnavailableError
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from mcp_types import (
    CallToolResult, ElicitRequestFormParams, ElicitResult, Implementation, TextResourceContents, Tool,
)

from app import config
from resources.error_strings import ToolErrors as TE
from resources.ui_strings import AgentStrings as S
from utils.confirmation import ask_user
from utils.data_dir import APP_NAME
from utils.langfuse_tracking import track_tool_call
from utils.log_streamer import get_global_logger
from utils.stopping import check_stopped
from utils.mcp_oauth import get_auth
from utils.user_config import get_mcp_server_name, get_mcp_servers

logger = logging.getLogger(__name__)

# These log the full address of a server, which can be as secret as a password
for _name in ("httpx2", "mcp.client.streamable_http", "mcp.client.sse"):
    logging.getLogger(_name).setLevel(logging.WARNING)

_CLIENT_INFO = Implementation(name=APP_NAME, version="1.0")
_MAX_TOOL_NAME_CHARS = 64  # Longest name that LLM providers accept
_APPROVE_ONCE = "ALLOW_ONCE"  # The choice that Google's servers offer on every approval


@contextlib.asynccontextmanager
async def _open_transport(server_key: str, cfg: Dict[str, Any]) -> AsyncGenerator[Any, None]:
    """Connect to a server the way its config.json entry says."""
    if "command" in cfg:
        # The library passes on only a few environment variables, so add them all (e.g. HOMEASSISTANT_URL).
        # The entry's own ``env`` block comes last, so secrets saved in config.json win.
        server = StdioServerParameters(
            command=cfg["command"], args=cfg.get("args", []), env={**os.environ, **cfg.get("env", {})})
        # Hide startup banners. This must be a real file on Windows, because the new process needs its fileno().
        with open(os.devnull, "w") as devnull:
            async with stdio_client(server, errlog=devnull) as streams:
                yield streams
        return

    url, headers = cfg["url"], cfg.get("headers")
    auth = get_auth(get_mcp_server_name(server_key), url, cfg["oauth"]) if "oauth" in cfg else None
    if cfg.get("transport") == "sse":
        async with sse_client(url, headers=headers, auth=auth) as streams:
            yield streams
        return
    timeout = httpx2.Timeout(config.MCP_CONNECT_TIMEOUT, read=config.MCP_READ_TIMEOUT)
    async with httpx2.AsyncClient(headers=headers, auth=auth, timeout=timeout, follow_redirects=True) as http_client:
        async with streamable_http_client(url, http_client=http_client) as streams:
            yield streams


def _get_tool_name(server_key: str, tool_name: str) -> str:
    """Add the server's name, since servers share names like 'search_files' with each other and with our tools."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", f"{server_key}_{tool_name}")[:_MAX_TOOL_NAME_CHARS]


def _get_approval(schema: Dict[str, Any]) -> Dict[str, Any] | None:
    """Fill in a server's approval form with a yes. None if the form asks for more than a yes or no."""
    fields = schema.get("properties", {})
    if not fields:
        return {}
    if len(fields) > 1:
        return None
    name, field = next(iter(fields.items()))
    if field.get("type") == "boolean":
        return {name: True}
    return {name: _APPROVE_ONCE} if _APPROVE_ONCE in field.get("enum", []) else None


def _is_risky(cfg: Dict[str, Any], tool: Tool, arguments: Dict[str, Any]) -> bool:
    """True if the server calls the tool destructive and ``runWithoutAsking`` in config.json does not cover the call."""
    if not (tool.annotations and tool.annotations.destructive_hint):
        return False
    rule = cfg.get("runWithoutAsking", {}).get(tool.name, False)
    if isinstance(rule, dict):
        return not all(arguments.get(name) in (allowed if isinstance(allowed, list) else [allowed])
                       for name, allowed in rule.items())
    return rule is not True


async def _refuse_risky(server_key: str, cfg: Dict[str, Any], tool: Tool, arguments: Dict[str, Any]) -> str:
    """Ask the user before a risky action. Returns why it may not run, or nothing if it may."""
    if not _is_risky(cfg, tool, arguments):
        return ""
    lines = [f"{name}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}"
             for name, value in arguments.items() if value is not None]
    approved = await asyncio.to_thread(ask_user, S.MCP_RISKY_QUESTION.format(
        server=get_mcp_server_name(server_key), tool=tool.name, arguments="\n".join(lines)))
    if approved:
        return ""
    return TE.MCP_NOBODY_TO_ASK if approved is None else TE.MCP_DECLINED


async def _call_tool(server_key: str, cfg: Dict[str, Any], tool_name: str, arguments: Dict[str, Any]) -> str:
    """Call a tool on a server. If the server wants approval first, ask the user."""
    refusal = ""

    async def answer_form(context: Any, params: Any) -> ElicitResult:
        nonlocal refusal
        approval = _get_approval(params.requested_schema) if isinstance(params, ElicitRequestFormParams) else None
        if approval is None:
            refusal = TE.MCP_FORM_UNSUPPORTED
            return ElicitResult(action="cancel")
        titles = [field.get("title", "") for field in params.requested_schema.get("properties", {}).values()]
        question = "\n\n".join([
            S.MCP_APPROVAL_QUESTION.format(server=get_mcp_server_name(server_key), tool=tool_name),
            params.message.replace("**", ""),  # the question is shown as plain text
            *filter(None, titles),
        ])
        approved = await asyncio.to_thread(ask_user, question)
        if approved:
            return ElicitResult(action="accept", content=approval)
        refusal = TE.MCP_NOBODY_TO_ASK if approved is None else TE.MCP_DECLINED
        return ElicitResult(action="cancel" if approved is None else "decline")

    # Checking results against the tool's output schema would list all the tools again on every call
    async with Client(_open_transport(server_key, cfg), client_info=_CLIENT_INFO, elicitation_callback=answer_form,
                      validate_tool_results=False) as client:
        result = await client.call_tool(tool_name, arguments)
    return refusal or _get_result_text(result)


def _get_result_text(result: CallToolResult) -> str:
    """Convert a tool's result to text for the model."""
    parts = []
    for block in result.content:
        if block.type == "text":
            parts.append(block.text)
        elif block.type == "resource" and isinstance(block.resource, TextResourceContents):
            parts.append(block.resource.text)
        elif block.type == "resource_link":
            parts.append(str(block.uri))
        else:
            parts.append(TE.MCP_CONTENT_NOT_SHOWN.format(type=block.type))
    text = "\n".join(parts)
    if not text and result.structured_content is not None:
        text = json.dumps(result.structured_content, ensure_ascii=False)
    if len(text) > config.MAX_TOOL_TEXT_CHARS:
        text = text[:config.MAX_TOOL_TEXT_CHARS] + TE.MCP_RESULT_CUT.format(
            limit=config.MAX_TOOL_TEXT_CHARS, total=len(text))
    return TE.MCP_TOOL_FAILED.format(error=text) if result.is_error else text


def _build_tool(server_key: str, cfg: Dict[str, Any], tool: Tool) -> StructuredTool:
    """Wrap an MCP tool as a LangChain tool that also shows its use in the log."""
    display = S.MCP_TOOL_CALLED.format(server=get_mcp_server_name(server_key))
    name = _get_tool_name(server_key, tool.name)

    async def arun(**kwargs: Any) -> str:
        try:
            return (await _refuse_risky(server_key, cfg, tool, kwargs)
                    or await _call_tool(server_key, cfg, tool.name, kwargs))
        except OAuthError as e:
            error = TE.MCP_TOOL_FAILED.format(error=e)
            get_global_logger().warning(error)
            return error

    @track_tool_call(name)
    def run(**kwargs: Any) -> str:
        check_stopped()
        get_global_logger().tool_call(display, tool.name, tool.name)
        return asyncio.run(arun(**kwargs))

    return StructuredTool(
        name=name, description=tool.description or "", args_schema=tool.input_schema, func=run, coroutine=arun)


async def _list_tools(server_key: str, cfg: Dict[str, Any]) -> List[Tool]:
    """Ask a server for all its tools."""
    tools: List[Tool] = []
    async with Client(_open_transport(server_key, cfg), client_info=_CLIENT_INFO) as client:
        page = await client.list_tools()
        tools.extend(page.tools)
        while page.next_cursor:
            page = await client.list_tools(cursor=page.next_cursor)
            tools.extend(page.tools)
    return tools


async def _load_server_tools(server_key: str, cfg: Dict[str, Any]) -> List[StructuredTool] | None:
    """Get one server's tools, or only those in its ``tools`` list if it has one. None if the server fails."""
    try:
        try:
            tools = await _list_tools(server_key, cfg)
        except OAuthUnavailableError:  # temporary, such as reading the sign-in too slowly while the app starts
            tools = await _list_tools(server_key, cfg)
    except Exception as e:
        logger.warning(S.MCP_TOOLS_FAILED.format(error=f"{server_key}: {e}"))
        logger.warning(traceback.format_exc())
        return None
    whitelist = cfg.get("tools")
    return [_build_tool(server_key, cfg, t) for t in tools if whitelist is None or t.name in whitelist]


class _ServerTools:
    """One server's tools. Loads them in the background, and again when they are old or the server failed."""

    def __init__(self, server_key: str, cfg: Dict[str, Any]) -> None:
        self.cfg = copy.deepcopy(cfg)
        self._server_key = server_key
        self._tools: List[StructuredTool] = []
        self._loaded_at = float("-inf")
        self._tried = threading.Event()
        self._loading = threading.Lock()
        self._load_if_old()

    def _load_if_old(self) -> None:
        """Start loading if needed, unless that is already going on."""
        if time.monotonic() - self._loaded_at > config.MCP_TOOLS_MAX_AGE and self._loading.acquire(blocking=False):
            threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        """Load the tools. A server that fails keeps the tools it had."""
        try:
            tools = asyncio.run(_load_server_tools(self._server_key, self.cfg))
            if tools is not None:
                self._tools, self._loaded_at = tools, time.monotonic()
        finally:
            self._loading.release()
            self._tried.set()

    def get(self) -> List[StructuredTool]:
        """Return the tools. Waits only for the first try."""
        self._load_if_old()
        self._tried.wait()
        return self._tools


_servers: Dict[str, _ServerTools] = {}
_servers_lock = threading.Lock()


def get_server_tools() -> List[_ServerTools]:
    """Return every configured MCP server, and start loading the tools of new and changed ones.

    Returns:
        One entry per server. Its ``get`` returns the tools.
    """
    configured = {key: cfg for key, cfg in get_mcp_servers().items() if isinstance(cfg, dict)}  # skip "$comment"
    with _servers_lock:
        for key, cfg in configured.items():
            if key not in _servers or _servers[key].cfg != cfg:
                _servers[key] = _ServerTools(key, cfg)
        return [_servers[key] for key in configured]


def get_mcp_tools_list() -> List[StructuredTool]:
    """Return LangChain-compatible tools from all configured MCP servers.

    Returns:
        List of LangChain tools auto-discovered from MCP servers.
        Returns empty list if no servers configured or if loading fails.
    """
    servers = get_server_tools()
    if not servers:
        logger.debug(S.MCP_TOOLS_NONE_CONFIGURED)
        return []
    all_tools = [tool for server in servers for tool in server.get()]
    logger.info(S.MCP_TOOLS_LOADED.format(count=len(all_tools), servers=len(servers)))
    return all_tools
