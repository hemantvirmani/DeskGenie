"""What the Settings screen shows and saves.

Saving changes only the settings on the screen. Everything else in the user's config.json,
such as comments and MCP servers, stays as it is.
"""

import asyncio
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from resources.state_strings import ModelProviders as MP
from resources.ui_strings import APIStrings as S
from utils import mcp_oauth
from utils.data_dir import resolve_path_alias
from utils.launcher import open_path
from utils.schedules import list_schedules
from utils.user_config import (
    DEFAULT_CONFIG, get_config_file, get_inference_config, get_mcp_server_name, get_mcp_servers, get_memory_config,
    get_preference, list_folder_aliases,
)

logger = logging.getLogger(__name__)

_GOOGLE_ISSUER = "https://accounts.google.com"
_GOOGLE_CLIENT_ID_END = ".apps.googleusercontent.com"
_PLACEHOLDER = "YOUR_"  # How config.json.example marks what the user must fill in
_EXAMPLE_FILE = Path(__file__).parent.parent / "config.json.example"  # The built app includes it too
_ROLES = tuple(DEFAULT_CONFIG["inference"]["roles"])
_saving = threading.Lock()
_signing_in: Optional[asyncio.Task] = None


class SettingsError(ValueError):
    """The settings cannot be shown or saved. The message is for the user."""


def get_settings() -> Dict[str, Any]:
    """Return the settings for the screen. API keys stay out: it only learns whether there is one.

    Returns:
        ``configFile``, ``keyStatus`` ("saved", "environment" or "missing"), ``llms``, ``roles``,
        ``folders``, ``appearance``, ``defaultOutputDir``, ``memoryEnabled``, ``schedules``, ``accounts`` (the MCP
        servers that need a sign-in) and ``google`` (whether there is a client, and the address to register for it).

    Raises:
        SettingsError: If config.json cannot be read.
    """
    _read_config_file()  # the functions below would show the defaults instead of an error
    inference = get_inference_config()
    llms = {name: llm for name, llm in inference["llms"].items() if isinstance(llm, dict)}
    if all(llm.get("apiKey") for llm in llms.values() if llm.get("type") == MP.OPENROUTER):
        key_status = "saved"
    else:
        key_status = "environment" if os.environ.get("OPENROUTER_API_KEY") else "missing"
    return {
        "configFile": str(get_config_file()),
        "keyStatus": key_status,
        "llms": [{"name": name, "model": llm.get("model", "")} for name, llm in llms.items()],
        "roles": {role: inference["roles"][role]["primary"] for role in _ROLES},
        "folders": [{"name": name, "path": path} for name, path in list_folder_aliases().items()],
        "appearance": get_preference("appearance"),
        "defaultOutputDir": get_preference("default_output_dir"),
        "memoryEnabled": get_memory_config()["enabled"],
        "schedules": list_schedules(),
        "accounts": asyncio.run(_list_accounts()),
        "google": {
            "clientSaved": any(_is_google(cfg) for cfg in _get_accounts().values()),
            "redirectUri": mcp_oauth.get_redirect_uri(_GOOGLE_ISSUER),
        },
    }


def save_settings(changes: Dict[str, Any]) -> None:
    """Save changed settings to config.json. Saves nothing if one of them is wrong.

    Args:
        changes: ``openrouterKey``, ``googleClient`` (with ``clientId`` and ``clientSecret``) and any of ``roles``,
            ``folders``, ``appearance``, ``defaultOutputDir`` and ``memoryEnabled`` in the shape that ``get_settings`` returns.

    Raises:
        SettingsError: If a setting is wrong, or config.json cannot be read or written.
    """
    with _saving:
        config = _read_config_file()
        if key := changes.get("openrouterKey", "").strip():
            for name, llm in get_inference_config()["llms"].items():
                if isinstance(llm, dict) and llm.get("type") == MP.OPENROUTER:
                    _get_section(config, "inference", "llms", name)["apiKey"] = key
        for role, llm_name in changes.get("roles", {}).items():
            if role not in _ROLES or llm_name not in get_inference_config()["llms"]:
                raise SettingsError(S.MODEL_UNKNOWN.format(name=llm_name))
            _get_section(config, "inference", "roles", role)["primary"] = llm_name
        if "folders" in changes:
            _set_folders(config, changes["folders"])
        if "appearance" in changes:
            _get_section(config, "preferences")["appearance"] = changes["appearance"]
        if "defaultOutputDir" in changes:
            _get_section(config, "preferences")["default_output_dir"] = _clean_path(changes["defaultOutputDir"])
        if "folders" in changes or "defaultOutputDir" in changes:
            _check_output_dir(config)
        if "memoryEnabled" in changes:
            _get_section(config, "memory")["enabled"] = changes["memoryEnabled"]
        if "googleClient" in changes:
            _set_google_client(config, changes["googleClient"])
        _write_config_file(config)


