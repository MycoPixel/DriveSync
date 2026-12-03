# RPM spec for DriveSync.
#
# Build on any RPM-based machine (Fedora, RHEL, openSUSE):
#   ./packaging/build-rpm.sh          -> ~/rpmbuild/RPMS/noarch/drivesync-<ver>-1.noarch.rpm
#
# The package mirrors the .deb layout: python code in a private directory,
# launcher in /usr/bin, menu launcher, icon and a systemd user unit.
Name:           drivesync
Version:        0.10.0
# No distro release suffix: this is a noarch, pure-python package and a
# host-specific tag made the artifact name differ per build machine for no
# benefit. Keep release/name stable everywhere.
Release:        1
Summary:        Google Drive sync client for Linux desktops

License:        MIT
URL:            https://github.com/MycoPixel/DriveSync
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3
Requires:       python3 >= 3.10
Requires:       python3-flask >= 2.2
Requires:       python3-requests >= 2.28
# native desktop UI ('drivesync gui', also the menu launcher target)
Requires:       python3-gobject
# Gtk 3 typelib needed by PyGObject (python3-gobject does not pull it on
# every rpm distro, and pip cannot provide it)
Requires:       gtk3
# optional tray icon support (pystray + pillow drive the icon;
# ayatana-appindicator is the backend it talks to on GNOME/KDE)
Recommends:     python3-pystray
Recommends:     libayatana-appindicator-gtk3
Recommends:     python3-pillow
# instant local-change sync (watch.py degrades to polling without it)
Recommends:     python3-watchdog
# optional read-only FUSE mount ('drivesync mount')
Recommends:     python3-fusepy
# desktop notifications for conflicts/errors while the window is hidden
Recommends:     libnotify

# Application code goes under /usr/lib/drivesync, NOT the build host's
# site-packages. A noarch RPM would bake the build machine's Python minor
# version into a site-packages path: CI builds in fedora:latest (Python
# 3.15), so the published asset installed the code under
# /usr/lib/python3.15/site-packages — a path a Fedora/Ultramarine host
# running Python 3.14 never searches. 'import drivesync' then failed and
# the launcher died with ModuleNotFoundError ("the app does not start").
# This is a Python-version independent vendor dir (the code is pure
# Python): the package lives in %{appdir}/drivesync and the /usr/bin
# launcher below puts %{appdir} (the PARENT) on sys.path. Keep in sync.
%global appdir %{_prefix}/lib/drivesync
%global pkgdir %{appdir}/drivesync
# some minimal build environments lack systemd-rpm-macros too
%{!?_userunitdir:%global _userunitdir /usr/lib/systemd/user}

# changelog date generated at build time so the weekday always matches
# (rpmbuild rejects changelog entries whose weekday != actual date).
# NOTE the doubled percent escapes below: rpm macro-expands the shell
# command before running it, so a bare percent sequence there is read as
# an rpm macro — and undefined ones simply vanish. That is exactly what
# once produced "Wed Nov  2026" and the 'bad date in changelog' error.
# Doubled percent reaches the shell as one literal percent, so date(1)
# gets its own format string back.
%global chlogdate %(date "+%%a %%b %%d %%Y")

%description
Two-way sync between local folders and Google Drive (upload-only and
download-only modes included), with a local web dashboard, a background
worker and an optional system tray icon.

Google Docs/Sheets/Slides/Drawings are exported as docx/xlsx/pptx/png files
that desktop apps can open; edits made on either side sync back. Tokens stay
on the machine and talk to Google directly.

%prep
%setup -q

%build
# pure-python app: nothing to compile

%install
mkdir -p %{buildroot}%{pkgdir} \
         %{buildroot}%{_bindir} \
         %{buildroot}%{_datadir}/applications \
         %{buildroot}%{_datadir}/metainfo \
         %{buildroot}%{_datadir}/icons/hicolor/scalable/apps \
         %{buildroot}%{_datadir}/icons/hicolor/256x256/apps \
         %{buildroot}%{_datadir}/kio/servicemenus \
         %{buildroot}%{_userunitdir} \
         %{buildroot}%{_docdir}/%{name}
