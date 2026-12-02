"""User-defined pre/post sync hooks.

A hook is a shell command from config.json (``pre_sync_hook`` /
``post_sync_hook``).  It runs once per sync pass, outside the per-pair
loop, with the app directory as cwd.  Hooks are deliberately opt-in and
never enabled by default: they can do anything the user can, so the
documentation treats them like a crontab entry.
"""

import os
import subprocess

from .config import app_dir


def run(command, timeout=60, name="hook"):
    """Run one hook; never raises. Returns a small result dict.

    Output is captured and truncated so a chatty command cannot flood the
    activity log or the caller's terminal.
    """
    command = (command or "").strip()
    if not command:
        return {"name": name, "ran": False, "ok": True, "returncode": 0,
                "stdout": "", "stderr": "", "timed_out": False}
    env = dict(os.environ)
    env.setdefault("DRIVESYNC_HOOK", name)
    cwd = app_dir()
    try:
        cwd.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        cwd = None
    try:
        proc = subprocess.run(
            command, shell=True, cwd=str(cwd) if cwd else None, env=env,
            capture_output=True, text=True, timeout=max(1, int(timeout)))
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return {"name": name, "ran": True, "ok": False, "returncode": None,
                "stdout": out[-2000:], "stderr": err[-2000:],
                "timed_out": True}
    except OSError as exc:
        return {"name": name, "ran": True, "ok": False, "returncode": None,
                "stdout": "", "stderr": str(exc), "timed_out": False}
    return {"name": name, "ran": True, "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[-2000:],
            "stderr": (proc.stderr or "")[-2000:], "timed_out": False}
