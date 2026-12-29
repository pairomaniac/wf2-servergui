import copy
import time

import pytest
from helpers import SERVER, group
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog


def bots(loop):
    return [loop.get(row, "bots") for row in range(len(loop.items))]


def undo(window):
    QTest.keyClick(QApplication.focusWidget() or window, Qt.Key.Key_Z,
                   Qt.KeyboardModifier.ControlModifier)


def test_removed_and_shuffled_races_come_back(window, editing):
    page = editing.loops_page
    before = copy.deepcopy(page.loop().data)
    assert not window.undo_button.isEnabled()
    page.table.selectRow(1)
    page.editor.remove_button.click()
    page.editor.duplicate_button.click()
    window.undo_button.click()
    window.undo_button.click()
    assert page.loop().data == before and page.table.rowCount() == 3
    assert page.selected_races() == [1] and not window.dirty
    assert not window.undo_button.isEnabled() and "undone" in window.changes.text()


def test_undo_keeps_the_selected_races(window, editing):
    page = editing.loops_page
    page.select_races([1, 2], 1)
    page.editor.numbers["laps"].setValue(9)
    window.undo_button.click()
    assert page.selected_races() == [1, 2] and page.editor.numbers["laps"].value() == 3


def test_ctrl_z_in_a_field_takes_back_what_was_typed(window, editing):
    window.tabs.setCurrentWidget(editing)
    page = editing.loops_page
    page.table.selectRow(1)
    window.activateWindow()
    laps = page.editor.numbers["laps"]
    laps.setFocus()
    if QApplication.focusWidget() is not laps:
        pytest.skip("no window gets the focus here")
    laps.selectAll()
    QTest.keyClicks(laps, "12")
    assert page.loop().get(1, "laps") == 12 and len(window.history.steps) == 1
    page.table.setFocus()
    page.table.selectRow(2)
    laps.setFocus()
    laps.selectAll()
    QTest.keyClicks(laps, "7")
    assert len(window.history.steps) == 2
    undo(window)
    assert page.loop().get(2, "laps") == 3 and page.loop().get(1, "laps") == 12
    undo(window)
    assert page.loop().get(1, "laps") == 3 and page.selected_races() == [1]
    assert not window.dirty


def test_undo_goes_to_the_tab_and_the_entry(window, editing):
    window.server.write("net", "server name", "Other")
    window.server.load(window.config)
    editing.cups_page.new_cup()
    loops = editing.cups_page.editor.loop
    loops.setCurrentIndex(loops.findData("default_loop.becl"))
    editing.cups_page.editor.points_button.menu_of_presets.use("Few", [5, 3, 1])
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    window.tabs.setCurrentWidget(window.log)
    window.undo_button.click()
    assert window.tabs.currentWidget() is editing and editing.page is editing.cups_page
    assert "the cups" in window.changes.text()
    window.undo_button.click()
    window.undo_button.click()
    assert not group(window, 1) and not editing.cups.changed
    window.undo_button.click()
    assert window.tabs.currentWidget() is window.server_page and not window.dirty


def test_undo_of_new_cups_takes_their_event_loops(window, editing, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: ("Finals", True))
    page = editing.loops_page
    page.restructured(0, 2)
    page.editor.cup_button.click()
    assert "Finals" in editing.loop_items and len(editing.cups.items) == 1
    window.undo_button.click()
    assert "Finals" not in editing.loops and "Finals" not in editing.loop_items
    assert not editing.cups.items and not window.dirty and not window.history.steps
    page.editor.cup_button.click()  # the name is free again
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    page.restructured(0, 2)
    page.editor.cup_button.click()
    assert "Finals" in editing.loop_items


def test_the_choice_of_an_event_loop_can_be_undone(window, editing):
    editing.tree.setCurrentItem(editing.loop_items["other"])
    editing.loops_page.use_button.click()
    window.undo_button.click()
    assert editing.active_loop() == "default_loop" and not window.dirty
    assert window.tabs.currentWidget() is editing


def test_a_role_can_be_undone(window, editing):
    window.roles.role_id.setText("76561200000000009")
    rows = window.roles.roles.rowCount()
    window.roles.role_add.click()
    assert window.roles.roles.rowCount() == rows + 1
    window.undo_button.click()
    assert window.roles.roles.rowCount() == rows and not window.dirty


def test_nothing_to_undo_after_a_save_or_while_the_server_starts(window, editing):
    page = editing.loops_page
    page.editor.numbers["laps"].setValue(9)
    window.starting_since = time.monotonic()
    window.refresh()
    assert not window.undo_button.isEnabled()
    window.starting_since = None
    window.refresh()
    assert window.undo_button.isEnabled()
    window.save_button.click()
    assert not window.undo_button.isEnabled() and page.loop().get(0, "laps") == 9


def test_event_loops_can_be_undone_while_the_server_runs(window, editing, processes):
    processes.append((5, [SERVER]))
    window.poll()
    page = editing.loops_page
    page.editor.numbers["bots"].setValue(2)
    window.undo_button.click()
    assert bots(page.loop()) == [8, 8, 8]
