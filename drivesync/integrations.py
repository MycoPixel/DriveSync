"""Tiny file-manager integrations: sync a folder from the context menu.

Nautilus/GNOME Files runs scripts dropped into
``~/.local/share/nautilus/scripts``; Dolphin reads service menus from
``~/.local/share/kio/servicemenus``.  Both entries call the same
``drivesync sync --path`` command, so there is one sync path to maintain.
"""

import os
import stat
from pathlib import Path

NAUTILUS_NAME = "DriveSync - Sync now"
DOLPHIN_NAME = "drivesync-sync.desktop"

NAUTILUS_SCRIPT = """#!/bin/sh
# DriveSync: sync the pair containing the selected folder/file, now.
# Installed by `drivesync integrations`.
for item in "$@"; do
    if [ -d "$item" ]; then
        dir="$item"
    else
        dir=$(dirname "$item")
    fi
    drivesync sync --path "$dir"
done
"""

DOLPHIN_MENU = """[Desktop Entry]
Type=Service
ServiceTypes=KonqPopupMenu/Plugin
MimeType=inode/directory;
Actions=driveSync;
X-KDE-Priority=TopLevel
Icon=drivesync

[Desktop Action driveSync]
Name=Sync with DriveSync
Icon=drivesync
Exec=drivesync sync --path %f
"""


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME")
                or (Path.home() / ".local" / "share"))


def targets():
    data = data_home()
    return {
        "nautilus": data / "nautilus" / "scripts" / NAUTILUS_NAME,
        "dolphin": data / "kio" / "servicemenus" / DOLPHIN_NAME,
    }


def install():
    """Write both entries; returns the list of paths written."""
    written = []
    for kind, path in targets().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        text = NAUTILUS_SCRIPT if kind == "nautilus" else DOLPHIN_MENU
        path.write_text(text, encoding="utf-8")
        if kind == "nautilus":
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP
                       | stat.S_IXOTH)
        written.append(str(path))
    return written


def remove():
    """Delete the entries this module installs; returns paths removed."""
    removed = []
    for path in targets().values():
        try:
            path.unlink()
            removed.append(str(path))
        except FileNotFoundError:
            pass
    return removed
