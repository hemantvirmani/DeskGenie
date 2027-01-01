"""Unit tests for tools/mcp_tools.py and utils/mcp_oauth.py.

A small local web server stands in for Google's MCP servers and Google's sign-in page.
"""

import asyncio
import json
import logging
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from unittest.mock import patch

import pytest
from mcp.client.oauth import FileOAuthStore

from resources.error_strings import ToolErrors as TE
from tools.custom_tools import _read_user_file
from tools.mcp_tools import get_mcp_tools_list
from utils import mcp_oauth
from utils.confirmation import set_asker
from utils.settings import SettingsError, _list_accounts, sign_in_account, sign_out_account

_ARGS = {"type": "object", "properties": {"to": {"type": "string"}}}


class _FakeGoogle(BaseHTTPRequestHandler):
    """Lists tools for everyone, needs a token to call them, and wants approval for send_message."""

    server: Any  # the fixture adds its own attributes to it

    def log_message(self, format, *args):
        pass

    def _reply(self, status, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(status)
        for name, value in [("Content-Type", "application/json"), ("Content-Length", str(len(data))), *headers]:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        site = self.server.site
        path, _, query = self.path.partition("?")
        if path.startswith("/.well-known/oauth-protected-resource"):
            return self._reply(200, {"resource": f"{site}/other", "authorization_servers": [f"{site}/"],
                                     "scopes_supported": ["mail.everything", "mail.read"]})
        if path == "/.well-known/oauth-authorization-server":
            return self._reply(200, {
                "issuer": site, "authorization_endpoint": f"{site}/authorize", "token_endpoint": f"{site}/token",
                "revocation_endpoint": f"{site}/revoke",
                "response_types_supported": ["code"],
                "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic"],
                "code_challenge_methods_supported": ["S256"],
                "authorization_response_iss_parameter_supported": True})
        if path == "/authorize":
            asked = dict(urllib.parse.parse_qsl(query))
            self.server.sign_ins.append(asked)
            answer = {"state": asked["state"], **self.server.sign_in_answer}
            if "error" not in answer:  # Google promises "iss" for every answer, but leaves it out here
                answer["iss"] = site
            return self._reply(302, {}, [("Location", f"{asked['redirect_uri']}?{urllib.parse.urlencode(answer)}")])
        return self._reply(404, {})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path == "/token":
            asked = dict(urllib.parse.parse_qsl(body))
            self.server.token_requests.append(asked)
            self.server.token = f"token{len(self.server.token_requests)}"
            token = {"access_token": self.server.token, "token_type": "Bearer", "expires_in": 3600}
            if asked["grant_type"] == "authorization_code":
                token["refresh_token"] = "renew-me"
            return self._reply(200, token)
        if self.path == "/revoke":
            self.server.token = None  # like Google, which ends the access of all its products at once
            return self._reply(200, {})
        message = json.loads(body)
        method, params = message["method"], message.get("params", {})
        if method == "server/discover":
            result = {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}, "ttlMs": 0,
                      "cacheScope": "public"}
        elif method == "tools/list":
            self.server.listed += 1
            result = {"tools": [{"name": n, "description": n, "inputSchema": _ARGS,
                                 **({"annotations": self.server.hints[n]} if n in self.server.hints else {})}
                                for n in self.server.tools],
                      "ttlMs": 0, "cacheScope": "public"}
        elif method == "tools/call":
            if self.server.token is None or self.headers.get("Authorization") != f"Bearer {self.server.token}":
                where = f'Bearer resource_metadata="{self.server.site}/.well-known/oauth-protected-resource/x"'
                return self._reply(401, {}, [("WWW-Authenticate", where)])
            result = self._call(params)
        else:
            return self._reply(202, {})
        return self._reply(200, {"jsonrpc": "2.0", "id": message["id"], "result": {"resultType": "complete", **result}})

    def _call(self, params):
        if params["name"] != "send_message":
            self.server.called.append(params["name"])
            return self.server.result
        answer = params.get("inputResponses", {}).get("approval_choice")
        if answer is None:
            return {"resultType": "input_required", "requestState": "state-1", "inputRequests": {"approval_choice": {
                "method": "elicitation/create",
                "params": {"mode": "form", "message": f"**Email** to {params['arguments']['to']}",
                           "requestedSchema": self.server.form}}}}
        assert params["requestState"] == "state-1"
        if answer["action"] == "accept" and answer["content"] == {"approval_choice": "ALLOW_ONCE"}:
            self.server.sent.append(params["arguments"]["to"])
            return {"content": [{"type": "text", "text": "Sent."}]}
        return {"content": [{"type": "text", "text": "Action canceled."}], "isError": True}


