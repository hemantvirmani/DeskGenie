"""Unit tests for utils/user_config.py — all patched to avoid touching real config."""

import copy
import logging
import pytest
from unittest.mock import patch
import utils.user_config as _uc
from utils.user_config import (
    _deep_merge,
    DEFAULT_CONFIG,
    get_log_level,
    get_memory_config,
    get_scheduler_config,
    get_active_provider,
    get_provider_config,
    get_agent_config,
    get_search_config,
    get_folder_alias,
    set_folder_alias,
    remove_folder_alias,
    list_folder_aliases,
    get_preference,
    set_preference,
    get_all_preferences,
    reset_config,
)


# ---------------------------------------------------------------------------
# _deep_merge
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _restore_default_config():
    """Deep-copy DEFAULT_CONFIG before each test; restore after.

    _deep_merge shares mutable dict references for new keys, so set_folder_alias
    and set_preference can mutate DEFAULT_CONFIG["folder_aliases"] / ["preferences"].
    This fixture prevents cross-test contamination.
    """
    saved = copy.deepcopy(_uc.DEFAULT_CONFIG)
    yield
    _uc.DEFAULT_CONFIG.clear()
    _uc.DEFAULT_CONFIG.update(saved)


class TestDeepMerge:
    def test_flat_override(self):
        base = {"a": 1, "b": 2}
        override = {"b": 99}
        result = _deep_merge(base, override)
        assert result == {"a": 1, "b": 99}

    def test_nested_merge(self):
        base = {"llm": {"model": "gpt-4", "temperature": 0}}
        override = {"llm": {"temperature": 1}}
        result = _deep_merge(base, override)
        assert result["llm"]["model"] == "gpt-4"
        assert result["llm"]["temperature"] == 1

    def test_does_not_mutate_base(self):
        base = {"a": {"b": 1}}
        _deep_merge(base, {"a": {"c": 2}})
        assert "c" not in base["a"]

    def test_empty_override_returns_base_copy(self):
        base = {"x": 1}
        result = _deep_merge(base, {})
        assert result == base
        assert result is not base

    def test_empty_base(self):
        result = _deep_merge({}, {"a": 1})
        assert result == {"a": 1}

    def test_override_replaces_non_dict_with_dict(self):
        base = {"key": "string_value"}
        override = {"key": {"nested": True}}
        result = _deep_merge(base, override)
        assert result["key"] == {"nested": True}

    def test_new_keys_added(self):
        base = {"a": 1}
        override = {"b": 2}
        result = _deep_merge(base, override)
        assert result == {"a": 1, "b": 2}


# ---------------------------------------------------------------------------
# get_log_level
# ---------------------------------------------------------------------------

class TestGetLogLevel:
    def _with_level(self, level_str):
        cfg = {**DEFAULT_CONFIG, "logging": {"level": level_str}}
        with patch("utils.user_config._load_config", return_value=cfg):
            return get_log_level()

    def test_debug(self):
        assert self._with_level("DEBUG") == logging.DEBUG

    def test_info(self):
        assert self._with_level("INFO") == logging.INFO

    def test_warning(self):
        assert self._with_level("WARNING") == logging.WARNING

    def test_error(self):
        assert self._with_level("ERROR") == logging.ERROR

    def test_critical(self):
        assert self._with_level("CRITICAL") == logging.CRITICAL

    def test_invalid_falls_back_to_info(self):
        assert self._with_level("VERBOSE") == logging.INFO

    def test_case_insensitive(self):
        # The function uppercases internally
        cfg = {**DEFAULT_CONFIG, "logging": {"level": "debug"}}
        with patch("utils.user_config._load_config", return_value=cfg):
            assert get_log_level() == logging.DEBUG


# ---------------------------------------------------------------------------
# get_memory_config
# ---------------------------------------------------------------------------

class TestGetMemoryConfig:
    def test_defaults_returned_when_no_config(self, tmp_config_dir):
        cfg = get_memory_config()
        assert cfg["enabled"] is True
        assert cfg["episodic"]["topK"] == 3
        assert cfg["semantic"]["distillationEveryN"] == 20

    def test_user_override_merged(self):
        override = {**DEFAULT_CONFIG, "memory": {"enabled": False}}
        with patch("utils.user_config._load_config", return_value=override):
            cfg = get_memory_config()
        assert cfg["enabled"] is False
        # Nested defaults still present
        assert "episodic" in cfg

    def test_partial_override_keeps_defaults(self):
        override = {**DEFAULT_CONFIG, "memory": {"episodic": {"topK": 10}}}
        with patch("utils.user_config._load_config", return_value=override):
            cfg = get_memory_config()
        assert cfg["episodic"]["topK"] == 10
        assert cfg["episodic"]["similarityThreshold"] == 0.40  # default preserved


# ---------------------------------------------------------------------------
# get_scheduler_config
# ---------------------------------------------------------------------------

