"""Battery and desktop-idle awareness (best effort, never fatal).

The worker uses this to defer automatic passes on battery (or throttle
them) and, optionally, to sync only while the desktop is idle.  Every
probe returns ``None`` when the platform does not expose the answer, so a
headless server behaves exactly as before.
"""

import glob
import os
import shutil
import subprocess
import time

_CACHE = {"battery": None, "source": "", "at": 0.0}
_IDLE = {"value": None, "at": 0.0}
_TTL = 30.0
_IDLE_TTL = 5.0


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _detect_battery():
    """(on_battery, source) — True/False, or None when unknown."""
    env = os.environ.get("DRIVE_SYNC_ON_BATTERY", "").strip().lower()
    if env in ("yes", "true", "1"):
        return True, "env"
    if env in ("no", "false", "0"):
        return False, "env"
    supplies = glob.glob("/sys/class/power_supply/*")
    for path in supplies:
        kind = _read(os.path.join(path, "type")).lower()
        if kind not in ("battery", "mains", "usb"):
            continue
        status = _read(os.path.join(path, "status")).lower()
        if kind == "battery" and status:
            return status == "discharging", path
        if kind in ("mains", "usb") and status:
            # A present, online mains adapter means we are plugged in.
            online = _read(os.path.join(path, "online"))
            if online == "1":
                return False, path
    return None, ""


def on_battery(max_age=_TTL):
    """(on_battery, source); cached briefly like netstate."""
    now = time.monotonic()
    if _CACHE["at"] and (now - _CACHE["at"]) < max_age:
        return _CACHE["battery"], _CACHE["source"]
    value, source = _detect_battery()
    _CACHE.update(battery=value, source=source, at=now)
    return value, source


def idle_seconds(max_age=_IDLE_TTL):
    """Seconds since the last user input, or None when unavailable.

    Tries xprintidle (X11), then loginctl's IdleHint/IdleSinceHint, then
    falls back to unknown rather than guessing. Cached briefly because the
    worker resolves the effective bandwidth once per pair.
    """
    now = time.monotonic()
    if _IDLE["at"] and (now - _IDLE["at"]) < max_age:
        return _IDLE["value"]
    value = _detect_idle()
    _IDLE.update(value=value, at=now)
    return value


def _detect_idle():
    exe = shutil.which("xprintidle")
    if exe and os.environ.get("DISPLAY"):
        try:
            out = subprocess.run([exe], capture_output=True, text=True,
                                 timeout=2)
            if out.returncode == 0 and out.stdout.strip().isdigit():
                return int(out.stdout.strip()) / 1000.0
        except Exception:
            pass
    if shutil.which("loginctl"):
        session = os.environ.get("XDG_SESSION_ID", "")
        cmd = ["loginctl", "show-session", session or "self",
               "-p", "IdleHint", "-p", "IdleSinceHint"]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True,
                                 timeout=2)
            text = out.stdout or ""
            if "IdleHint=yes" in text:
                for line in text.splitlines():
                    if line.startswith("IdleSinceHint="):
                        stamp = line.split("=", 1)[1].strip()
                        if stamp.isdigit():
                            return max(0.0, time.time() - int(stamp) / 1e6)
                return 0.0
        except Exception:
            pass
    return None


def clear_cache():
    _CACHE.update(battery=None, source="", at=0.0)
    _IDLE.update(value=None, at=0.0)