async def sign_in_account(key: str) -> None:
    """Sign in to an account with the browser, and wait until that is done.

    Doing this again starts over, for example after the user closed the browser tab.

    Args:
        key: The account's ``key`` from ``get_settings``.

    Raises:
        SettingsError: If the user did not sign in.
    """
    global _signing_in
    account = _get_account(key)
    if _signing_in and not _signing_in.done():
        _signing_in.cancel()
        await asyncio.wait([_signing_in])
    task = _signing_in = asyncio.create_task(mcp_oauth.sign_in(*account))
    await asyncio.wait([task])
    if task.cancelled():
        raise SettingsError(S.SIGN_IN_RESTARTED)
    if error := task.exception():
        raise SettingsError(S.SIGN_IN_FAILED.format(server=account[0], error=error)) from error


async def sign_out_account(key: str) -> None:
    """Sign out of an account.

    Args:
        key: The account's ``key`` from ``get_settings``.

    Raises:
        SettingsError: If the sign-in cannot be deleted.
    """
    account = _get_account(key)
    issuer = account[2].get("issuer")
    # Google ends the access of all its products at once, so do that only with the last one
    others_need_it = issuer and any(
        other["signedIn"] for other in await _list_accounts()
        if other["key"] != key and _get_accounts()[other["key"]]["oauth"].get("issuer") == issuer)
    try:
        await mcp_oauth.sign_out(*account, revoke=not others_need_it)
    except Exception as e:
        raise SettingsError(S.SIGN_OUT_FAILED.format(server=account[0], error=e)) from e


def open_config_file() -> None:
    """Open config.json in the user's editor.

    Raises:
        SettingsError: If there is no file yet, or no app opens it.
    """
    path = get_config_file()
    if not path.exists():
        raise SettingsError(S.CONFIG_NOT_CREATED)
    try:
        open_path(str(path))
    except Exception as e:
        raise SettingsError(S.CONFIG_NOT_OPENED.format(error=e)) from e


def _get_section(config: Dict[str, Any], *names: str) -> Dict[str, Any]:
    """Return a nested section of the config, and create it if it is missing."""
    for name in names:
        config = config.setdefault(name, {})
    return config


