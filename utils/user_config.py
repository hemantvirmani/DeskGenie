"""User configuration management for Desktop AI Agent.

Handles user preferences, folder aliases, LLM settings, MCP servers, and log
level — all stored in a single config.json file.

Load order (first found wins):
  1. Platform app-data dir  — %LOCALAPPDATA%\\DeskGenie\\config.json  (Windows)
                               ~/Library/Application Support/DeskGenie/config.json  (macOS)
                               ~/.local/share/DeskGenie/config.json  (Linux)
  2. Fallback directory     — directory of the running exe / current working directory

A console message is printed when the fallback path is used or when the file
cannot be found at all.
"""

import json
import logging
import sys
from pathlib import Path
from typing import Optional, Any, List

from utils.data_dir import get_config_path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valid log-level names recognised by Python's logging module
# ---------------------------------------------------------------------------
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

# ---------------------------------------------------------------------------
# Default configuration — all sections with sensible built-in values.
# Users should copy config.json.example and fill in their API keys.
# ---------------------------------------------------------------------------
DEFAULT_CONFIG: dict = {
    # ------------------------------------------------------------------
    # Inference configuration (role-based LLM routing)
    # ------------------------------------------------------------------
    "inference": {
        # Seconds to wait for a single LLM API call before timing out.
        "callTimeout": 300,

        # Roles map a purpose to a named LLM entry.
        # "primary" must match a key in "llms".
        # "temperature" controls randomness for this role (0 = deterministic).
        # "fallbacks" is an ordered list of fallback LLM names tried when
        # the primary exhausts all retries. Omit or leave empty for no fallback.
        "roles": {
            "agent":   {"primary": "deepseek",     "temperature": 0.0, "fallbacks": ["gemini-flash"]},
            "vision":  {"primary": "gemini-flash", "temperature": 0.0, "fallbacks": []},
            "advisor": {"primary": "gemini-pro",   "temperature": 0.0, "fallbacks": []}
        },

        # Named LLM instances. Keys are arbitrary user-chosen names.
        # Each entry must have a "type" and a "model".
        # Types: "openrouter" | "ollama"
        "llms": {
            "gemini-flash": {
                "type": "openrouter",
                "apiKey": "",
                "model": "google/gemini-3.8-flash",
                "maxOutputTokens": 8192
            },
            "gemini-pro": {
                "type": "openrouter",
                "apiKey": "",
                "model": "google/gemini-4-neon"
            },
            "deepseek": {
                "type": "openrouter",
                "apiKey": "",
                "model": "deepseek/deepseek-v4.1-flash-1214"
            }
        }
    },

    # ------------------------------------------------------------------
    # Agent behaviour
    # ------------------------------------------------------------------
    "agent": {
        # Maximum number of tool-call steps the agent may take per question.
        "maxSteps": 25,
        # Maximum LLM retry attempts on 504 / empty-response errors.
        "maxRetries": 3,
        # Search result limits
        "search": {
            "webMaxResults": 8,
            "wikiMaxDocs": 5,
            "arxivMaxDocs": 3
        }
    },

    # ------------------------------------------------------------------
    # Observability (Langfuse)
    # ------------------------------------------------------------------
    "observability": {
        "langfuse": {
            # Get your keys at https://cloud.langfuse.com
            "publicKey": "",
            "secretKey": "",
            "host": "https://us.cloud.langfuse.com",
            "projectName": "Desktop-Agent"
        }
    },

    # ------------------------------------------------------------------
    # MCP server configuration (same structure as Claude Code settings.json)
    # Each key is a server name; supported transports: "stdio" | "sse"
    # ------------------------------------------------------------------
    "mcpServers": {},

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    "logging": {
        # Python log level: DEBUG | INFO | WARNING | ERROR | CRITICAL
        "level": "INFO"
    },

    # ------------------------------------------------------------------
    # Folder aliases — short names that resolve to real paths.
    # Example: "prax" -> "C:/Work/Praxis"
    # ------------------------------------------------------------------
    "folder_aliases": {},

    # ------------------------------------------------------------------
    # Tool behaviour preferences
    # ------------------------------------------------------------------
    "preferences": {
        "default_output_dir": "downloads",
        "image_quality": 85,
        "pdf_dpi": 200
    },

    # ------------------------------------------------------------------
    # Memory
    # ------------------------------------------------------------------
    "memory": {
        "enabled": True,
        "currentChatMaxMessages": 6,
        "episodic": {
            "enabled": True,
            "topK": 3,
            "similarityThreshold": 0.40,
            "maxEpisodes": 120
        },
        "semantic": {
            "enabled": True,
            "distillationEveryN": 20
        }
    },

    "scheduler": {
        "jobs": [
            {
                "id": "semantic_distillation",
                "enabled": True,
                "trigger": "interval",
                "minutes": 60,
                "action": "distill_memory"
            },
            {
                "id": "episodic_pruning",
                "enabled": True,
                "trigger": "cron",
                "hour": 3,
                "minute": 0,
                "action": "prune_memory"
            }
        ]
    }
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_fallback_dir() -> Path:
    """Return the directory of the running exe or, in dev mode, the cwd."""
    if getattr(sys, "frozen", False):
        # PyInstaller bundle — use the folder containing the exe
        return Path(sys.executable).parent
    return Path.cwd()


def get_config_file() -> Path:
    """Return the config.json in use, or the default place for one if there is none yet.

    Returns:
        Path to config.json. It may not exist.
    """
    default_path = get_config_path()
    fallback_path = _get_fallback_dir() / "config.json"
    return fallback_path if fallback_path.exists() and not default_path.exists() else default_path


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge *override* into a copy of *base*.

    Nested dicts are merged rather than replaced so that a partial
    config.json still picks up all default values for missing keys.
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _try_load_json(path: Path) -> Optional[dict]:
    """Attempt to parse a JSON file; return None on any error."""
    from resources.log_strings import ConfigMessages as CM
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        print(CM.CONFIG_PARSE_ERROR.format(error=exc))
        print(CM.CONFIG_PATH_INFO.format(path=path))
        return None
    except IOError as exc:
        print(CM.CONFIG_READ_ERROR.format(error=exc))
        print(CM.CONFIG_PATH_INFO.format(path=path))
        return None


def _load_config() -> dict:
    """Load config.json with two-path fallback.

    Returns:
        Merged configuration dict (user values overlaid on DEFAULT_CONFIG).
    """
    from resources.log_strings import ConfigMessages as CM

    default_path: Path = get_config_path()
    fallback_path: Path = _get_fallback_dir() / "config.json"

    raw: Optional[dict] = None

    if default_path.exists():
        raw = _try_load_json(default_path)
    else:
        # Only print the fallback notice when the fallback path is *different*
        if default_path != fallback_path:
            print(CM.CONFIG_NOT_FOUND_DEFAULT.format(
                path=default_path, fallback=fallback_path
            ))

        if fallback_path.exists():
            raw = _try_load_json(fallback_path)
            if raw is not None:
                print(CM.CONFIG_LOADED_FALLBACK.format(path=fallback_path))
        else:
            print(CM.CONFIG_NOT_FOUND_ANYWHERE.format(
                default=default_path, fallback=fallback_path
            ))

    if raw is None:
        return _deep_merge({}, DEFAULT_CONFIG)

    return _deep_merge(DEFAULT_CONFIG, raw)


def _save_config(config: dict) -> bool:
    """Persist *config* to the default app-data path.

    Returns:
        True on success, False otherwise.
    """
    config_path = get_config_path()
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as fh:
            json.dump(config, fh, indent=2, ensure_ascii=False)
        return True
    except IOError:
        return False


# ---------------------------------------------------------------------------
# Public read helpers
# ---------------------------------------------------------------------------

def get_inference_config() -> dict:
    """Return the full ``inference`` section of config.json.

    Returns:
        Dict with keys ``agentTemperature``, ``callTimeout``, ``roles``, ``llms``.
    """
    return _deep_merge(
        DEFAULT_CONFIG["inference"],
        _load_config().get("inference", {})
    )


def get_role_config(role: str) -> dict:
    """Return the role config dict for a named role.

    Args:
        role: One of ``"agent"``, ``"vision"``, ``"advisor"``.

    Returns:
        Dict with keys ``primary`` and ``fallbacks``.
    """
    defaults = DEFAULT_CONFIG["inference"]["roles"].get(role, {"primary": "gemini-flash", "temperature": 0.0, "fallbacks": []})
    roles = get_inference_config().get("roles", {})
    return _deep_merge(defaults, roles.get(role, {}))


def get_model_config(name: str) -> dict:
    """Return the config dict for a named LLM instance.

    Args:
        name: Key in config.json ``inference.llms`` (e.g. ``"gemini-flash"``).

    Returns:
        LLM config dict merged with defaults for that entry (empty dict if unknown).
    """
    llms = get_inference_config().get("llms", {})
    default_llms = DEFAULT_CONFIG["inference"]["llms"]
    defaults = default_llms.get(name, {})
    return _deep_merge(defaults, llms.get(name, {}))


def get_fallback_providers(role: str) -> List[str]:
    """Return the ordered fallback LLM name list for a role.

    Args:
        role: One of ``"agent"``, ``"vision"``, ``"advisor"``.

    Returns:
        List of fallback LLM names; empty list if none configured.
    """
    return get_role_config(role).get("fallbacks", [])


def get_mcp_servers() -> dict:
    """Return the ``mcpServers`` section of config.json.

    Returns:
        Dict mapping server name → transport config (same shape as
        Claude Code's settings.json ``mcpServers`` block).
    """
    return _load_config().get("mcpServers", {})


def get_mcp_server_name(server_key: str) -> str:
    """Return the name to show for an MCP server.

    Args:
        server_key: Key in config.json, such as ``"home_assistant"``.

    Returns:
        Name such as "Home Assistant".
    """
    return server_key.replace("_", " ").title()


def get_log_level() -> int:
    """Return the Python ``logging`` level integer from config.json.

    Returns:
        A ``logging.*`` constant (e.g. ``logging.INFO``). Defaults to
        ``logging.INFO`` for invalid/missing values.
    """
    from resources.log_strings import ConfigMessages as CM

    level_str: str = _load_config().get("logging", {}).get("level", "INFO").upper()
    if level_str not in _VALID_LOG_LEVELS:
        print(CM.LOG_LEVEL_INVALID.format(level=level_str))
        return logging.INFO
    return getattr(logging, level_str)


# ---------------------------------------------------------------------------
# Agent / search config
# ---------------------------------------------------------------------------

def get_agent_config() -> dict:
    """Return the ``agent`` section of config.json.

    Returns:
        Dict with keys ``maxSteps``, ``maxRetries``, and ``search``.
    """
    return _deep_merge(
        DEFAULT_CONFIG["agent"],
        _load_config().get("agent", {})
    )


def get_search_config() -> dict:
    """Return the ``agent.search`` sub-section of config.json.

    Returns:
        Dict with keys ``webMaxResults``, ``wikiMaxDocs``, ``arxivMaxDocs``.
    """
    return _deep_merge(
        DEFAULT_CONFIG["agent"]["search"],
        get_agent_config().get("search", {})
    )


def get_observability_config() -> dict:
    """Return the ``observability`` section of config.json.

    Returns:
        Dict with a ``langfuse`` sub-dict containing ``publicKey``,
        ``secretKey``, ``host``, and ``projectName``.
    """
    return _deep_merge(
        DEFAULT_CONFIG["observability"],
        _load_config().get("observability", {})
    )


# ---------------------------------------------------------------------------
# Folder aliases (read/write)
# ---------------------------------------------------------------------------

def get_folder_alias(alias: str) -> Optional[str]:
    """Get the path for a folder alias.

    Args:
        alias: The alias name (case-insensitive).

    Returns:
        The path string or None if alias not found.
    """
    config = _load_config()
    aliases = config.get("folder_aliases", {})
    alias_lower = alias.lower()
    for key, value in aliases.items():
        if key.lower() == alias_lower:
            return value
    return None


def set_folder_alias(alias: str, path: str) -> bool:
    """Set a folder alias.

    Args:
        alias: The alias name.
        path: The path to associate with the alias.

    Returns:
        True if saved successfully.
    """
    config = _load_config()
    config.setdefault("folder_aliases", {})[alias.lower()] = path
    return _save_config(config)


def remove_folder_alias(alias: str) -> bool:
    """Remove a folder alias.

    Args:
        alias: The alias name to remove.

    Returns:
        True if removed and saved, False if alias didn't exist.
    """
    config = _load_config()
    aliases = config.get("folder_aliases", {})
    alias_lower = alias.lower()
    key_to_remove = next((k for k in aliases if k.lower() == alias_lower), None)
    if key_to_remove is None:
        return False
    del config["folder_aliases"][key_to_remove]
    return _save_config(config)


def list_folder_aliases() -> dict[str, str]:
    """Get all folder aliases.

    Returns:
        Dictionary of alias -> path mappings.
    """
    aliases = _load_config().get("folder_aliases", {})
    return {alias: path for alias, path in aliases.items() if not alias.startswith("$")}  # skip "$comment"


# ---------------------------------------------------------------------------
# Preferences (read/write)
# ---------------------------------------------------------------------------

def get_preference(key: str, default: Any = None) -> Any:
    """Get a preference value.

    Args:
        key: The preference key.
        default: Default value if key not found.

    Returns:
        The preference value or default.
    """
    return _load_config().get("preferences", {}).get(key, default)


def set_preference(key: str, value: Any) -> bool:
    """Set a preference value.

    Args:
        key: The preference key.
        value: The value to set.

    Returns:
        True if saved successfully.
    """
    config = _load_config()
    config.setdefault("preferences", {})[key] = value
    return _save_config(config)


def get_memory_config() -> dict:
    """Return the ``memory`` section of config.json.

    Returns:
        Dict with memory settings; falls back to defaults for missing keys.
    """
    return _deep_merge(
        DEFAULT_CONFIG["memory"],
        _load_config().get("memory", {})
    )


def get_scheduler_config() -> dict:
    """Return the ``scheduler`` section of config.json.

    The user's jobs list wholly replaces the default list when present.

    Returns:
        Dict with scheduler settings; falls back to defaults for missing keys.
    """
    return _deep_merge(
        DEFAULT_CONFIG["scheduler"],
        _load_config().get("scheduler", {})
    )


# ---------------------------------------------------------------------------
# Full config access / reset
# ---------------------------------------------------------------------------

def get_full_config() -> dict:
    """Get the full merged configuration.

    Returns:
        Complete configuration dictionary.
    """
    return _load_config()


def reset_config() -> bool:
    """Reset configuration to defaults.

    Returns:
        True if saved successfully.
    """
    import copy
    return _save_config(copy.deepcopy(DEFAULT_CONFIG))
