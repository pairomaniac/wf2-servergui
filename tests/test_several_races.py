"""Several races at once: move them, and add them to another event loop."""

import json

import pytest
from helpers import drag, order, press
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from wf2_servergui.core.events import EventLoop

TRACKS = ["track01_1", "track02_1", "track03_1"]


@pytest.fixture
def five(window, editing):
    """The page of an event loop of five races, that are told apart by their laps."""
    loop = editing.open("default_loop")
    for _ in range(2):
        loop.duplicate(2)
    for row in range(5):
        loop.set(row, "laps", row + 1)
    editing.edited()
    window.foot.save_button.click()
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    return editing.loops_page


def laps(page):
    return [page.loop().get(row, "laps") for row in range(len(page.loop().items))]


def middle(page, row):
    return page.table.visualRect(page.table.model().index(row, 1)).center()


@pytest.mark.parametrize("rows, gap, wanted, first", [
    ([0, 1], 5, "34512", 3), ([3, 4], 0, "45123", 0), ([1, 3], 2, "12435", 1),
    ([0, 4], 3, "23154", 2), ([2], 2, "12345", 2), ([0, 1, 2, 3, 4], 5, "12345", 0),
])
def test_gather(tmp_path, rows, gap, wanted, first):
    loop = EventLoop(tmp_path / "x.becl", {"events": [{"laps": n} for n in range(1, 6)]})
    assert loop.gather(rows, gap) == first
    assert "".join(str(item["laps"]) for item in loop.items) == wanted


def test_the_keys_move_all_selected_races(window, five):
    five.select_races([1, 2], 1)
    press(five.table, Qt.Key.Key_Down)
    assert laps(five) == [1, 4, 2, 3, 5] and five.selected_races() == [2, 3]
    for _ in range(4):  # it stops at the top
        press(five.table, Qt.Key.Key_Up)
    assert laps(five) == [2, 3, 1, 4, 5] and five.selected_races() == [0, 1]
    assert len(window.history.steps) == 3
    for _ in range(3):
        window.foot.undo_button.click()
    assert not window.dirty


def test_the_keys_bring_scattered_races_together(five):
    five.select_races([1, 3], 1)
    press(five.table, Qt.Key.Key_Up)
    assert laps(five) == [2, 4, 1, 3, 5] and five.selected_races() == [0, 1]


def test_drag_several_races(window, five):
    five.select_races([0, 1], 0)
    drag(five.table, middle(five, 1), middle(five, 3) + QPoint(0, 5))
    assert laps(five) == [3, 4, 1, 2, 5] and five.selected_races() == [2, 3]
    assert len(window.history.steps) == 1


def test_drag_one_that_is_not_selected(five):
    five.select_races([0, 1], 0)
    drag(five.table, middle(five, 4), middle(five, 0) - QPoint(0, 5))
    assert laps(five) == [5, 1, 2, 3, 4] and five.selected_races() == [0]


def test_a_click_on_one_of_several_selects_only_that(window, five):
    five.select_races([0, 1, 2], 0)
    QTest.mouseClick(five.table.viewport(), Qt.MouseButton.LeftButton, pos=middle(five, 1))
    assert five.selected_races() == [1] and not window.dirty


def test_drag_several_onto_themselves(window, five):
    five.select_races([1, 2], 1)
    drag(five.table, middle(five, 1), middle(five, 2) + QPoint(0, 5))
    assert not window.dirty and five.selected_races() == [1, 2]


def other_races(editing, count):
    """`other` as a readable event loop."""
    races = [{"level": [{"level id": "track09_1"}]}] * count
    (editing.save_dir / "other.becl").write_text(json.dumps({"events": races}), "utf-8")


def test_add_to_another_event_loop(window, editing):
    other_races(editing, 2)
    page = editing.loops_page
    page.editor.numbers["laps"].setValue(9)  # not saved yet
    page.select_races([0, 2], 0)
    page.fill_add_menu()
    assert [action.text() for action in page.editor.add_menu.actions()] == [
        "other", "", "New cup…"
    ]
    page.editor.add_menu.actions()[0].trigger()
    other = editing.loops["other"]
    assert [event.track for event in other.rows()] == ["track09_1", "track09_1", *TRACKS[::2]]
    assert other.get(2, "laps") == 9 and other.items[2] is not page.loop().items[0]
    assert "races 3-4" in window.foot.changes.text() and page.shown_loop == "default_loop"
    assert order(editing) == TRACKS and page.selected_races() == [0, 2]
    assert editing.loop_items["other"].text(0) == "other *"
    window.foot.undo_button.click()
    assert len(other.items) == 2 and page.shown_loop == "other"
    window.foot.redo_button.click()
    window.foot.save_button.click()
    assert len(EventLoop(editing.save_dir / "other.becl").items) == 4


def test_add_to_one_that_cannot_be_read(window, editing):
    editing.loops_page.add_to("other")  # it is {}
    assert "cannot be read" in window.foot.changes.text() and not window.dirty


def test_no_other_event_loop(window, editing, save_dir):
    (save_dir / "other.becl").unlink()
    window.reload()
    button = editing.loops_page.editor.add_button
    assert button.isEnabled()  # for a new cup
    editing.cups = None  # they cannot be read
    editing.update_buttons()
    assert not button.isEnabled() and "no other" in button.toolTip()


def test_the_right_click_menu_has_the_event_loops(window, editing):
    other_races(editing, 0)
    menu = editing.loops_page.context_menu
    menu.fill()
    (add,) = [action for action in menu.actions() if action.text() == "Add to"]
    add.menu().aboutToShow.emit()
    add.menu().actions()[0].trigger()
    assert [event.track for event in editing.loops["other"].rows()] == TRACKS[:1]


def test_what_is_shown_for_missing_values(tmp_path):
    """The same as the server uses: docs/FORMATS.md, Limits. SplutBot leaves out the time limit."""
    loop = EventLoop(tmp_path / "x.becl", {"events": [{}]})
    wanted = {"laps": 3, "minutes": 3, "cars": 24, "reset_delay": 2, "bots": 0}
    assert {field: loop.get(0, field) for field in wanted} == wanted
    loop.save(lambda: False)
    loop.set(0, "minutes", 5)
    assert loop.changed  # the server would play 3
    assert loop.get(loop.append_default(), "minutes") == 5  # a new race, as in the preset Default