_APPROVAL_FORM = {"type": "object", "required": ["approval_choice"], "properties": {"approval_choice": {
    "type": "string", "title": "Allow DeskGenie to use send_message?",
    "enum": ["ALLOW_ONCE", "ALLOW_TOOL_ALWAYS", "DENY_ONCE"],
    "enumNames": ["Allow once", "Always allow this tool", "Don't allow"]}}}


@pytest.fixture
def google(tmp_path):
    """The fake server, set up in config.json as gmail."""
    server: Any = ThreadingHTTPServer(("127.0.0.1", 0), _FakeGoogle)
    server.site = f"http://127.0.0.1:{server.server_address[1]}"
    server.tools = ["search_threads", "send_message"]
    server.result = {"content": [{"type": "text", "text": "2 threads"}]}
    server.form = _APPROVAL_FORM
    server.hints, server.listed, server.called = {}, 0, []
    server.sign_in_answer = {"code": "code-1"}
    server.token, server.token_requests, server.sign_ins, server.sent = None, [], [], []
    server.config = {
        "transport": "streamable_http", "url": f"{server.site}/mcp/v1",
        "oauth": {"issuer": server.site, "clientId": "my-client", "clientSecret": "my-secret", "scopes": ["mail.read"]}}
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def open_browser(url):
        with urllib.request.urlopen(url) as page:
            page.read()

    with patch("tools.mcp_tools.get_mcp_servers", lambda: {"$comment": ["help"], "gmail": server.config}), \
         patch("tools.mcp_tools._servers", {}), \
         patch("utils.data_dir.get_data_dir", return_value=tmp_path), \
         patch("webbrowser.open", open_browser), \
         patch("utils.mcp_oauth._REDIRECT_URI", "http://127.0.0.1:0/{issuer_hash}/callback"):
        yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def questions():
    """Answer yes to every question, and keep the questions."""
    asked = []
    set_asker(lambda question: asked.append(question) or True)
    yield asked
    set_asker(None)


def _call(name, **arguments):
    """Load the tools as the agent does for every message, then call one."""
    return next(t for t in get_mcp_tools_list() if t.name == name).invoke(arguments)


class TestLoading:
    def test_names_start_with_the_server(self, google):
        assert [t.name for t in get_mcp_tools_list()] == ["gmail_search_threads", "gmail_send_message"]

    def test_only_listed_tools(self, google):
        google.config["tools"] = ["search_threads"]
        assert [t.name for t in get_mcp_tools_list()] == ["gmail_search_threads"]

    def test_listing_needs_no_sign_in(self, google, questions):
        get_mcp_tools_list()
        assert questions == []

    def test_a_broken_server_does_not_hide_the_others(self, google):
        servers = {"broken": {"url": "http://127.0.0.1:9/mcp"}, "missing": {"command": "no-such-program"},
                   "gmail": google.config}
        with patch("tools.mcp_tools.get_mcp_servers", return_value=servers):
            assert len(get_mcp_tools_list()) == 2


@pytest.mark.parametrize("failures, tools", [(1, 2), (100, 0)])
def test_sign_in_that_cannot_be_read_is_tried_again_once(google, failures, tools):
    read, errors = FileOAuthStore.get, [TimeoutError()] * failures

    async def get(*args):
        if errors:
            raise errors.pop()
        return await read(*args)

    with patch.object(FileOAuthStore, "get", get):
        assert len(get_mcp_tools_list()) == tools
    assert len(errors) == max(failures - 2, 0)


def _wait_until(condition):
    """Wait for something that happens in the background."""
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.02)


class TestSecretAddress:
    @pytest.mark.parametrize("server_works", [True, False])
    def test_address_is_not_logged(self, google, questions, caplog, server_works):
        google.config["url"] = f"{google.site}/private_secret"
        if not server_works:
            google.tools = None  # makes the list of tools fail
        with caplog.at_level(logging.DEBUG):
            if server_works:
                assert _call("gmail_search_threads") == "2 threads"
            else:
                assert get_mcp_tools_list() == []
        assert caplog.records
        assert "private_secret" not in caplog.text