cp -r drivesync/* %{buildroot}%{pkgdir}/
find %{buildroot}%{pkgdir} -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true

cat > %{buildroot}%{_bindir}/drivesync <<EOF
#!/usr/bin/python3
import sys
sys.path.insert(0, "%{appdir}")
from drivesync.cli import main

if __name__ == "__main__":
    sys.exit(main())
EOF
chmod 755 %{buildroot}%{_bindir}/drivesync

sed "s|__BIN__|/usr/bin|g; s|__ICON__|drivesync|g" drivesync.desktop \
    > %{buildroot}%{_datadir}/applications/drivesync.desktop
cp drivesync/static/mark.svg \
   %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/drivesync.svg
cp drivesync/static/mark.png \
   %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/drivesync.png

# AppStream metadata: what Discover / GNOME Software show about the app
cp drivesync.metainfo.xml \
   %{buildroot}%{_datadir}/metainfo/drivesync.metainfo.xml

# Dolphin/KDE right-click menu (sync a folder / add it as a pair)
install -m 644 packaging/kde/drivesync-servicemenu.desktop \
   %{buildroot}%{_datadir}/kio/servicemenus/drivesync-servicemenu.desktop

cat > %{buildroot}%{_userunitdir}/drivesync.service <<'EOF'
[Unit]
Description=DriveSync — Google Drive sync client (background worker + dashboard)
After=network-online.target

[Service]
ExecStart=/usr/bin/drivesync serve
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ProtectHome=off
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
RestrictSUIDSGID=yes
LockPersonality=yes
PrivateDevices=yes
ProtectClock=yes
ProtectHostname=yes
ProtectKernelLogs=yes
RestrictNamespaces=yes
RestrictRealtime=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
UMask=0077
TimeoutStopSec=30

[Install]
WantedBy=default.target
EOF

# README/LICENSE are packaged via the %doc lines below (rpmbuild copies
# them from the source tree into %_docdir itself)

# refresh the caches Discover/GNOME Software read so the menu entry, icon
# and app metadata appear right after install (best-effort)
%post
/usr/bin/update-desktop-database >/dev/null 2>&1 || :
/usr/bin/gtk-update-icon-cache -fqt %{_datadir}/icons/hicolor >/dev/null 2>&1 || :

%postun
/usr/bin/update-desktop-database >/dev/null 2>&1 || :
/usr/bin/gtk-update-icon-cache -fqt %{_datadir}/icons/hicolor >/dev/null 2>&1 || :

%files
%doc README.md LICENSE CHANGELOG.md
%{_bindir}/drivesync
%{appdir}
%{_datadir}/applications/drivesync.desktop
%{_datadir}/metainfo/drivesync.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/drivesync.svg
%{_datadir}/icons/hicolor/256x256/apps/drivesync.png
%{_datadir}/kio/servicemenus/drivesync-servicemenu.desktop
%{_userunitdir}/drivesync.service

%changelog
* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.10.0-1
- Update checking against GitHub Releases: `drivesync update`, dashboard
  About card and desktop About button, cached and opt-out
- OAuth client credentials survive updates: private credentials.json backup
  and restoration from an authorized account's token

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.9.1-1
- Fix the desktop theme sheet being rejected by GTK 3 (multi-position
  gradient in the accent swatch), which left themes and accents unstyled
- Clear the system theme's background-image on buttons, tabs, switches,
  entries, headers and selected rows so the palette and accent show

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.9.0-1
- Sixteen themes and a generated theme sheet, liquid-glass styles with Off/
  Soft/Strong intensity, custom and desktop-derived accents
- Desktop Recovery tab (holds, local trash, versions, Drive trash, history)
  and conflict comparison with a hand-merge editor
- Command palette (Ctrl/⌘ K), tray Recovery entry and dashboard deep links
- Optional pre/post sync hooks, battery and idle-aware automatic passes and
  a Drive quota pre-flight in the preview
- Nautilus and Dolphin "Sync with DriveSync" context actions and an
  installable PWA shell

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.8.0-1
- Read-only mode is enforced by the sync engine; graceful SIGTERM shutdown
  and WAL checkpoint
- Keyring lifecycle (migrate back, forget, per-profile namespace), bounded
  pair-undo snapshots and daily activity-log pruning
- Rotating redacted logs and `drivesync doctor --bundle` diagnostics
- Hardened watcher defaults, type-checked API fields and token-rotation
  reload in the dashboard
- Desktop sign-in can be cancelled and Google revocation no longer blocks
  the window
- Python 3.10 minimum, CycloneDX SBOM, weekly dependency audit, AppStream
  metadata in the AppImage and further systemd sandboxing

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.7.0-1
- Dashboard: random per-server API token, cancellable async sign-in,
  OAuth client test, account revocation on removal and pair-removal undo
- Read-only Drive mode (drive_scope=readonly) and optional OS-keyring
  storage for OAuth tokens
- Sync pairs are shown as cards with live progress and per-pair actions;
  in-app confirmation dialogs, friendly errors and undo actions
- The desktop app now watches local folders and shares appearance settings
  (theme, accent, language) with the web dashboard
- Sandboxed systemd user unit, dependency lockfile, wider linting,
  package install smoke tests and signed release provenance

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.6.1-1
- RPM: install the app into a Python-version independent /usr/lib/drivesync
  vendor dir. A noarch package built in CI (fedora:latest, Python 3.15) put
  the code under /usr/lib/python3.15/site-packages, which a host on Python
  3.14 never searches — /usr/bin/drivesync died with ModuleNotFoundError
  and the app "did not start"
- AppImage: fix the payload layout that made every command fail with
  "No module named drivesync"; 'gui' now runs on the host's PyGObject/
  GTK 3 when available, and the desktop entry opens the native window
  instead of the dashboard

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.6.0-1
- Shared Drives: browse organizational drives as folder roots in the
  dashboard, GTK app and pair picker (list_drives + supportsAllDrives on
  every Files call, including mutations)
- Portable settings: 'drivesync config export/import' moves preferences
  and pair definitions between machines, never OAuth tokens or secrets
- Security: 'drivesync audit [--fix]', traversal-safe path joins for
  recovery/conflicts, private SQLite WAL/SHM modes, SECURITY.md
- Release pipeline builds and publishes deb, rpm, AppImage and Flatpak
  with SHA-256 checksums
- Optional read-only FUSE mount: 'drivesync mount <dir>'
- Dolphin/KDE context menu: sync a folder now or add it as a pair

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.5.1-1
- Drive-tab downloads show live progress: spinner + per-file strip in the
  tab, headerbar mirror, and a persistent result summary; folder downloads
  stream per-file counts as the tree downloads (engine progress callback)
- A second download now runs concurrently instead of being silently
  swallowed until the app was restarted
- Selected rows are highlighted on every system theme (Material-3 tonal
  fill for treeview.view:selected) plus a Select all button
- Fixed the RPM build itself: a stale hardcoded Version tag pointed %prep
  at the old tarball and an unescaped date macro produced 'bad date in
  %changelog'

* %{chlogdate} MycoPixel (DriveSync contributors) <drivesync@localhost> - 0.5.0-1
- On-demand downloads: the GUI Drive tab lists your whole Drive and
  downloads any file or folder to a picked destination — no sync pair,
  no mount (Google Docs exported with the configured format)
- Selective sync per pair: Subfolders… dialog / 'pairs add --include' /
  'pairs set include_patterns=' restrict a pair to chosen subfolders;
  narrowing a scope deletes nothing, widening downloads on the next pass
- Dashboard API: GET /api/drive/<account>/children (files AND folders)
- Fixed: desktop app always opened on the Setup tab (GTK >= 3.24.49
  ignores set_current_page pre-show); startup page now applied post-show
- Fixed: launch failures print, log to gui-crash.log and show a dialog
  instead of dying silently; hand-edited config values cannot crash the
  window; the Drive tab loads lazily with inline listing errors

* %{chlogdate} DriveSync contributors <drivesync@localhost> - 0.4.0-1
- Instant local-change sync: inotify watcher (watchdog, optional) pokes
  the worker so local edits push in ~1s instead of the scan interval
- Desktop notifications for new conflicts/errors while the GUI is hidden
- 'drivesync sync --full' re-lists Drive and rehashes local files
- Bandwidth cap (bandwidth_limit_kb) and daily sync window (active_from/to)
- doctor reports watchdog/libnotify availability

* %{chlogdate} DriveSync contributors <drivesync@localhost> - 0.3.0-1
- Friendlier CLI: bare 'drivesync' shows next steps; config/pairs validate
  input with actionable errors; 'sync' guides first-time users
- serve: port-busy hint (detects the running systemd instance) and --open
- Activity log auto-prune (30 days / 5k rows) when the worker starts
- CHANGELOG.md shipped in the packages

* %{chlogdate} DriveSync contributors <drivesync@localhost> - 0.2.4-1
- Fixed 'drivesync gui' startup crash (activity hidden column type)
- AppStream metainfo + icon/desktop-db cache refresh on (un)install:
  Discover/GNOME Software now show developer, release notes and the icon

* %{chlogdate} DriveSync contributors <drivesync@localhost> - 0.2.3-1
- GUI Activity tab: newest-first list that keeps scroll/selection across
  refreshes, filter by action/level/time frame, sort toggle, clear-log

* %{chlogdate} DriveSync contributors <drivesync@localhost> - 0.2.2-1
- GUI: Browse Drive… folder picker in the Add-folder dialog (My Drive,
  Shared with me, shortcut resolution — same flow as the dashboard)

* %{chlogdate} DriveSync contributors <drivesync@localhost> - 0.2.1-1
- GUI launch crash on GTK3 CSS parsing fixed; timestamps shown in local time
- uninstall.sh mirrors install.sh; pip/deb/rpm installs handled
- Google Docs/Sheets/Slides/Drawings export to docx/xlsx/pptx/png
- Package-manager-aware tray dependency hints in install.sh