class TestGetSchedulerConfig:
    def test_default_has_distillation_job(self, tmp_config_dir):
        cfg = get_scheduler_config()
        job_ids = [j["id"] for j in cfg.get("jobs", [])]
        assert "semantic_distillation" in job_ids

    def test_default_job_enabled(self, tmp_config_dir):
        cfg = get_scheduler_config()
        job = next(j for j in cfg["jobs"] if j["id"] == "semantic_distillation")
        assert job["enabled"] is True
        assert job["trigger"] == "interval"


# ---------------------------------------------------------------------------
# get_active_provider (shim — returns roles.agent.primary name)
# ---------------------------------------------------------------------------

class TestGetActiveProvider:
    def test_default_returns_agent_primary_name(self, tmp_config_dir):
        # Shim now returns the primary LLM name for the 'agent' role, not a provider type.
        assert get_active_provider() == "gemini-flash"

    def test_respects_custom_agent_primary(self):
        cfg = {
            **DEFAULT_CONFIG,
            "inference": {
                **DEFAULT_CONFIG["inference"],
                "roles": {"agent": {"primary": "claude", "fallbacks": []}},
            },
        }
        with patch("utils.user_config._load_config", return_value=cfg):
            assert get_active_provider() == "claude"


# ---------------------------------------------------------------------------
# get_provider_config (shim — delegates to get_model_config)
# ---------------------------------------------------------------------------

class TestGetProviderConfig:
    def test_known_llm_name_returns_config(self, tmp_config_dir):
        cfg = get_provider_config("gemini-flash")
        assert cfg.get("type") == "google"
        assert "model" in cfg

    def test_unknown_name_returns_empty(self, tmp_config_dir):
        cfg = get_provider_config("unknownprovider")
        assert cfg == {}


# ---------------------------------------------------------------------------
# get_search_config
# ---------------------------------------------------------------------------

class TestGetSearchConfig:
    def test_defaults(self, tmp_config_dir):
        cfg = get_search_config()
        assert cfg["webMaxResults"] == 8
        assert cfg["wikiMaxDocs"] == 5
        assert cfg["arxivMaxDocs"] == 3


# ---------------------------------------------------------------------------
# Folder aliases
# ---------------------------------------------------------------------------

class TestFolderAliases:
    def test_get_alias_missing_returns_none(self, tmp_config_dir):
        assert get_folder_alias("work") is None

    def test_set_and_get_alias(self, tmp_config_dir):
        set_folder_alias("work", "C:/Work")
        assert get_folder_alias("work") == "C:/Work"

    def test_get_alias_case_insensitive(self, tmp_config_dir):
        set_folder_alias("docs", "C:/Docs")
        assert get_folder_alias("DOCS") == "C:/Docs"
        assert get_folder_alias("Docs") == "C:/Docs"

    def test_remove_alias_existing(self, tmp_config_dir):
        import json
        # Pre-write config file so DEFAULT_CONFIG is not mutated by a set call
        initial = copy.deepcopy(_uc.DEFAULT_CONFIG)
        initial["folder_aliases"]["tmp"] = "/tmp"
        (tmp_config_dir / "config.json").write_text(json.dumps(initial), encoding="utf-8")

        result = remove_folder_alias("tmp")
        assert result is True
        assert get_folder_alias("tmp") is None

    def test_remove_alias_nonexistent_returns_false(self, tmp_config_dir):
        assert remove_folder_alias("ghost") is False

    def test_list_aliases_empty(self, tmp_config_dir):
        assert list_folder_aliases() == {}

    def test_list_aliases_populated(self, tmp_config_dir):
        set_folder_alias("a", "/a")
        set_folder_alias("b", "/b")
        aliases = list_folder_aliases()
        assert aliases.get("a") == "/a"
        assert aliases.get("b") == "/b"

    def test_set_alias_overwrites(self, tmp_config_dir):
        set_folder_alias("x", "/old")
        set_folder_alias("x", "/new")
        assert get_folder_alias("x") == "/new"


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------

class TestPreferences:
    def test_get_preference_default_value(self, tmp_config_dir):
        assert get_preference("missing_key", "fallback") == "fallback"

    def test_get_preference_known_default(self, tmp_config_dir):
        # image_quality ships with a default of 85
        assert get_preference("image_quality") == 85

    def test_set_and_get_preference(self, tmp_config_dir):
        set_preference("image_quality", 95)
        assert get_preference("image_quality") == 95

    def test_set_preference_new_key(self, tmp_config_dir):
        set_preference("custom_key", "hello")
        assert get_preference("custom_key") == "hello"

    def test_get_all_preferences_returns_dict(self, tmp_config_dir):
        prefs = get_all_preferences()
        assert isinstance(prefs, dict)
        assert "image_quality" in prefs

    def test_get_all_preferences_reflects_set(self, tmp_config_dir):
        set_preference("pdf_dpi", 300)
        prefs = get_all_preferences()
        assert prefs["pdf_dpi"] == 300

    def test_reset_config_restores_defaults(self, tmp_config_dir):
        set_preference("image_quality", 10)
        reset_config()
        # After reset, config.json holds defaults
        assert get_preference("image_quality") == DEFAULT_CONFIG["preferences"]["image_quality"]
