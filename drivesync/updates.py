"""Best-effort check for a newer GitHub release.

The check is deliberately simple and disposable: one request to the public
GitHub releases API, a small cache in the data directory, and a version
comparison that never raises.  Everything degrades to "unknown" when the
network, GitHub or a proxy is unavailable, so no part of the app depends on
it.  Set ``update_check_enabled=false`` in config.json (or
``DRIVE_SYNC_NO_UPDATE_CHECK=1``) to silence it entirely.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import __version__
from .config import app_dir, load_config

REPO = "MycoPixel/DriveSync"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
CACHE_NAME = "update-check.json"
CACHE_ERROR_TTL = 10 * 60          # retry a failed check after 10 minutes
REQUEST_TIMEOUT = 5.0
DISABLE_ENV = "DRIVE_SYNC_NO_UPDATE_CHECK"

_VERSION_RE = re.compile(r"^\s*v?(\d+(?:\.\d+)*)", re.IGNORECASE)


def parse_version(text):
    """``v0.9.2`` -> ``(0, 9, 2)``; returns ``()`` for junk."""
    match = _VERSION_RE.match(str(text or ""))
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def version_tuple(text, width=4):
    """Pad so ``1.2`` and ``1.2.0`` compare equal."""
    parts = parse_version(text)
    if not parts:
        return ()
    return parts + (0,) * max(0, width - len(parts))


def is_newer(latest, current):
    latest_t = version_tuple(latest)
    current_t = version_tuple(current)
    if not latest_t or not current_t:
        return False
    return latest_t > current_t


def _cache_path():
    return Path(app_dir()) / CACHE_NAME


def _read_cache():
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("result"), dict):
        return None
    try:
        float(data.get("at") or 0)
    except (TypeError, ValueError):
        return None
    return data


def _write_cache(result):
    path = _cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"at": time.time(), "result": result},
                                  indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    except OSError:
        pass


def _disabled(current, reason):
    return {
        "ok": True,
        "enabled": False,
        "current": current,
        "latest": None,
        "update_available": False,
        "url": RELEASES_URL,
        "name": None,
        "published_at": None,
        "notes": "",
        "checked_at": 0,
        "cached": False,
        "stale": False,
        "assets": [],
        "error": None,
        "reason": reason,
    }


def _fetch(current):
    response = requests.get(
        API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"DriveSync/{current} (+https://github.com/{REPO})",
        },
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("GitHub returned an unexpected response")
    tag = str(payload.get("tag_name") or "").strip()
    latest = tag.lstrip("vV") or str(payload.get("name") or "").strip()
    if not parse_version(latest):
        raise ValueError("GitHub did not report a usable release version")
    assets = []
    for item in payload.get("assets") or []:
        if not isinstance(item, dict):
            continue
        url = item.get("browser_download_url")
        if not url:
            continue
        assets.append({"name": str(item.get("name") or ""),
                       "url": str(url),
                       "size": item.get("size") or 0})
    return {
        "ok": True,
        "enabled": True,
        "current": current,
        "latest": latest,
        "update_available": is_newer(latest, current),
        "url": str(payload.get("html_url") or RELEASES_URL),
        "name": str(payload.get("name") or tag or latest),
        "published_at": payload.get("published_at"),
        "notes": str(payload.get("body") or "")[:4000],
        "checked_at": time.time(),
        "cached": False,
        "stale": False,
        "assets": assets,
        "error": None,
    }


def check(current=None, force=False, config=None):
    """Return the cached or freshly fetched release status.

    The result is a plain dict suitable for ``jsonify``: ``ok`` means the
    check itself worked (not that an update exists), ``update_available`` is
    the comparison, and ``error`` carries a human-readable failure while the
    last good result (when one exists) is still returned as stale.
    """
    current = str(current or __version__)
    cfg = config if config is not None else load_config()
    if not force and not cfg.get("update_check_enabled", True):
        return _disabled(current, "disabled in settings")
    if not force and os.environ.get(DISABLE_ENV):
        return _disabled(current, "disabled by " + DISABLE_ENV)

    now = time.time()
    cache = _read_cache()
    try:
        ttl = int(cfg.get("update_check_interval_hours", 24)) * 3600
    except (TypeError, ValueError):
        ttl = 24 * 3600
    if cache:
        cached = _rebase(cache["result"], current)
        age = now - float(cache.get("at") or 0)
        fresh_for = ttl if (cached.get("ok") and not cached.get("stale")) \
            else min(ttl, CACHE_ERROR_TTL)
        if not force and age < fresh_for:
            cached["cached"] = True
            return cached

    try:
        result = _fetch(current)
    except Exception as exc:                  # network, TLS, rate limit, …
        # A stale answer is still useful: show the last release we saw and
        # keep the failure visible instead of pretending the check is fresh.
        if cache and cache["result"].get("ok"):
            result = _rebase(cache["result"], current)
            result.update(cached=True, stale=True,
                          error=f"{exc.__class__.__name__}: {exc}")
        else:
            result = {
                "ok": False,
                "enabled": True,
                "current": current,
                "latest": None,
                "update_available": False,
                "url": RELEASES_URL,
                "name": None,
                "published_at": None,
                "notes": "",
                "checked_at": time.time(),
                "cached": False,
                "stale": False,
                "assets": [],
                "error": f"{exc.__class__.__name__}: {exc}",
            }
    _write_cache(result)
    return result


def _rebase(result, current):
    """Apply the running version to a cached answer (it may have changed)."""
    result = dict(result)
    result["current"] = current
    if result.get("latest"):
        result["update_available"] = is_newer(result["latest"], current)
    return result


def cached_result(current=None, config=None):
    """Return the last check without touching the network, or ``None``.

    Used by the desktop about page: launching the app should not wait on
    GitHub, but an existing cache still shows the last known status. The
    check button calls :func:`check` for a fresh answer.
    """
    cfg = config if config is not None else load_config()
    if not cfg.get("update_check_enabled", True):
        return None
    if os.environ.get(DISABLE_ENV):
        return None
    cache = _read_cache()
    if not cache:
        return None
    result = _rebase(cache["result"], str(current or __version__))
    result["cached"] = True
    return result


def summary(result):
    """One short human-readable line for the CLI and desktop About page."""
    if result.get("ok") is False:
        return "Could not check for updates: " + str(
            result.get("error") or "unknown error")
    if not result.get("enabled", True):
        return "Update checks are disabled."
    if result.get("update_available"):
        line = (f"DriveSync {result.get('latest')} is available "
                f"(you have {result.get('current')}).")
    else:
        line = f"DriveSync {result.get('current')} is up to date."
    if result.get("error"):
        line += (" Last check failed: "
                 + str(result.get("error")))
    return line


def checked_at_text(result):
    stamp = result.get("checked_at")
    if not stamp:
        return ""
    try:
        return datetime.fromtimestamp(float(stamp), timezone.utc) \
            .astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return ""
