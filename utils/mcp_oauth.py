"""Sign in to MCP servers that use OAuth, such as Google's.

The user signs in once in the browser. The tokens are saved and renewed from then on.
"""

import asyncio
import threading
from collections import Counter
from typing import Any, Dict, Optional

from mcp.client.oauth import (
    Challenge, FileOAuthStore, OAuthApp, OAuthError, RegisteredClient, ServerSettings, UserAuth, authorize_in_browser,
    issuer_hash,
)

from app import config
from resources.error_strings import ToolErrors as TE
from resources.ui_strings import AgentStrings as S
from utils.confirmation import ask_user
from utils.data_dir import APP_NAME, get_sign_ins_dir
from utils.log_streamer import get_global_logger

_USER_ID = "local"
_REDIRECT_URI = f"http://localhost:{config.OAUTH_CALLBACK_PORT}/{{issuer_hash}}/callback"

_one_at_a_time = threading.Lock()  # tools can run in parallel, and only one can listen on the port
_sign_ins: Counter[str] = Counter()  # how often the user signed in to each server


class SignInRefused(OAuthError):
    """The user has not signed in. The message is written for the model."""


def get_auth(server: str, url: str, oauth: Dict[str, Any]) -> UserAuth:
    """Build the authentication for one MCP server.

    Args:
        server: Name to show the user, such as "Gmail".
        url: Address of the MCP server.
        oauth: The server's ``oauth`` section in config.json: ``issuer``, ``clientId``, ``clientSecret``, ``scopes``.
            All are optional for servers that let apps register themselves.

    Returns:
        Authentication for an httpx2 client. It asks the user to sign in when needed.
    """
    client = None
    if oauth.get("clientId"):
        client = RegisteredClient(
            issuer=oauth["issuer"], client_id=oauth["clientId"], client_secret=oauth.get("clientSecret") or None)
    settings = ServerSettings(
        client=client,
        scopes=oauth.get("scopes"),
        resource=url,  # Google's servers describe themselves with a slightly different address
        # Google only gives a token that can be renewed when asked this way. Other services ignore it.
        authorization_params={"access_type": "offline", "prompt": "consent"},
    )

    sign_ins_before = _sign_ins[url]

    async def sign_in(auth: UserAuth, challenge: Optional[Challenge]) -> None:
        await _sign_in(server, url, sign_ins_before, auth, challenge)

    # Not encrypted, like the keys in config.json in the same folder
    store = FileOAuthStore(get_sign_ins_dir(), encryption_key=None)
    app = OAuthApp(APP_NAME, store=store, redirect_uri=_REDIRECT_URI, authorization_handler=sign_in,
                   server_settings={url: settings})
    return app.auth(url, user_id=_USER_ID)


def get_redirect_uri(issuer: str) -> str:
    """Return the address that the user must register with a service before signing in.

    Args:
        issuer: The service's ``issuer`` in config.json.

    Returns:
        Full address on this computer.
    """
    return _REDIRECT_URI.format(issuer_hash=issuer_hash(issuer))


async def is_signed_in(server: str, url: str, oauth: Dict[str, Any]) -> bool:
    """Tell whether there is a saved sign-in. Asks nobody, so it cannot tell if the service ended it.

    Args:
        server: Name to show the user.
        url: Address of the MCP server.
        oauth: The server's ``oauth`` section in config.json.

    Returns:
        True if the sign-in is there and can be renewed.
    """
    return (await get_auth(server, url, oauth).status()).state == "authorized"


async def sign_in(server: str, url: str, oauth: Dict[str, Any]) -> None:
    """Sign in with the browser now, instead of when a tool needs it.

    Args:
        server: Name to show the user.
        url: Address of the MCP server.
        oauth: The server's ``oauth`` section in config.json.

    Raises:
        OAuthError: If the user did not sign in, or a tool is waiting for a sign-in already.
    """
    if not _one_at_a_time.acquire(blocking=False):
        raise OAuthError(TE.MCP_SIGN_IN_BUSY)
    try:
        await _authorize(server, get_auth(server, url, oauth))
        _sign_ins[url] += 1
    finally:
        _one_at_a_time.release()


async def sign_out(server: str, url: str, oauth: Dict[str, Any], revoke: bool) -> None:
    """Delete the saved sign-in.

    Args:
        server: Name to show the user.
        url: Address of the MCP server.
        oauth: The server's ``oauth`` section in config.json.
        revoke: Also end DeskGenie's access at the service. Google then ends it for all its products.
    """
    await get_auth(server, url, oauth).delete_tokens(revoke=revoke)


async def _authorize(server: str, auth: UserAuth, challenge: Optional[Challenge] = None) -> None:
    """Sign in with the browser, and explain it if the user gave no access there."""
    try:
        await authorize_in_browser(auth, challenge, timeout=config.CONFIRMATION_TIMEOUT)
    except OAuthError as e:
        # Google leaves "iss" out when it reports that the user refused, and the library checks that first
        if e.reason in ("access_denied", "iss_missing"):
            raise OAuthError(TE.MCP_SIGN_IN_NO_ACCESS.format(server=server), reason="access_denied") from e
        raise


async def _sign_in(
        server: str, url: str, sign_ins_before: int, auth: UserAuth, challenge: Optional[Challenge]) -> None:
    """Ask the user, then sign in with the browser."""
    await asyncio.to_thread(_one_at_a_time.acquire)
    try:
        if _sign_ins[url] != sign_ins_before:
            return  # another tool signed in since this one started
        approved = await asyncio.to_thread(ask_user, S.MCP_SIGN_IN_QUESTION.format(server=server))
        if not approved:
            message = TE.MCP_SIGN_IN_NOBODY_TO_ASK if approved is None else TE.MCP_SIGN_IN_DECLINED
            raise SignInRefused(message.format(server=server), reason="access_denied")
        get_global_logger().info(S.MCP_SIGN_IN_WAITING.format(server=server))
        await _authorize(server, auth, challenge)
        _sign_ins[url] += 1
    finally:
        _one_at_a_time.release()
