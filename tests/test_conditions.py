"""An older release's files, a full disk, a second window, and only a keyboard."""

import io
import json
import os
import subprocess
import sys
import tarfile
from contextlib import contextmanager
from pathlib import Path

import pytest
from helpers import FIXTURE, stored
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QWidget,
)

from wf2_servergui.core import backups, files, presets, settings
from wf2_servergui.core.export import export
from wf2_servergui.ui.main_window import MainWindow

HERE = Path(__file__).parent


@pytest.fixture(params=["release", "today"])
def old_source(request, tmp_path):
    """The code of the newest release, from git. Today's is the next release: old_files.py has to
    work with it too, or this fails only when the tag is there."""
    if request.param == "today":
        return HERE.parent / "src"

    def git(*arguments):
        run = subprocess.run(["git", *arguments], cwd=HERE.parent, check=True, capture_output=True)
        return run.stdout

    try:
        tag = git("tag", "--list", "v*", "--sort=-v:refname").decode().split()[0]
        packed = git("archive", "--format=tar", tag, "src")
    except (OSError, subprocess.CalledProcessError, IndexError):
        if os.environ.get("CI"):  # there it must not go unseen
            raise
        pytest.skip("git does not have the releases here")
    with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
        archive.extractall(tmp_path / "old", filter="data")
    return tmp_path / "old/src"


# An older release

def test_files_of_the_newest_release_still_open(tmp_path, old_source):
    for name in ("server", "save"):
        (tmp_path / name).mkdir()
    (tmp_path / "server/Wreckfest2.exe").touch()
    (tmp_path / "save" / FIXTURE.name).write_bytes(FIXTURE.read_bytes())
    made = subprocess.run(
        [sys.executable, HERE / "old_files.py", tmp_path], check=True, capture_output=True,
        env={**os.environ, "PYTHONPATH": str(old_source)},
    )
    then = json.loads(made.stdout)
    now = {kind: presets.read(kind) for kind in then}
    assert json.loads(json.dumps(now, default=sorted)) == then
    window = MainWindow()
    window.timer.stop()
    assert settings.load_settings().extra_arguments == "--a 'b c'"
    assert window.bar.mode.currentIndex() == 1 and window.save_dir == tmp_path / "save"
    assert window.server.name.text() == "From the old release"
    assert window.notices.lost.isHidden() and not window.dirty
    (found,) = backups.find(window.save_dir)[FIXTURE.name]
    backups.restore(found, lambda: False)
    assert stored(window.save_dir) == json.loads(FIXTURE.read_text("utf-8"))


# A disk that takes nothing more. What was there has to stay, and nothing half may be left.

@pytest.fixture(params=["full", "locked"])
def refused(request, monkeypatch):
    """full: the system stops each write after a few bytes. locked: as on Windows, when another
    program has the file open."""
    if request.param == "locked":
        def replace(source, target):
            raise PermissionError(13, "Access is denied", str(target))

        @contextmanager
        def disk():
            with monkeypatch.context() as patch:
                patch.setattr(files.os, "replace", replace)
                yield

        return disk
    resource = pytest.importorskip("resource")
    signal = pytest.importorskip("signal")

    @contextmanager
    def disk():  # not longer than needed: pytest may write its own output to a file
        old = resource.getrlimit(resource.RLIMIT_FSIZE)
        handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (20, old[1]))
        try:
            yield
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, old)
            signal.signal(signal.SIGXFSZ, handler)

    return disk


def everything(folder):
    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def rest(tmp_path, before):
    """New files that are not whole: temporary ones, and backups unlike the file."""
    wrong = []
    for path, raw in everything(tmp_path).items():
        if path not in before and raw not in before.values():
            wrong.append(path.name)
    return wrong


def test_saving_on_a_disk_that_refuses(window, errors, save_dir, tmp_path, refused):
    window.server.name.setText("New")
    window.server.name.textEdited.emit("New")
    before = everything(tmp_path)
    with refused():
        window.foot.save_button.click()
    assert errors and window.dirty and window.server.name.text() == "New"
    assert {path: raw for path, raw in everything(tmp_path).items() if path in before} == before
    assert not rest(tmp_path, before)