class TestKeepingTheTools:
    def test_asks_the_server_once(self, google):
        assert [len(get_mcp_tools_list()) for _ in range(3)] == [2, 2, 2]
        assert google.listed == 1

    def test_changed_settings_load_again(self, google):
        assert len(get_mcp_tools_list()) == 2
        google.config["tools"] = ["search_threads"]
        assert len(get_mcp_tools_list()) == 1

    def test_removed_server(self, google):
        assert len(get_mcp_tools_list()) == 2
        with patch("tools.mcp_tools.get_mcp_servers", return_value={}):
            assert get_mcp_tools_list() == []

    def test_an_old_list_is_used_while_a_new_one_loads(self, google):
        assert len(get_mcp_tools_list()) == 2
        google.tools = ["search_threads"]
        with patch("tools.mcp_tools.config.MCP_TOOLS_MAX_AGE", -1):
            assert len(get_mcp_tools_list()) == 2
            _wait_until(lambda: len(get_mcp_tools_list()) == 1)

    def test_a_server_that_goes_down_keeps_its_tools(self, google):
        assert len(get_mcp_tools_list()) == 2
        with patch("tools.mcp_tools.config.MCP_TOOLS_MAX_AGE", -1), \
             patch("tools.mcp_tools._open_transport", side_effect=OSError("down")) as connect:
            get_mcp_tools_list()
            _wait_until(lambda: connect.called)
            assert len(get_mcp_tools_list()) == 2

    def test_a_server_that_comes_back_is_found_without_waiting(self, google):
        with patch("tools.mcp_tools._open_transport", side_effect=OSError("down")):
            assert get_mcp_tools_list() == []
        _wait_until(lambda: len(get_mcp_tools_list()) == 2)


class TestRiskyActions:
    """search_threads stands in for any tool that its server calls destructive."""

    @pytest.fixture(autouse=True)
    def destructive(self, google, questions):
        _call("gmail_search_threads")  # sign in
        google.hints["search_threads"] = {"destructiveHint": True}
        google.config["$comment"] = "changed, so that the tools load again"
        google.called.clear()
        questions.clear()

    def test_yes_runs_it(self, google, questions):
        assert _call("gmail_search_threads", to="front door") == "2 threads"
        assert len(questions) == 1
        assert all(text in questions[0] for text in ("Gmail", "search_threads", "to: front door"))

    @pytest.mark.parametrize("answer, message", [(False, TE.MCP_DECLINED), (None, TE.MCP_NOBODY_TO_ASK)])
    def test_without_a_yes_it_does_not_run(self, google, answer, message):
        set_asker(None if answer is None else lambda _question: answer)
        assert _call("gmail_search_threads") == message
        assert google.called == []

    @pytest.mark.parametrize("hints", [{"destructiveHint": False}, {"readOnlyHint": True}, {}])
    def test_other_tools_do_not_ask(self, google, questions, hints):
        google.hints["search_threads"] = hints
        assert _call("gmail_search_threads") == "2 threads"
        assert questions == []

    @pytest.mark.parametrize("rule, arguments, asks", [
        (True, {}, False),
        (False, {}, True),
        ({"to": ["light", "switch"]}, {"to": "light"}, False),
        ({"to": ["light", "switch"]}, {"to": "lock"}, True),
        ({"to": ["light", "switch"]}, {}, True),
        ({"to": "light"}, {"to": "light"}, False),
        ({"to": "light"}, {"to": "l"}, True),
        ({"to": ["light"], "raw": [None]}, {"to": "light"}, False),
        ({"to": ["light"], "raw": [None]}, {"to": "light", "raw": "unlock"}, True),
    ])
    def test_run_without_asking(self, google, questions, rule, arguments, asks):
        google.config["runWithoutAsking"] = {"search_threads": rule}
        assert _call("gmail_search_threads", **arguments) == "2 threads"
        assert len(questions) == asks


