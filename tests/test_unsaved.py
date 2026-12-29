"""Save, Undo and Revert mean the same for every kind of change, on every tab."""

import random

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QLineEdit,
    QMessageBox,
    QPushButton,
)
from unsaved import Changes, check, on_disk, state, wander

from wf2_servergui.core import presets

NAMES = sorted(name.removeprefix("do_") for name in dir(Changes) if name.startswith("do_"))


@pytest.fixture
def ready(window, editing, save_dir, monkeypatch):
    button = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "question", lambda *_: button.Discard)
    return Changes(window, save_dir, monkeypatch)


@pytest.mark.parametrize("name", NAMES)
def test_each_change(window, ready, save_dir, name):
    check(window, 0)
    for end in ("undo", "revert", "save"):
        ready.all[name]()
        changed = state(window)
        assert changed
        check(window, 1)
        wander(window, random.Random(name))
        check(window, 1)
        if end == "undo":
            window.foot.undo_button.click()
        elif end == "revert":
            ready.press(window.foot.revert_button)
        elif window.foot.save_button.isEnabled():
            ready.press(window.foot.save_button)
            on_disk(window, save_dir)
        else:
            assert name == "cup_new" and "no races" in window.foot.changes.text()
            break
        assert not state(window)
        check(window, 0)


def there_and_back(widget):
    """Change it as a user does, and then back to what it was."""
    if isinstance(widget, QComboBox):
        now = widget.currentIndex()
        widget.setCurrentIndex((now + 1) % widget.count())
        widget.setCurrentIndex(now)
    elif isinstance(widget, QAbstractSpinBox):
        up = widget.value() < widget.maximum()
        (widget.stepUp if up else widget.stepDown)()
        (widget.stepDown if up else widget.stepUp)()
    elif isinstance(widget, QLineEdit):
        widget.end(False)
        QTest.keyClicks(widget, "7")
        QTest.keyClick(widget, Qt.Key.Key_Backspace)
    else:
        widget.click()
        widget.click()


@pytest.mark.parametrize("place", ["server", "race", "races", "cup", "settings"])
def test_a_change_and_back_is_none(window, ready, place):
    for row in (1, 2):
        flags = "disable class d | disable tuning | disable class b"
        ready.events.open("default_loop").set(row, "flags", flags)
    ready.events.edited()
    window.foot.save_button.click()
    if place == "races":
        ready.races(1, 2)  # from Mixed there is no way back but Undo
        root = ready.loops.editor
    elif place == "race":
        root = ready.races(1)
    elif place == "cup":
        root = ready.cup()
    else:
        root = getattr(window, f"{place}")
        window.tabs.setCurrentWidget(getattr(window, f"{place}_page"))
    QApplication.processEvents()
    found = [
        widget
        for kind in (QComboBox, QAbstractSpinBox, QCheckBox, QLineEdit, QPushButton)
        for widget in root.findChildren(kind)
        if widget.isVisibleTo(root) and widget.isEnabled()
        and not isinstance(widget.parent(), QAbstractSpinBox)
        and (kind is not QPushButton or widget.objectName() == "choice")
    ]
    assert found
    for widget in found:
        there_and_back(widget)
        assert not window.dirty, f"{type(widget).__name__} {widget.accessibleName()}"
        check(window)


def test_flipping_a_preset_and_back_is_no_change(window, ready):
    editor = ready.races(1)
    mine = editor.preset()
    presets.save("race", "Mine", mine)
    presets.save("race", "New", {**mine, "laps": 9, "cars_allowed": ("only", {"car01"})})
    for name in ("New", "Mine"):
        editor.presets.use(name, presets.read("race")[name])
        assert window.dirty == (name == "New")
    assert not window.foot.revert_button.isEnabled() and not window.foot.save_button.isEnabled()
    window.foot.undo_button.click()  # one step back is still the other preset
    assert window.dirty and editor.numbers["laps"].value() == 9
    window.foot.undo_button.click()
    assert not window.dirty and not window.history.steps


def test_no_common_race_type_is_grey(window, editing):
    page = editing.loops_page
    tracks = {len(track.modes) and track.modes: track.id for track in editing.tracks}
    for row, track in enumerate(list(tracks.values())[:2]):
        page.loop().set(row, "track", track)
    page.select_races([0, 1], 0)
    assert not page.editor.modes()
    assert not page.editor.mode.isEnabled() and "in common" in page.editor.mode_field.toolTip()
    page.table.selectRow(0)
    assert page.editor.mode.isEnabled() and not page.editor.mode_field.toolTip()


def test_a_cup_without_any_event_loop_to_choose_is_grey(window, editing):
    editing.cups_page.new_cup()
    editor = editing.cups_page.editor
    assert editor.loop.isEnabled()
    editor.load(editing.cups, 0, {})
    assert not editor.loop.isEnabled() and "No event loops" in editor.loop.toolTip()
