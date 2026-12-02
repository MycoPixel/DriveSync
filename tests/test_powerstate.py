"""Battery/idle probes fail open and never raise."""

import pytest

from drivesync import config, powerstate


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setenv("DRIVE_SYNC_HOME", "/tmp/drivesync-power-test")
    powerstate.clear_cache()
    yield
    powerstate.clear_cache()


def test_battery_env_override(monkeypatch):
    monkeypatch.setenv("DRIVE_SYNC_ON_BATTERY", "yes")
    assert powerstate.on_battery() == (True, "env")
    powerstate.clear_cache()
    monkeypatch.setenv("DRIVE_SYNC_ON_BATTERY", "no")
    assert powerstate.on_battery() == (False, "env")


def test_unknown_battery_is_none_not_an_exception(monkeypatch):
    monkeypatch.delenv("DRIVE_SYNC_ON_BATTERY", raising=False)
    value, source = powerstate.on_battery()
    assert value in (True, False, None)
    assert isinstance(source, str)


def test_idle_seconds_is_none_or_a_number(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_ID", raising=False)
    value = powerstate.idle_seconds()
    assert value is None or value >= 0


def test_power_config_is_validated():
    cfg = config.update_config(respect_battery=False, battery_action="pause",
                               battery_bandwidth_kb=0, idle_only=True,
                               idle_seconds=30)
    assert cfg["battery_action"] == "pause"
    assert cfg["idle_only"] is True
    with pytest.raises(ValueError):
        config.update_config(battery_action="explode")
    with pytest.raises(ValueError):
        config.update_config(idle_seconds=1)
