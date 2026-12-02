"""File-manager context-menu entries (Nautilus + Dolphin)."""

import os

import pytest

from drivesync import integrations


@pytest.fixture(autouse=True)
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    yield tmp_path / "data"


def test_install_writes_executable_nautilus_script_and_dolphin_menu(data_home):
    paths = integrations.install()
    assert len(paths) == 2
    nautilus = data_home / "nautilus" / "scripts" / integrations.NAUTILUS_NAME
    dolphin = data_home / "kio" / "servicemenus" / integrations.DOLPHIN_NAME
    assert nautilus.exists() and dolphin.exists()
    assert os.access(nautilus, os.X_OK)
    assert "drivesync sync --path" in nautilus.read_text()
    menu = dolphin.read_text()
    assert "ServiceTypes=KonqPopupMenu/Plugin" in menu
    assert "Exec=drivesync sync --path %f" in menu


def test_remove_deletes_only_our_entries(data_home, tmp_path):
    integrations.install()
    other = data_home / "nautilus" / "scripts" / "Someone else"
    other.write_text("keep")
    removed = integrations.remove()
    assert len(removed) == 2
    assert other.exists()
    assert integrations.remove() == []


def test_status_reports_paths(monkeypatch, capsys):
    from drivesync import cli
    cli.main(["integrations", "status"])
    out = capsys.readouterr().out
    assert "nautilus" in out and "missing" in out
