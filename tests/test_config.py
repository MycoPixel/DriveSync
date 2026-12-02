"""Config module tests (uses DRIVE_SYNC_HOME sandbox)."""

import json

import pytest

from drivesync import config


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("DRIVE_SYNC_HOME", str(tmp_path / "home"))
    yield tmp_path / "home"


def test_defaults_when_no_file():
    cfg = config.load_config()
    assert cfg["sync_interval"] == 30
    assert cfg["conflict_policy"] == "newer"
    assert "*.tmp" in cfg["ignore_patterns"]


def test_save_and_reload_roundtrip():
    saved = config.update_config(sync_interval=120, conflict_policy="both",
                                 client_id="abc", client_secret="xyz")
    assert saved["sync_interval"] == 120
    assert json.loads(config.config_path().read_text())["client_id"] == "abc"
    assert config.load_config()["conflict_policy"] == "both"


def test_config_and_home_are_private():
    """config.json holds the OAuth client secret."""
    config.update_config(client_id="cid", client_secret="csec")
    assert config.config_path().stat().st_mode & 0o777 == 0o600
    assert config.app_dir().stat().st_mode & 0o777 == 0o700


def test_unknown_keys_are_dropped():
    saved = config.save_config({"sync_interval": 60, "hacker_key": "x"})
    assert "hacker_key" not in saved


def test_validation_errors():
    with pytest.raises(ValueError):
        config.update_config(sync_interval=2)          # too low
    with pytest.raises(ValueError):
        config.update_config(sync_interval=999999)     # too high
    with pytest.raises(ValueError):
        config.update_config(conflict_policy="chaos")
    with pytest.raises(ValueError):
        config.update_config(server_port=80)           # privileged
    with pytest.raises(ValueError):
        config.update_config(ignore_patterns="*.tmp")  # must be a list


def test_corrupt_config_file_falls_back_to_defaults():
    config.app_dir().mkdir(parents=True, exist_ok=True)
    config.config_path().write_text("{ not json !!!")
    cfg = config.load_config()
    assert cfg["sync_interval"] == 30


def test_env_override_path():
    assert config.app_dir().exists() is False or True  # just resolves
    assert str(config.config_path()).endswith("home/config.json")


def test_scope_and_keyring_defaults():
    cfg = config.load_config()
    assert cfg["drive_scope"] == "full"
    assert cfg["keyring_tokens"] is False


def test_drive_scope_is_normalized_and_validated():
    assert config.update_config(
        drive_scope="READONLY")["drive_scope"] == "readonly"
    assert config.update_config(drive_scope="full")["drive_scope"] == "full"
    with pytest.raises(ValueError):
        config.update_config(drive_scope="write")


def test_appearance_accepts_presets_system_and_custom_hex():
    assert config.update_config(theme="nord-dark")["theme"] == "nord-dark"
    assert config.update_config(accent="system")["accent"] == "system"
    assert config.update_config(accent="#12AbEf")["accent"] == "#12AbEf"
    with pytest.raises(ValueError):
        config.update_config(accent="#12345")
    with pytest.raises(ValueError):
        config.update_config(accent="chartreuse")


def test_glass_intensity_is_validated():
    assert config.update_config(glass_intensity="strong")["glass_intensity"] \
        == "strong"
    with pytest.raises(ValueError):
        config.update_config(glass_intensity="maximum")
