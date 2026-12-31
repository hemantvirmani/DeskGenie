"""Unit tests for utils/settings.py — every test uses its own config.json."""

import asyncio
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from utils.settings import SettingsError, get_settings, open_config_file, save_settings, sign_in_account
from utils.user_config import get_folder_alias, get_model_config

_MY_CONFIG = {
    "$comment": "my notes",
    "inference": {
        "roles": {"agent": {"$comment": "main", "primary": "deepseek", "fallbacks": ["local"]}},
        "llms": {
            "deepseek": {"type": "openrouter", "apiKey": "old-key", "model": "deepseek/x"},
            "local": {"type": "ollama", "model": "qwen"},
        },
    },
    "mcpServers": {"home": {"url": "http://secret"}},
    "folder_aliases": {"$comment": ["help"], "Away": "Z:/not/connected"},
}


@pytest.fixture(autouse=True)
def no_key_in_environment(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


@pytest.fixture
def config_file(tmp_config_dir):
    path = tmp_config_dir / "config.json"
    path.write_text(json.dumps(_MY_CONFIG), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def own_sign_ins_and_schedules(tmp_path):
    with patch("utils.mcp_oauth.get_sign_ins_dir", return_value=tmp_path / "mcp"), \
         patch("utils.schedules.get_data_dir", return_value=tmp_path):
        yield


def _saved(config_file):
    return json.loads(config_file.read_text(encoding="utf-8"))


class TestGetSettings:
    def test_shows_the_settings_without_keys(self, config_file):
        settings = get_settings()
        assert settings["roles"] == {"agent": "deepseek", "vision": "gemini-flash", "advisor": "gemini-pro"}
        assert settings["folders"] == [{"name": "Away", "path": "Z:/not/connected"}]
        assert {"name": "local", "model": "qwen"} in settings["llms"]
        assert settings["defaultOutputDir"] == "downloads" and settings["memoryEnabled"] is True
        assert "old-key" not in json.dumps(settings) and "secret" not in json.dumps(settings)

    def test_key_status(self, config_file, monkeypatch):
        assert get_settings()["keyStatus"] == "missing"  # two of the built-in models have none
        monkeypatch.setenv("OPENROUTER_API_KEY", "k")
        assert get_settings()["keyStatus"] == "environment"
        save_settings({"openrouterKey": "new"})
        assert get_settings()["keyStatus"] == "saved"

    @pytest.mark.parametrize("text", ['{"a": 1,}', "[]"])
    def test_broken_file_is_an_error(self, config_file, text):
        config_file.write_text(text, encoding="utf-8")
        with pytest.raises(SettingsError):
            get_settings()


class TestSaveSettings:
    def test_changes_nothing_else(self, config_file):
        save_settings({"memoryEnabled": False})
        assert _saved(config_file) == {**_MY_CONFIG, "memory": {"enabled": False}}
        assert list(config_file.parent.iterdir()) == [config_file]

    def test_appearance(self, config_file):
        assert get_settings()["appearance"] == "system"
        save_settings({"appearance": "dark"})
        assert get_settings()["appearance"] == "dark"
        assert _saved(config_file)["preferences"]["appearance"] == "dark"

    def test_key_goes_to_every_openrouter_model(self, config_file):
        save_settings({"openrouterKey": " new-key\n"})
        assert [get_model_config(name).get("apiKey") for name in ("deepseek", "gemini-flash", "gemini-pro", "local")] \
            == ["new-key", "new-key", "new-key", None]

    def test_empty_key_keeps_the_old_one(self, config_file):
        save_settings({"openrouterKey": "  "})
        assert get_model_config("deepseek")["apiKey"] == "old-key"

    def test_role_keeps_its_other_settings(self, config_file):
        save_settings({"roles": {"agent": "local"}})
        assert _saved(config_file)["inference"]["roles"] == {
            "agent": {"$comment": "main", "primary": "local", "fallbacks": ["local"]}}

    def test_folders(self, config_file, tmp_path):
        save_settings({"folders": [{"name": "Away", "path": "Z:/not/connected"},
                                   {"name": " work ", "path": f'"{tmp_path}"'}]})
        assert _saved(config_file)["folder_aliases"] == {
            "$comment": ["help"], "Away": "Z:/not/connected", "work": str(tmp_path)}
        save_settings({"folders": []})
        assert get_folder_alias("work") is None

    def test_output_dir_can_be_a_new_folder_name(self, config_file, tmp_path):
        save_settings({"folders": [{"name": "Work", "path": str(tmp_path)}], "defaultOutputDir": "work"})
        assert get_settings()["defaultOutputDir"] == "work"
        with pytest.raises(SettingsError):
            save_settings({"folders": []})  # its name is still in use

    @pytest.mark.parametrize("changes", [
        {"roles": {"agent": "nonsense"}},
        {"roles": {"nonsense": "deepseek"}},
        {"folders": [{"name": "x", "path": ""}]},
        {"folders": [{"name": "", "path": "C:/"}]},
        {"folders": [{"name": "x", "path": "C:/no/such/folder"}]},
        {"folders": [{"name": "x", "path": "docs"}]},
        {"folders": [{"name": "$x", "path": "Z:/not/connected"}]},
        {"folders": [{"name": "x", "path": "Z:/not/connected"}, {"name": "X", "path": "Z:/not/connected"}]},
        {"defaultOutputDir": "no such name"},
        {"defaultOutputDir": ""},
    ])
    def test_wrong_setting_saves_nothing(self, config_file, changes):
        before = config_file.read_bytes()
        with pytest.raises(SettingsError):
            save_settings({"memoryEnabled": False, "openrouterKey": "new", **changes})
        assert config_file.read_bytes() == before

    def test_broken_file_is_left_alone(self, config_file):
        config_file.write_text('{"inference": {"apiKey": "precious"},}', encoding="utf-8")
        with pytest.raises(SettingsError):
            save_settings({"memoryEnabled": False})
        assert "precious" in config_file.read_text(encoding="utf-8")

    def test_first_save_creates_the_file(self, tmp_config_dir):
        save_settings({"openrouterKey": "first"})
        assert get_model_config("gemini-pro")["apiKey"] == "first"
        assert "memory" not in _saved(tmp_config_dir / "config.json")

    def test_uses_the_file_next_to_the_app(self, tmp_path):
        beside_app = tmp_path / "app" / "config.json"
        beside_app.parent.mkdir()
        beside_app.write_text("{}", encoding="utf-8")
        with patch("utils.user_config.get_config_path", return_value=tmp_path / "data" / "config.json"), \
             patch("utils.user_config._get_fallback_dir", return_value=beside_app.parent):
            save_settings({"memoryEnabled": False})
            assert get_settings()["memoryEnabled"] is False
        assert _saved(beside_app) == {"memory": {"enabled": False}}
        assert not (tmp_path / "data").exists()

    def test_file_that_cannot_be_written(self, config_file):
        before = config_file.read_bytes()
        with patch("utils.settings.os.replace", side_effect=PermissionError("locked")), pytest.raises(SettingsError):
            save_settings({"memoryEnabled": False})
        assert config_file.read_bytes() == before
        assert list(config_file.parent.iterdir()) == [config_file]


class TestGoogleClient:
    _CLIENT = {"clientId": " new.apps.googleusercontent.com ", "clientSecret": "new-secret\n"}

    def test_adds_gmail_and_calendar(self, config_file):
        assert get_settings()["google"]["clientSaved"] is False
        save_settings({"googleClient": self._CLIENT})
        servers = _saved(config_file)["mcpServers"]
        assert list(servers) == ["home", "gmail", "google_calendar"]
        for key in ("gmail", "google_calendar"):
            assert servers[key]["oauth"]["clientId"] == "new.apps.googleusercontent.com"
            assert servers[key]["oauth"]["clientSecret"] == "new-secret"
            assert servers[key]["url"].startswith("https://") and servers[key]["tools"]
        settings = get_settings()
        assert settings["google"]["clientSaved"] is True
        assert settings["accounts"] == [{"key": "gmail", "name": "Gmail", "signedIn": False},
                                        {"key": "google_calendar", "name": "Google Calendar", "signedIn": False}]
        assert "new-secret" not in json.dumps(settings) and "new.apps" not in json.dumps(settings)

    def test_changes_only_the_client_of_servers_that_are_there(self, config_file):
        drive = {"url": "https://drive", "tools": ["a"], "oauth": {
            "issuer": "https://accounts.google.com", "clientId": "YOUR_CLIENT_ID", "scopes": ["x"]}}
        other = {"url": "https://other", "oauth": {"issuer": "https://other", "clientId": "theirs"}}
        config_file.write_text(json.dumps({"mcpServers": {"drive": drive, "other": other}}), encoding="utf-8")
        assert [account["key"] for account in get_settings()["accounts"]] == ["other"]  # drive has no client yet
        save_settings({"googleClient": self._CLIENT})
        drive["oauth"].update(clientId="new.apps.googleusercontent.com", clientSecret="new-secret")
        assert _saved(config_file)["mcpServers"] == {"drive": drive, "other": other}

    @pytest.mark.parametrize("client_id, secret", [("secret", "x.apps.googleusercontent.com"), ("", "s"),
                                                   ("x.apps.googleusercontent.com", " ")])
    def test_wrong_client_saves_nothing(self, config_file, client_id, secret):
        with pytest.raises(SettingsError):
            save_settings({"googleClient": {"clientId": client_id, "clientSecret": secret}})
        assert _saved(config_file) == _MY_CONFIG

    def test_redirect_address_is_the_one_in_the_guide(self, config_file):
        guide = (Path(__file__).parents[2] / "docs" / "CONFIGURATION.md").read_text(encoding="utf-8")
        assert get_settings()["google"]["redirectUri"] in guide

    @pytest.mark.parametrize("oauth", [{"clientId": "no issuer"}, {"clientId": 5, "issuer": 5}])
    def test_wrong_entry_does_not_hide_the_settings(self, config_file, oauth):
        config_file.write_text(json.dumps({"mcpServers": {"$comment": "x", "bad": {"url": "https://x", "oauth": oauth}}}),
                               encoding="utf-8")
        assert get_settings()["accounts"] == [{"key": "bad", "name": "Bad", "signedIn": False}]
        with pytest.raises(SettingsError):
            asyncio.run(sign_in_account("bad"))

    def test_unknown_account(self, config_file):
        with pytest.raises(SettingsError):
            asyncio.run(sign_in_account("home"))  # has no sign-in


class TestOpenConfigFile:
    def test_opens_the_file(self, config_file):
        with patch("utils.settings.open_path") as opened:
            open_config_file()
        opened.assert_called_once_with(str(config_file))

    def test_no_file_yet(self, tmp_config_dir):
        with patch("utils.settings.open_path") as opened, pytest.raises(SettingsError):
            open_config_file()
        opened.assert_not_called()

    def test_nothing_opens_it(self, config_file):
        with patch("utils.settings.open_path", side_effect=OSError("no app")), pytest.raises(SettingsError):
            open_config_file()