class TestSignIn:
    def test_signs_in_once(self, google, questions):
        assert _call("gmail_search_threads") == "2 threads"
        assert _call("gmail_search_threads") == "2 threads"
        assert len(questions) == len(google.sign_ins) == 1
        assert "Gmail" in questions[0]

    def test_asks_only_for_the_listed_permissions(self, google, questions):
        _call("gmail_search_threads")
        asked = google.sign_ins[0]
        assert asked["scope"] == "mail.read"
        assert asked["access_type"] == "offline"
        assert asked["code_challenge_method"] == "S256"
        assert google.token_requests[0]["client_secret"] == "my-secret"

    def test_renews_the_token_without_asking(self, google, questions):
        _call("gmail_search_threads")
        google.token = "expired on the server"
        assert _call("gmail_search_threads") == "2 threads"
        assert google.token_requests[1]["refresh_token"] == "renew-me"
        assert len(questions) == 1

    def test_no_browser_without_a_yes(self, google):
        set_asker(lambda _question: False)
        try:
            assert TE.MCP_SIGN_IN_DECLINED.format(server="Gmail") in _call("gmail_search_threads")
        finally:
            set_asker(None)
        assert google.sign_ins == []

    def test_scheduled_task_cannot_sign_in(self, google):
        assert TE.MCP_SIGN_IN_NOBODY_TO_ASK.format(server="Gmail") in _call("gmail_search_threads")
        assert google.sign_ins == []

    def test_user_refuses_in_the_browser(self, google, questions):
        google.sign_in_answer = {"error": "access_denied"}
        with patch("tools.mcp_tools.get_global_logger") as logger:
            answer = _call("gmail_search_threads")
        assert answer == "Error: " + TE.MCP_SIGN_IN_NO_ACCESS.format(server="Gmail")
        logger.return_value.warning.assert_called_once_with(answer)

    def test_parallel_calls_sign_in_once(self, google, questions):
        tool = get_mcp_tools_list()[0]

        def call(_):
            set_asker(lambda question: questions.append(question) or True)
            return tool.invoke({})

        with ThreadPoolExecutor(3) as pool:
            assert list(pool.map(call, range(3))) == ["2 threads"] * 3
        assert len(questions) == 1

    def test_call_that_looks_just_after_another_signed_in(self, google, questions):
        tool = get_mcp_tools_list()[0]
        both_need_it, first_done, order = threading.Barrier(2), threading.Event(), []

        async def one_after_the_other(*args):
            order.append(threading.get_ident())
            is_first = order[0] == threading.get_ident()
            await asyncio.to_thread(both_need_it.wait, 10)
            if not is_first:
                await asyncio.to_thread(first_done.wait, 10)
            await sign_in(*args)
            first_done.set()

        def call(_):
            set_asker(lambda question: questions.append(question) or True)
            return tool.invoke({})

        sign_in = mcp_oauth._sign_in
        with patch("utils.mcp_oauth._sign_in", one_after_the_other), ThreadPoolExecutor(2) as pool:
            assert list(pool.map(call, range(2))) == ["2 threads"] * 2
        assert len(questions) == 1

    def test_saved_sign_in_is_private(self, google, questions, tmp_path):
        _call("gmail_search_threads")
        saved = tmp_path / "mcp" / "oauth.sqlite3"
        assert saved.exists()
        assert _read_user_file(str(saved), "text") == (False, TE.SIGN_INS_PRIVATE)


