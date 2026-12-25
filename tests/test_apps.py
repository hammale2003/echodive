"""The list of installed apps, which is asked for many times in one sentence."""

import os
import types

import pytest

from echodive.mac import apps


@pytest.fixture
def disk(tmp_path, monkeypatch):
    """A folder with one app, a clock, and how often the apps were read."""
    clock, reads, read = [100.0], [], apps._read
    monkeypatch.setattr(apps, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(apps, "_read", lambda folders, codes: reads.append(1) or read(folders, codes))
    monkeypatch.setattr(apps, "_kept", {})
    (tmp_path / "Notes.app").mkdir()
    return types.SimpleNamespace(folder=tmp_path, clock=clock, reads=reads)


def test_the_apps_are_read_once(disk):
    for _ in range(20):
        assert apps.installed([disk.folder]) == {"Finder": "Finder", "Notes": "Notes"}
        disk.clock[0] += 1
    assert len(disk.reads) == 1


def test_a_new_app_is_noticed_after_a_moment(disk):
    folders = [disk.folder, disk.folder / "Nothing here"]
    apps.installed(folders)
    (disk.folder / "Slack.app").mkdir()
    os.utime(disk.folder, (1, 1))  # two changes within one tick of the disk's clock would look like one
    disk.clock[0] += apps.LOOK_AGAIN - 1
    assert "Slack" not in apps.installed(folders)
    disk.clock[0] += 1
    assert "Slack" in apps.installed(folders) and len(disk.reads) == 2
    (disk.folder / "Slack.app").rmdir()
    os.utime(disk.folder, (2, 2))
    disk.clock[0] += apps.LOOK_AGAIN
    assert "Slack" not in apps.installed(folders)


def test_other_folders_and_languages_are_kept_apart(disk):
    assert "Notes" in apps.installed([disk.folder], ["en"]) and "Notes" not in apps.installed([], ["en"])
    apps.installed([disk.folder], ["fr"])
    assert len(disk.reads) == 3


def test_a_name_is_looked_up_in_the_same_list(disk, monkeypatch):
    monkeypatch.setattr(apps.installed, "__defaults__", ([disk.folder], None))
    assert apps.named("note") == "Notes" and apps.named("note", exact=True) is None and apps.named("Slack") is None
    assert len(disk.reads) == 1


def test_macos_says_which_apps_are_browsers(monkeypatch):
    kit = pytest.importorskip("AppKit")

    class Running:
        @staticmethod
        def runningApplicationWithProcessIdentifier_(pid):
            name = {1: "com.apple.Safari", 2: "com.apple.Notes"}.get(pid)
            return name and types.SimpleNamespace(bundleIdentifier=lambda: name)

    monkeypatch.setattr(kit, "NSRunningApplication", Running)
    assert "com.apple.Safari" in apps._browsers()  # asked from the real macOS
    assert apps.is_browser(1) and not apps.is_browser(2) and not apps.is_browser(3) and not apps.is_browser(None)