def test_settings_and_presets_on_a_disk_that_refuses(tmp_path, refused):
    settings.save_settings(settings.Settings(mode="online"))
    presets.save("points", "Ten", [10])
    before = everything(tmp_path)
    with refused(), pytest.raises(OSError):
        settings.save_settings(settings.Settings())
    with refused(), pytest.raises(OSError):
        presets.save("points", "Five", [5])
    assert everything(tmp_path) == before


def test_restore_and_export_on_a_disk_that_refuses(window, save_dir, tmp_path, refused):
    window.server.name.setText("New")
    window.server.name.textEdited.emit("New")
    assert window.save()
    (backup,) = backups.find(save_dir)[FIXTURE.name]
    before = everything(tmp_path)
    with refused(), pytest.raises(OSError):
        backups.restore(backup, lambda: False)
    with refused(), pytest.raises(OSError):
        export(save_dir, tmp_path / "out.zip", False)
    after = everything(tmp_path)
    assert {path: raw for path, raw in after.items() if path in before} == before
    assert not rest(tmp_path, before)


# Two windows

def test_two_windows_do_not_overwrite_each_other(window, errors, save_dir, monkeypatch):
    other = MainWindow()
    other.timer.stop()
    found = []
    monkeypatch.setattr(other, "show_error", lambda title, text: found.append(text))
    for each, name in ((window, "First"), (other, "Second")):
        each.server.name.setText(name)
        each.server.name.textEdited.emit(name)
    window.foot.save_button.click()
    other.foot.save_button.click()
    assert not errors and found and "changed on disk" in found[0]
    data = stored(save_dir)["net server config"][0]
    assert data["name"] == "First" and other.server.name.text() == "Second"
    other.reload()
    assert other.server.name.text() == "First"


def test_two_windows_and_the_settings_of_the_app(window, tmp_path):
    other = MainWindow()
    other.timer.stop()
    window.settings.extra.setText("--first")
    window.settings.extra.textEdited.emit("--first")
    window.foot.save_button.click()
    other.bar.mode.setCurrentIndex(1)  # saved at once
    now = settings.load_settings()
    assert (now.extra_arguments, now.mode) == ("--first", "online")


# Only a keyboard

@pytest.mark.parametrize("tab", range(5))
def test_tab_reaches_everything(window, editing, cups, tab):
    kinds = (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QAbstractItemView)
    window.tabs.setCurrentIndex(tab)
    window.activateWindow()
    window.tabs.tabBar().setFocus()
    QApplication.processEvents()
    wanted = {
        each for each in window.findChildren(QWidget)
        if isinstance(each, kinds) and each.isVisible() and each.isEnabled()
        and each.objectName() != "qt_spinbox_lineedit"
        and not isinstance(each.parent(), (QAbstractItemView, QComboBox))
    }
    reached, traps = set(), set()
    for _ in range(3 * len(wanted) + 20):
        before = QApplication.focusWidget()
        QTest.keyClick(before, Qt.Key.Key_Tab)
        if QApplication.focusWidget() is before and not isinstance(before, QAbstractItemView):
            traps.add(f"Tab does not leave {type(before).__name__} {before.accessibleName()}")
        if QApplication.focusWidget() is before:
            window.focusNextChild()
        now = QApplication.focusWidget()
        reached |= {now, now.parent(), now.focusProxy()}
    left = [*traps] + [
        f"{type(each).__name__} {each.objectName()} {each.accessibleName() or each.toolTip()} "
        f"{each.text() if hasattr(each, 'text') else ''}"
        for each in wanted - reached
    ]
    assert not left, "\n".join(left)


@pytest.mark.parametrize("tab", range(5))
def test_everything_has_a_name_for_a_screen_reader(window, editing, cups, tab):
    window.tabs.setCurrentIndex(tab)
    QApplication.processEvents()
    kinds = (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QAbstractItemView)
    left = []
    for each in window.tabs.currentWidget().findChildren(QWidget):
        if not isinstance(each, kinds) or not each.isVisible():
            continue
        if isinstance(each, QHeaderView) or isinstance(each.parent(), QComboBox):
            continue
        if each.objectName() == "qt_spinbox_lineedit":
            continue
        buddy = any(label.buddy() is each for label in window.findChildren(QLabel))
        text = each.text() if isinstance(each, QAbstractButton) else ""
        if not (each.accessibleName() or buddy or text.strip("+−×⋯ ")):
            left.append(f"{type(each).__name__} {each.objectName()} {each.toolTip()} {text}")
    assert not left, "\n".join(sorted(set(left)))