class TestAccounts:
    """Signing in and out on the Settings screen."""

    @pytest.fixture(autouse=True)
    def two_products(self, google):
        servers = {"gmail": google.config, "calendar": {**google.config, "url": f"{google.site}/calendar"}}
        with patch("utils.settings.get_mcp_servers", lambda: servers):
            yield

    @staticmethod
    def _signed_in():
        return [account["key"] for account in asyncio.run(_list_accounts()) if account["signedIn"]]

    def test_sign_in_then_use_a_tool(self, google, questions):
        assert self._signed_in() == []
        asyncio.run(sign_in_account("gmail"))
        assert self._signed_in() == ["gmail"]
        assert _call("gmail_search_threads") == "2 threads"
        assert questions == [] and len(google.sign_ins) == 1

    def test_only_the_last_sign_out_ends_the_access(self, google):
        asyncio.run(sign_in_account("gmail"))
        asyncio.run(sign_in_account("calendar"))
        asyncio.run(sign_out_account("gmail"))
        assert self._signed_in() == ["calendar"] and google.token
        asyncio.run(sign_out_account("calendar"))
        assert self._signed_in() == [] and google.token is None

    def test_user_refuses_in_the_browser(self, google):
        google.sign_in_answer = {"error": "access_denied"}
        with pytest.raises(SettingsError, match=TE.MCP_SIGN_IN_NO_ACCESS.format(server="Gmail")):
            asyncio.run(sign_in_account("gmail"))
        assert self._signed_in() == []

    def test_trying_again_after_closing_the_tab(self, google):
        async def close_the_tab_then_try_again():
            with patch("webbrowser.open") as opened:
                first = asyncio.create_task(sign_in_account("gmail"))
                while not opened.called:
                    await asyncio.sleep(0.01)
            await sign_in_account("gmail")
            with pytest.raises(SettingsError):
                await first

        asyncio.run(asyncio.wait_for(close_the_tab_then_try_again(), 20))
        assert self._signed_in() == ["gmail"]

    def test_does_not_disturb_a_sign_in_of_the_chat(self, google):
        with mcp_oauth._one_at_a_time, pytest.raises(SettingsError, match=TE.MCP_SIGN_IN_BUSY):
            asyncio.run(sign_in_account("gmail"))
        assert google.sign_ins == []


class TestApproval:
    def test_yes_sends(self, google, questions):
        assert _call("gmail_send_message", to="ann@example.com") == "Sent."
        assert google.sent == ["ann@example.com"]
        assert "Email to ann@example.com" in questions[-1]
        assert "Allow DeskGenie to use send_message?" in questions[-1]

    @pytest.mark.parametrize("answer, message", [(False, TE.MCP_DECLINED), (None, TE.MCP_NOBODY_TO_ASK)])
    def test_without_a_yes_nothing_is_sent(self, google, questions, answer, message):
        _call("gmail_search_threads")
        set_asker(None if answer is None else lambda _question: answer)
        assert _call("gmail_send_message", to="ann@example.com") == message
        assert google.sent == []

    @pytest.mark.parametrize("fields", [
        {"approval_choice": {"type": "string"}},
        {"approval_choice": {"type": "string", "enum": ["RED", "BLUE"]}},
        {"approval_choice": {"type": "boolean"}, "name": {"type": "string"}},
    ])
    def test_other_forms_are_not_answered(self, google, questions, fields):
        _call("gmail_search_threads")
        google.form = {"type": "object", "properties": fields}
        assert _call("gmail_send_message", to="ann@example.com") == TE.MCP_FORM_UNSUPPORTED
        assert google.sent == []
        assert len(questions) == 1


class TestResults:
    @pytest.mark.parametrize("result, expected", [
        ({"content": [{"type": "text", "text": "No such thread"}], "isError": True}, "Error: No such thread"),
        ({"content": [], "structuredContent": {"threads": []}}, '{"threads": []}'),
        ({"content": [{"type": "text", "text": "a"}, {"type": "image", "data": "eA==", "mimeType": "image/png"}]},
         "a\n" + TE.MCP_CONTENT_NOT_SHOWN.format(type="image")),
    ])
    def test_converts_to_text(self, google, questions, result, expected):
        google.result = result
        assert _call("gmail_search_threads") == expected

    def test_long_results_are_cut(self, google, questions):
        google.result = {"content": [{"type": "text", "text": "x" * 60_000}]}
        assert len(_call("gmail_search_threads")) < 51_000


_LOCAL_SERVER = '''
import os
from mcp.server.mcpserver import MCPServer
server = MCPServer("local")

@server.tool()
def read_settings() -> str:
    """Show settings."""
    return os.environ["FROM_CONFIG"] + " " + os.environ["FROM_SYSTEM"]

server.run()
'''


def test_local_server_gets_its_environment(tmp_path, monkeypatch):
    """Like Home Assistant: a program that DeskGenie starts and talks to directly."""
    script = tmp_path / "server.py"
    script.write_text(_LOCAL_SERVER, encoding="utf-8")
    monkeypatch.setenv("FROM_SYSTEM", "two")
    servers = {"my server": {"transport": "stdio", "command": sys.executable, "args": [str(script)],
                             "env": {"FROM_CONFIG": "one"}}}
    with patch("tools.mcp_tools.get_mcp_servers", return_value=servers):
        assert _call("my_server_read_settings") == "one two"
