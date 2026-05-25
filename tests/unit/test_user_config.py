"""Unit tests for utils/user_config.py — all patched to avoid touching real config."""

import logging
import pytest
from unittest.mock import patch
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
)


# ---------------------------------------------------------------------------
# _deep_merge
# ---------------------------------------------------------------------------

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
# get_active_provider
# ---------------------------------------------------------------------------

class TestGetActiveProvider:
    def test_default_is_google(self, tmp_config_dir):
        assert get_active_provider() == "google"

    def test_valid_anthropic(self):
        cfg = {**DEFAULT_CONFIG, "llm": {**DEFAULT_CONFIG["llm"], "activeProvider": "anthropic"}}
        with patch("utils.user_config._load_config", return_value=cfg):
            assert get_active_provider() == "anthropic"

    def test_invalid_falls_back_to_google(self):
        cfg = {**DEFAULT_CONFIG, "llm": {**DEFAULT_CONFIG["llm"], "activeProvider": "notamodel"}}
        with patch("utils.user_config._load_config", return_value=cfg):
            assert get_active_provider() == "google"


# ---------------------------------------------------------------------------
# get_provider_config
# ---------------------------------------------------------------------------

class TestGetProviderConfig:
    def test_google_defaults_present(self, tmp_config_dir):
        cfg = get_provider_config("google")
        assert "agentModel" in cfg
        assert "visionModel" in cfg

    def test_unknown_provider_returns_empty(self, tmp_config_dir):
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