def _get_oauth_servers(servers: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Return the MCP servers that need a sign-in."""
    return {key: cfg for key, cfg in servers.items()
            if isinstance(cfg, dict) and cfg.get("url") and isinstance(cfg.get("oauth"), dict)}


def _get_accounts() -> Dict[str, Dict[str, Any]]:
    """Return the MCP servers that the user can sign in to, so not those with a client ID left to fill in."""
    return {key: cfg for key, cfg in _get_oauth_servers(get_mcp_servers()).items()
            if not str(cfg["oauth"].get("clientId", "")).startswith(_PLACEHOLDER)}


def _get_account(key: str) -> Tuple[str, str, Dict[str, Any]]:
    """Return the name, address and ``oauth`` section of an account."""
    cfg = _get_accounts().get(key)
    if cfg is None:
        raise SettingsError(S.ACCOUNT_UNKNOWN.format(name=key))
    return get_mcp_server_name(key), cfg["url"], cfg["oauth"]


async def _list_accounts() -> List[Dict[str, Any]]:
    """List the accounts for the screen."""
    accounts = []
    for key in _get_accounts():
        account = _get_account(key)
        try:
            signed_in = await mcp_oauth.is_signed_in(*account)
        except Exception as e:  # one wrong entry in config.json must not hide all settings
            logger.warning(S.SIGN_IN_FAILED.format(server=account[0], error=e))
            signed_in = False
        accounts.append({"key": key, "name": account[0], "signedIn": signed_in})
    return accounts


def _is_google(server: Dict[str, Any]) -> bool:
    """True for a server that signs in with Google."""
    return server["oauth"].get("issuer") == _GOOGLE_ISSUER


def _set_google_client(config: Dict[str, Any], client: Dict[str, str]) -> None:
    """Use a client for all of Google's servers. Adds those of config.json.example if there are none."""
    client_id, client_secret = client["clientId"].strip(), client["clientSecret"].strip()
    if not client_id.endswith(_GOOGLE_CLIENT_ID_END) or not client_secret:
        raise SettingsError(S.GOOGLE_CLIENT_WRONG)
    servers = _get_section(config, "mcpServers")
    if not any(_is_google(cfg) for cfg in _get_oauth_servers(servers).values()):
        examples = json.loads(_EXAMPLE_FILE.read_text(encoding="utf-8"))["mcpServers"]
        for key, cfg in _get_oauth_servers(examples).items():
            if _is_google(cfg):
                servers.setdefault(key, cfg)
    for cfg in _get_oauth_servers(servers).values():
        if _is_google(cfg):
            cfg["oauth"].update(clientId=client_id, clientSecret=client_secret)


def _clean_path(path: str) -> str:
    """Remove the quotes that "Copy as path" in Windows adds."""
    return path.strip().strip('"')


def _is_folder(path: str) -> bool:
    """True for the full path of a folder that exists."""
    return Path(path).is_absolute() and Path(path).is_dir()


def _set_folders(config: Dict[str, Any], folders: List[Dict[str, str]]) -> None:
    """Replace the short names of folders. Only new paths must exist, since a drive can be away for a while."""
    section = _get_section(config, "folder_aliases")
    known_paths = list(section.values())
    comments = {name: value for name, value in section.items() if name.startswith("$")}
    result: Dict[str, str] = {}
    for folder in folders:
        name, path = folder["name"].strip(), _clean_path(folder["path"])
        if not name or not path:
            raise SettingsError(S.FOLDER_INCOMPLETE)
        if name.startswith("$"):
            raise SettingsError(S.FOLDER_BAD_NAME.format(name=name))
        if name.lower() in (other.lower() for other in result):
            raise SettingsError(S.FOLDER_DUPLICATE.format(name=name))
        if path not in known_paths and not _is_folder(path):
            raise SettingsError(S.FOLDER_NOT_FOUND.format(path=path))
        result[name] = path
    config["folder_aliases"] = {**comments, **result}


def _check_output_dir(config: Dict[str, Any]) -> None:
    """Raise an error if the default save folder is neither a known name nor a folder that exists."""
    output_dir = config.get("preferences", {}).get("default_output_dir", get_preference("default_output_dir"))
    names = {name.lower(): path for name, path in config.get("folder_aliases", {}).items()}
    old_names = {name.lower() for name in list_folder_aliases()}
    path = names.get(output_dir.lower())
    if path is None and output_dir.lower() not in old_names:
        path = resolve_path_alias(output_dir)
    if not _is_folder(str(path or output_dir)):
        raise SettingsError(S.FOLDER_NOT_FOUND.format(path=output_dir))


def _read_config_file() -> Dict[str, Any]:
    """Return the user's own config.json without the defaults."""
    path = get_config_file()
    if not path.exists():
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict):
            raise ValueError(type(config).__name__)
        return config
    except (OSError, ValueError) as e:
        raise SettingsError(S.CONFIG_UNREADABLE.format(error=e)) from e


def _write_config_file(config: Dict[str, Any]) -> None:
    """Replace config.json in one step, so that a crash cannot leave half a file."""
    path = get_config_file()
    temporary = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    except OSError as e:
        temporary.unlink(missing_ok=True)
        raise SettingsError(S.CONFIG_NOT_WRITTEN.format(error=e)) from e
