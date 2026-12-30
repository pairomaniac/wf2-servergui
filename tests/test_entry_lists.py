"""The lists of all event loops and all cups, and deleting several at once."""

import json

import pytest
from helpers import backups, saved_cups, shown
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from wf2_servergui.core.events import create_loop

BUTTON = QMessageBox.StandardButton


def texts(page):
    table = page.entries
    return [
        [table.item(row, column).text() for column in range(table.columnCount())]
        for row in range(table.rowCount())
    ]


def key(view, code):
    view.setFocus()
    QApplication.processEvents()
    QTest.keyClick(view, code)
    QApplication.processEvents()


@pytest.fixture
def asked(monkeypatch):
    """The text and the default of each question. Enter answers it."""
    found = []

    def question(*values):
        found.append((values[2], values[4]))
        return values[4]

    monkeypatch.setattr(QMessageBox, "question", question)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: found.append((a[2], None)))
    return found


@pytest.fixture
def loops(window, editing, save_dir):
    """The page of all event loops, with four more."""
    (save_dir / "other.becl").unlink()
    for name in ("a", "b", "c", "d"):
        create_loop(save_dir, name)
    window.reload()
    window.tabs.setCurrentWidget(editing)
    editing.tree.setCurrentItem(editing.loop_group)
    return editing.loops_page


def test_what_the_list_of_event_loops_says(window, editing, loops):
    editing.cups.append_default()
    editing.cups.set(0, "name", "Finals")
    editing.cups.set(0, "loop", "b.becl")
    editing.open("a").items.append(editing.open("default_loop").items[0])
    editing.edited()
    assert texts(loops) == [
        ["a *", "1", ""], ["b", "0", "Used by the cup Finals"], ["c", "0", ""], ["d", "0", ""],
        ["default_loop", "3", "In use"],
    ]
    loops.entries.choose(["default_loop"])
    loops.entries_actions.fill()
    assert [each.text() for each in loops.entries_actions.actions()] == ["Open", "Reset…"]
    loops.entries.open_chosen()
    assert loops.shown_loop == "default_loop" and loops.table.hasFocus()
    assert loops.entries.isHidden() and not shown(loops.delete_button, editing)


def test_delete_several_event_loops(editing, loops, save_dir, asked):
    loops.entries.choose(["a", "c"])
    loops.delete_button.click()
    text, default = asked[0]
    assert "Delete these 2 event loops?\n\na\nc\n" in text and default == BUTTON.Yes
    assert {path.stem for path in save_dir.glob("*.becl")} == {"b", "d", "default_loop"}
    assert backups(save_dir, "a.becl") and backups(save_dir, "c.becl")
    assert loops.entries.keys == ["b", "d", "default_loop"] and loops.entries.chosen() == ["d"]


@pytest.mark.parametrize("left", [False, True])
def test_delete_can_be_pressed_again_and_again(editing, loops, save_dir, asked, left):
    view = editing.tree if left else loops.entries
    if left:
        editing.tree.setCurrentItem(editing.loop_items["a"])
    else:
        loops.entries.choose(["a"])
    for _ in range(6):
        key(view, Qt.Key.Key_Delete)
    # The last one is in use. It is only reset, and Enter does not do that.
    assert [path.stem for path in save_dir.glob("*.becl")] == ["default_loop"]
    assert [default for _, default in asked] == [BUTTON.Yes] * 4 + [BUTTON.Cancel] * 2


def test_what_cannot_be_deleted_says_why(window, editing, loops):
    def reason(*names):
        loops.entries.choose(list(names))
        assert not loops.delete_button.isEnabled()
        return loops.delete_button.toolTip()

    assert reason() == "Select event loops first"
    assert "can only be reset" in reason("a", "default_loop")
    window.config.game["event loop name"] = "b"
    assert reason("b") == "It is in use" and reason("a", "b") == "b is in use"


def test_event_loops_go_with_their_cups(window, cups, save_dir, asked):
    create_loop(save_dir, "free")
    window.reload()
    cups.tree.setCurrentItem(cups.loop_group)
    page = cups.loops_page
    page.entries.choose(["free", "other"])
    page.delete_button.click()
    assert "Used by the cup Two. That cup goes too." in asked[0][0]
    assert [cup["cup name"] for cup in saved_cups(save_dir)] == ["One"]
    assert not {"free", "other"} & cups.loop_items.keys() and not window.dirty


def test_an_error_stops_the_deleting(editing, loops, save_dir, asked, monkeypatch):
    from wf2_servergui.ui import loops_page

    real = loops_page.delete_loop

    def delete(folder, name):
        if name == "b":
            raise OSError("it is locked")
        return real(folder, name)

    monkeypatch.setattr(loops_page, "delete_loop", delete)
    loops.entries.choose(["a", "b", "c"])
    loops.delete_button.click()
    assert "it is locked" in asked[1][0]
    assert loops.entries.keys == ["b", "c", "d", "default_loop"]


def test_a_long_question_stays_short(loops):
    text = loops.question([f"loop{n}" for n in range(40)], "")
    assert "loop9\nand 30 more" in text and "loop10" not in text


def test_the_list_of_cups(window, cups, save_dir, asked):
    window.tabs.setCurrentWidget(cups)
    cups.tree.setCurrentItem(cups.cup_group)
    page = cups.cups_page
    assert [row[0] for row in texts(page)] == ["One", "Two"]
    assert not page.delete_button.isEnabled()
    page.entries.choose([0, 1])
    key(page.entries, Qt.Key.Key_Delete)
    assert not cups.cups.items and not asked and window.dirty  # not saved yet
    window.foot.undo_button.click()
    assert len(cups.cups.items) == 2 and not window.dirty
    cups.tree.setCurrentItem(cups.cup_group)
    page.entries.choose([0])
    key(page.entries, Qt.Key.Key_Delete)
    assert page.entries.chosen() == [0] and texts(page)[0][0] == "Two"
    key(page.entries, Qt.Key.Key_Return)
    assert page.shown_cup == 0 and page.entries.isHidden()


def test_a_cup_with_a_problem_says_so(window, cups):
    cups.tree.setCurrentItem(cups.cup_group)
    cups.cups.set(0, "loop", "gone.becl")
    cups.cups_page.show_cups()
    row = texts(cups.cups_page)[0]
    assert row[1:3] == ["gone", "–"] and "gone.becl is missing" in row[3]


def test_what_is_selected_stays_after_the_files_are_read_again(window, loops, save_dir):
    loops.entries.choose(["b", "d"])
    (save_dir / "aa.becl").write_text(json.dumps({"events": []}), "utf-8")
    window.reload()
    assert loops.entries.chosen() == ["b", "d"] and "aa" in loops.entries.keys
