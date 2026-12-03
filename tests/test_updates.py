"""GitHub release update checker (no network in tests)."""

import json

import pytest

from drivesync import config, updates


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("DRIVE_SYNC_HOME", str(tmp_path / "home"))
    monkeypatch.delenv(updates.DISABLE_ENV, raising=False)
    yield


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self.payload


def release(tag="v9.9.9", **extra):
    payload = {
        "tag_name": tag,
        "name": "DriveSync " + tag,
        "html_url": "https://github.com/MycoPixel/DriveSync/releases/tag/" + tag,
        "published_at": "2026-12-01T12:00:00Z",
        "body": "notes",
        "assets": [
            {"name": "drivesync_9.9.9-1_all.deb",
             "browser_download_url": "https://example.test/drivesync.deb",
             "size": 1234},
        ],
    }
    payload.update(extra)
    return payload


def use_release(monkeypatch, payload=None, status=200):
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResponse(payload if payload is not None else release(),
                            status=status)

    monkeypatch.setattr(updates.requests, "get", fake_get)
    return calls


def test_version_parsing_and_comparison():
    assert updates.parse_version("v0.9.2") == (0, 9, 2)
    assert updates.parse_version(" 1.2 ") == (1, 2)
    assert updates.parse_version("not a version") == ()
    assert updates.version_tuple("1.2") == (1, 2, 0, 0)
    assert updates.is_newer("0.10.0", "0.9.9")
    assert updates.is_newer("1.0", "0.99.99")
    assert not updates.is_newer("0.9.1", "0.9.1")
    assert not updates.is_newer("0.9.0", "0.9.1")
    assert not updates.is_newer("junk", "0.9.1")


def test_check_fetches_release_assets_and_caches(monkeypatch):
    calls = use_release(monkeypatch)
    result = updates.check("0.9.1")
    assert result["ok"] and result["update_available"]
    assert result["latest"] == "9.9.9"
    assert result["url"].endswith("/v9.9.9")
    assert result["assets"][0]["name"] == "drivesync_9.9.9-1_all.deb"
    assert calls and calls[0][1]["timeout"] == updates.REQUEST_TIMEOUT
    assert "DriveSync/0.9.1" in calls[0][1]["headers"]["User-Agent"]

    # second call is served from the cache, without touching GitHub
    calls.clear()
    cached = updates.check("0.9.1")
    assert cached["cached"] is True
    assert cached["latest"] == "9.9.9"
    assert calls == []
    assert updates._cache_path().stat().st_mode & 0o777 == 0o600


def test_force_bypasses_the_cache(monkeypatch):
    use_release(monkeypatch)
    assert updates.check("0.9.1")["cached"] is False
    calls = use_release(monkeypatch)
    forced = updates.check("0.9.1", force=True)
    assert forced["cached"] is False
    assert calls


def test_disabled_in_settings_and_environment(monkeypatch):
    calls = use_release(monkeypatch)
    config.update_config(update_check_enabled=False)
    result = updates.check("0.9.1")
    assert result["enabled"] is False and result["ok"] is True
    assert "disabled" in result["reason"]
    assert calls == []

    config.update_config(update_check_enabled=True)
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    assert updates.check("0.9.1")["enabled"] is False
    assert calls == []


def test_network_failure_is_reported_not_raised(monkeypatch):
    def broken(*_args, **_kwargs):
        raise OSError("offline")

    monkeypatch.setattr(updates.requests, "get", broken)
    result = updates.check("0.9.1")
    assert result["ok"] is False
    assert "offline" in result["error"]
    assert result["update_available"] is False
    assert "Could not check" in updates.summary(result)


def test_a_failed_refresh_keeps_the_last_good_answer(monkeypatch):
    config.update_config(update_check_interval_hours=1)
    use_release(monkeypatch)
    first = updates.check("0.9.1")
    assert first["ok"] and first["update_available"]

    # age the cache past the (1 hour) TTL, then make GitHub unreachable
    path = updates._cache_path()
    data = json.loads(path.read_text())
    data["at"] -= 2 * 3600
    path.write_text(json.dumps(data))

    monkeypatch.setattr(updates.requests, "get",
                        lambda *_a, **_k: (_ for _ in ()).throw(
                            OSError("still offline")))
    result = updates.check("0.9.1")
    assert result["ok"] is True
    assert result["stale"] is True
    assert result["latest"] == "9.9.9"
    assert "still offline" in result["error"]
    assert "available" in updates.summary(result)


def test_cached_result_never_hits_the_network(monkeypatch):
    assert updates.cached_result() is None
    use_release(monkeypatch)
    updates.check("0.9.1")
    cached = updates.cached_result()
    assert cached and cached["latest"] == "9.9.9"
    assert cached["cached"] is True


def test_cache_survives_a_corrupt_file(monkeypatch):
    path = updates._cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json")
    calls = use_release(monkeypatch)
    assert updates.check("0.9.1")["ok"] is True
    assert calls


def test_summary_wording():
    base = {"current": "0.9.1", "enabled": True, "ok": True}
    assert "up to date" in updates.summary(
        {**base, "update_available": False})
    assert "9.9.9 is available" in updates.summary(
        {**base, "update_available": True, "latest": "9.9.9"})
    assert updates.summary(
        {**base, "enabled": False}) == "Update checks are disabled."


def test_cached_answer_is_rebased_on_the_running_version(monkeypatch):
    use_release(monkeypatch)
    assert updates.check("0.9.1")["update_available"] is True
    later = updates.check("9.9.9")
    assert later["cached"] is True
    assert later["current"] == "9.9.9"
    assert later["update_available"] is False
    cached = updates.cached_result("9.9.9")
    assert cached["update_available"] is False
