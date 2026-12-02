"""Pre/post sync hooks: opt-in shell commands around one pass."""

import pytest

from drivesync import config, hooks


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("DRIVE_SYNC_HOME", str(tmp_path / "home"))
    yield


def test_empty_hook_is_a_noop():
    result = hooks.run("   ")
    assert result["ran"] is False and result["ok"] is True


def test_successful_hook_captures_output():
    result = hooks.run("printf hello")
    assert result["ran"] is True and result["ok"] is True
    assert result["stdout"] == "hello"
    assert result["timed_out"] is False


def test_failing_and_timing_out_hooks_are_reported_not_raised():
    failed = hooks.run("exit 3")
    assert failed["ok"] is False and failed["returncode"] == 3
    slow = hooks.run("sleep 2", timeout=1)
    assert slow["ok"] is False and slow["timed_out"] is True


def test_hook_config_is_validated():
    cfg = config.update_config(pre_sync_hook="echo pre",
                               post_sync_hook="echo post", hook_timeout=30)
    assert cfg["pre_sync_hook"] == "echo pre"
    assert cfg["hook_timeout"] == 30
    with pytest.raises(ValueError):
        config.update_config(hook_timeout=0)
    with pytest.raises(ValueError):
        config.update_config(pre_sync_hook="x" * 2001)
